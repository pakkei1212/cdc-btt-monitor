"""Microsoft personal-account device flow and SMTP token refresh.

Only the fixed Microsoft authority is contacted. Secrets never appear in errors,
command arguments, stdout, caches, or diagnostics. No mailbox-read scope is used.
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

AUTHORITY = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPE = "https://outlook.office.com/SMTP.Send offline_access"
SECRET_NAME = "MICROSOFT_REFRESH_TOKEN"


class OAuthError(Exception):
    """Contains only a safe, application-authored explanation."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OAuthError("Microsoft OAuth unexpectedly redirected; credentials were not forwarded")


def validate_client_id(client_id):
    try:
        uuid.UUID(client_id)
    except (ValueError, TypeError, AttributeError):
        raise OAuthError("Set MICROSOFT_CLIENT_ID to your Microsoft application (client) ID") from None


def secret_string(value):
    return isinstance(value, str) and 0 < len(value) <= 65536 and value.isascii() and not any(ord(c) < 33 or ord(c) == 127 for c in value)


def post(endpoint, data):
    if endpoint not in {"devicecode", "token"}:
        raise OAuthError("Unknown OAuth endpoint")
    request = Request(f"{AUTHORITY}/{endpoint}", data=urlencode(data).encode(),
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(262145)
    except HTTPError as exc:
        # Only protocol error codes are used. Never expose error_description/body.
        raw = exc.read(262145)
    except (OSError, URLError):
        raise OAuthError("Microsoft OAuth connection failed; check TLS/network and retry later") from None
    try:
        if len(raw) > 262144:
            raise ValueError()
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (ValueError, UnicodeError):
        raise OAuthError("Microsoft returned an invalid OAuth response") from None


def token_pair(result):
    if "error" in result:
        if result["error"] in {"invalid_grant", "interaction_required", "consent_required"}:
            raise OAuthError("Microsoft authorisation expired or was revoked; run the sign-in helper again")
        raise OAuthError("Microsoft rejected OAuth; check app registration, account consent and client ID")
    access, refresh = result.get("access_token"), result.get("refresh_token")
    if not secret_string(access) or not secret_string(refresh) or str(result.get("token_type", "")).lower() != "bearer":
        raise OAuthError("Microsoft did not return a valid access/refresh token pair")
    try:
        lifetime = int(result.get("expires_in", 0))
    except (TypeError, ValueError):
        lifetime = 0
    if lifetime < 60:
        raise OAuthError("Microsoft returned an access token with insufficient lifetime")
    return access, refresh


def read_token(path):
    try:
        path = Path(path)
        if path.is_symlink():
            raise OAuthError("Token file must not be a symbolic link")
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise OAuthError("Token file must be accessible only to its owner (chmod 600)")
        token = path.read_text(encoding="utf-8").strip()
    except OSError:
        raise OAuthError("Cannot read the private refresh token file; run the sign-in helper") from None
    if not secret_string(token):
        raise OAuthError("The refresh token file is invalid")
    return token


def save_token(path, token):
    if not secret_string(token):
        raise OAuthError("Cannot persist an invalid refresh token")
    path = Path(path)
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if path.is_symlink():
            raise OAuthError("Token file must not be a symbolic link")
        fd, temporary = tempfile.mkstemp(prefix=".oauth-", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(token)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError:
        raise OAuthError("Cannot save renewed refresh token; check private token-file permissions") from None
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def save_github_secret(repository, token, github_token):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository or "") or not github_token:
        raise OAuthError("GitHub OAuth renewal requires a repository and OAUTH_SECRETS_TOKEN")
    # gh encrypts the secret for GitHub. Token goes over stdin, never argv.
    env = os.environ.copy()
    for key in ("GH_DEBUG", "DEBUG", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        env.pop(key, None)
    env.update(GH_TOKEN=github_token, GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    try:
        result = subprocess.run(["gh", "secret", "set", SECRET_NAME, "--repo", repository],
                                input=token, text=True, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=45, check=False, env=env)
    except (OSError, subprocess.TimeoutExpired):
        raise OAuthError("Cannot update GitHub refresh secret; install gh and check Secrets-write permission") from None
    if result.returncode:
        raise OAuthError("GitHub refused refresh-secret renewal; check OAUTH_SECRETS_TOKEN permissions/expiry")


def access_token(config):
    config.validate_oauth()
    refresh = read_token(config.microsoft_token_file) if config.microsoft_token_file else config.microsoft_refresh_token
    result = post("token", {"client_id": config.microsoft_client_id, "grant_type": "refresh_token",
                            "refresh_token": refresh, "scope": SCOPE})
    access, renewed = token_pair(result)
    # Persist BEFORE SMTP so a subsequent SMTP failure cannot discard rotation.
    if config.oauth_github_repository:
        save_github_secret(config.oauth_github_repository, renewed, config.oauth_secrets_token)
    else:
        save_token(config.microsoft_token_file, renewed)
    return access


def device_sign_in(client_id, token_file, *, emit=print, sleep=time.sleep, clock=time.monotonic):
    validate_client_id(client_id)
    result = post("devicecode", {"client_id": client_id, "scope": SCOPE})
    try:
        code, device = result["user_code"], result["device_code"]
        interval = max(5, int(result.get("interval", 5)))
        duration = min(1800, int(result["expires_in"]))
        if not re.fullmatch(r"[A-Z0-9-]{4,32}", code) or not secret_string(device) or duration <= 0 or interval > 60:
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise OAuthError("Cannot start Microsoft sign-in; check client ID and public-client/device-flow settings") from None
    # Do not print the server-provided message or an unvalidated redirect URI.
    emit("Open https://microsoft.com/devicelogin in your own browser.")
    emit(f"Enter code: {code}. Sign in to the Hotmail account you intend to send from.")
    emit("Approve SMTP sending and offline access only. This helper sends no email.")
    deadline = clock() + duration
    while clock() + interval < deadline:
        sleep(interval)
        response = post("token", {"client_id": client_id, "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": device})
        error = response.get("error")
        if error == "authorization_pending":
            continue
        if error == "slow_down":
            interval += 5
            continue
        if error in {"authorization_declined", "access_denied"}:
            raise OAuthError("Microsoft sign-in was declined; no email was sent")
        if error == "expired_token":
            break
        _, refresh = token_pair(response)
        save_token(token_file, refresh)
        emit("Authorisation saved privately. No email was sent. Follow HOTMAIL_SETUP.md to configure local execution or GitHub Secrets.")
        return
    raise OAuthError("Microsoft sign-in timed out; run the helper again when ready")


def main(argv=None):
    parser = argparse.ArgumentParser(description="One-time Microsoft personal-account SMTP authorisation; sends no email")
    parser.add_argument("--client-id", default=os.environ.get("MICROSOFT_CLIENT_ID", ""))
    parser.add_argument("--token-file", type=Path, default=Path.home() / ".cdc-btt-monitor" / "refresh-token")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        parser.error("Interactive sign-in must run locally, never inside GitHub Actions")
    try:
        device_sign_in(args.client_id, args.token_file)
        return 0
    except OAuthError as exc:
        print(str(exc))  # Only our fixed, safe error text.
        return 3
    except KeyboardInterrupt:
        print("Sign-in cancelled. No email was sent.")
        return 130
    except Exception:
        print("Sign-in failed; no credentials were printed. Check local configuration.")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

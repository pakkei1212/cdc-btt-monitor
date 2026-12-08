import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from zoneinfo import ZoneInfo

CALENDAR_URL = "https://app.acuityscheduling.com/schedule/b210657d/appointment/15643979/calendar/any?calendarIds=4222722"
OFFICIAL_URL = "https://www.cdc.com.sg/eappointment/"

def boolean(value: str) -> bool:
    if value.lower() not in {"true", "false"}:
        raise ValueError("Boolean settings must be true or false")
    return value.lower() == "true"

def validate_url(url: str):
    p = urlsplit(url)
    if (p.scheme != "https" or p.hostname != "app.acuityscheduling.com" or p.port not in (None, 443)
        or p.username or p.password or p.fragment
        or p.path != "/schedule/b210657d/appointment/15643979/calendar/any"
        or parse_qs(p.query) != {"calendarIds": ["4222722"]}):
        raise ValueError("Calendar URL must identify the reviewed CDC appointment 15643979 / calendar 4222722")

@dataclass
class Config:
    calendar_url: str = CALENDAR_URL
    official_url: str = OFFICIAL_URL
    timezone: str = "Asia/Singapore"
    locale: str = "en-SG"
    headless: bool = True
    dry_run: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = field(default="", repr=False)
    smtp_password: str = field(default="", repr=False)
    smtp_security: str = "starttls"
    smtp_auth: str = "password"
    microsoft_client_id: str = ""
    microsoft_refresh_token: str = field(default="", repr=False)
    microsoft_token_file: Path | None = field(default=None, repr=False)
    oauth_github_repository: str = ""
    oauth_secrets_token: str = field(default="", repr=False)
    email_from: str = field(default="", repr=False)
    email_to: str = field(default="", repr=False)
    log_level: str = "INFO"
    output_dir: Path = Path("artifacts")

    @classmethod
    def from_env(cls):
        e = os.environ
        c = cls(calendar_url=e.get("CDC_CALENDAR_URL", CALENDAR_URL), official_url=e.get("CDC_EAPPOINTMENT_URL", OFFICIAL_URL),
                timezone=e.get("TIMEZONE", "Asia/Singapore"), locale=e.get("LOCALE", "en-SG"),
                headless=boolean(e.get("HEADLESS", "true")), dry_run=boolean(e.get("DRY_RUN", "true")),
                smtp_host=e.get("SMTP_HOST", ""), smtp_port=int(e.get("SMTP_PORT", "587")),
                smtp_username=e.get("SMTP_USERNAME", ""), smtp_password=e.get("SMTP_PASSWORD", ""),
                smtp_security=e.get("SMTP_SECURITY", "starttls"), email_from=e.get("EMAIL_FROM", ""),
                email_to=e.get("EMAIL_TO", ""), log_level=e.get("LOG_LEVEL", "INFO").upper())
        c.smtp_auth = e.get("SMTP_AUTH", "password")
        c.microsoft_client_id = e.get("MICROSOFT_CLIENT_ID", "")
        c.microsoft_refresh_token = e.get("MICROSOFT_REFRESH_TOKEN", "")
        c.microsoft_token_file = Path(e["MICROSOFT_TOKEN_FILE"]) if e.get("MICROSOFT_TOKEN_FILE") else None
        c.oauth_github_repository = e.get("OAUTH_GITHUB_REPOSITORY", "")
        c.oauth_secrets_token = e.get("OAUTH_SECRETS_TOKEN", "")
        if c.smtp_auth == "microsoft_oauth":
            c.smtp_host = c.smtp_host or "smtp-mail.outlook.com"
            c.email_from = c.email_from or c.smtp_username
            c.email_to = c.email_to or c.smtp_username
        c.validate()
        return c

    def validate(self, email=False):
        validate_url(self.calendar_url)
        if self.official_url != OFFICIAL_URL:
            raise ValueError("Official URL changed; re-review official linkage before updating code")
        ZoneInfo(self.timezone)
        if self.timezone != "Asia/Singapore":
            raise ValueError("CDC appointments require Asia/Singapore")
        if self.smtp_security not in {"starttls", "tls"} or not 1 <= self.smtp_port <= 65535:
            raise ValueError("SMTP requires starttls or tls and a valid port")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("Invalid log level")
        if self.smtp_auth not in {"password", "microsoft_oauth"}:
            raise ValueError("SMTP_AUTH must be password or microsoft_oauth")
        if email:
            if not all((self.smtp_host, self.email_from, self.email_to)):
                raise ValueError("SMTP_HOST, EMAIL_FROM and EMAIL_TO are required")
            if self.smtp_auth == "microsoft_oauth":
                self.validate_oauth()
            elif bool(self.smtp_username) != bool(self.smtp_password):
                raise ValueError("SMTP username and password must be configured together")
            if any(ch in self.email_from + self.email_to for ch in "\r\n"):
                raise ValueError("Email headers must not contain newlines")

    def validate_oauth(self):
        from .oauth import OAuthError, validate_client_id, secret_string
        validate_client_id(self.microsoft_client_id)
        if self.smtp_host != "smtp-mail.outlook.com" or self.smtp_port != 587 or self.smtp_security != "starttls":
            raise OAuthError("Microsoft personal SMTP requires smtp-mail.outlook.com:587 with STARTTLS")
        if not self.smtp_username or not self.smtp_username.isascii() or any(ord(c) < 33 or ord(c) == 127 for c in self.smtp_username):
            raise OAuthError("Set a valid SMTP_USERNAME for the authorised Microsoft account")
        if self.email_from.casefold() != self.smtp_username.casefold():
            raise OAuthError("Microsoft sender must match the authorised SMTP_USERNAME")
        if self.smtp_password:
            raise OAuthError("Remove SMTP_PASSWORD when using Microsoft OAuth")
        if bool(self.microsoft_refresh_token) == bool(self.microsoft_token_file):
            raise OAuthError("Configure exactly one refresh-token source: secret or private file")
        if self.microsoft_refresh_token and not secret_string(self.microsoft_refresh_token):
            raise OAuthError("Invalid Microsoft refresh secret")
        if self.microsoft_token_file and self.oauth_github_repository:
            raise OAuthError("Use a token file for local renewal OR a GitHub secret for Actions")
        if self.microsoft_refresh_token and (not self.oauth_github_repository or not self.oauth_secrets_token):
            raise OAuthError("Refresh secrets require OAUTH_GITHUB_REPOSITORY and OAUTH_SECRETS_TOKEN to persist renewal")
        if self.oauth_github_repository:
            import re
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", self.oauth_github_repository):
                raise OAuthError("Invalid OAuth GitHub repository")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            if not self.oauth_github_repository or self.oauth_github_repository != os.environ.get("GITHUB_REPOSITORY"):
                raise OAuthError("Actions must renew the refresh secret in its own repository")

    def redact(self, text):
        for value in (self.smtp_password, self.smtp_username, self.email_from, self.email_to, self.microsoft_refresh_token, self.oauth_secrets_token):
            if value:
                text = text.replace(value, "[REDACTED]")
        return text

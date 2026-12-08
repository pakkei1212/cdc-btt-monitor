# Hotmail / Outlook.com self-notifications

Microsoft OAuth is implemented. Real account authorisation and email delivery are **not yet verified**. Your Microsoft password is never requested by this application. You sign in directly with Microsoft; the monitor receives permission to send SMTP email and renew that permission. It requests no mailbox-reading scope.

For self-notifications, configure `SMTP_USERNAME` to your Hotmail address. In `microsoft_oauth` mode, blank `EMAIL_FROM` and `EMAIL_TO` default to that address. Store addresses as GitHub Secrets, not in public code. A private local `.env` has been prepared for the requested account, but the CLI does not automatically load it.

## 1. Register your Microsoft application

In the [Microsoft Entra admin centre](https://entra.microsoft.com/), open **Identity → Applications → App registrations → New registration**. You need access to a tenant that permits app registrations; if your personal account has no such access, this is a setup blocker rather than something the code can bypass.

- Name: `CDC BTT Monitor`.
- Supported account types: choose a type that includes **personal Microsoft accounts** (personal-only or organisational accounts plus personal accounts). This implementation uses the `consumers` authority and signs in personal accounts only.
- Copy the **Application (client) ID**.
- Under **Authentication / Advanced settings**, enable **Allow public client flows**. This is needed for device-code sign-in.
- Use delegated SMTP permission `https://outlook.office.com/SMTP.Send` (Office 365 Exchange Online, **SMTP.Send**). The helper requests this scope and `offline_access` for renewal. Do not add IMAP, POP, mailbox-read or application-wide permissions. Unneeded default Graph permissions can be removed.
- Do not create a client secret or register a Single Page Application redirect. Device flow is a public-client flow; it requires neither a client secret nor a redirect URI.

No application registration has been created automatically.

## 2. Sign in once on your own computer

Install this project using the README instructions. In PowerShell, from the project folder:

```powershell
$env:MICROSOFT_CLIENT_ID = Read-Host 'Microsoft Application (client) ID'
$tokenFile = Join-Path $HOME '.cdc-btt-monitor\refresh-token'
.\.venv\Scripts\python.exe -m cdc_btt_monitor.oauth --token-file $tokenFile
```

The helper prints a short-lived device code and `https://microsoft.com/devicelogin`. Open that URL yourself, enter the code, sign in to the Hotmail account you intend to use and review the requested consent. The helper waits for your decision; it handles pending/slow-down responses and stops on rejection or expiry. **This command sends no email.** Never run it in Actions or paste the code/token into chat or issues.

It saves only a refresh token to the private file, never the access token. POSIX files are created with mode 600 and replacements are atomic. On Windows, the file inherits the containing folder's ACL: keep it in your private user profile and verify that other users cannot read it. Do not put it under `artifacts/`, shared/synchronised folders, or the repository. Git ignores common token filenames as an additional safeguard.

## 3. Configure local execution

In the same PowerShell session:

```powershell
$env:SMTP_AUTH = 'microsoft_oauth'
$env:SMTP_USERNAME = Read-Host 'Your Hotmail email address'
$env:SMTP_HOST = 'smtp-mail.outlook.com'
$env:SMTP_PORT = '587'
$env:SMTP_SECURITY = 'starttls'
$env:MICROSOFT_TOKEN_FILE = $tokenFile
$env:EMAIL_FROM = $env:SMTP_USERNAME
$env:EMAIL_TO = $env:SMTP_USERNAME
Remove-Item Env:SMTP_PASSWORD -ErrorAction SilentlyContinue
Remove-Item Env:MICROSOFT_REFRESH_TOKEN -ErrorAction SilentlyContinue
Remove-Item Env:OAUTH_GITHUB_REPOSITORY -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m cdc_btt_monitor --dry-run
```

A dry run never refreshes OAuth or sends email. The monitor requests and persists a new token pair only when a real email is needed. When explicitly ready to send one test email to yourself:

```powershell
.\.venv\Scripts\python.exe -m cdc_btt_monitor --test-email
```

The test uses the configured sender/recipient and does not inspect the calendar. Confirm receipt in your inbox/spam folder. SMTP server acceptance alone does not prove inbox delivery. Then use `--send-email` only when live checks are approved. No real test has been run during implementation.

## 4. Configure GitHub Actions

Open this repository's **Settings → Secrets and variables → Actions**.

Repository **Variables**:

| Name | Value |
|---|---|
| `SMTP_AUTH` | `microsoft_oauth` |
| `MICROSOFT_CLIENT_ID` | Your Application (client) ID |
| `SMTP_HOST` | `smtp-mail.outlook.com` (or leave blank; OAuth defaults it) |
| `SMTP_PORT` | `587` |
| `SMTP_SECURITY` | `starttls` |

Repository **Secrets**:

| Name | Value |
|---|---|
| `SMTP_USERNAME` | Your Hotmail address |
| `EMAIL_FROM` | Same Hotmail address (or leave unset to default) |
| `EMAIL_TO` | Same Hotmail address (or leave unset to default) |
| `MICROSOFT_REFRESH_TOKEN` | Contents of the private refresh-token file |
| `OAUTH_SECRETS_TOKEN` | Repository-scoped GitHub credential described below |

Remove any old `SMTP_PASSWORD` secret when choosing OAuth. Never configure `MICROSOFT_TOKEN_FILE` on the hosted runner. The workflow sets `OAUTH_GITHUB_REPOSITORY` to the current repository, and the application rejects a different repository during Actions execution.

Use GitHub's secret-entry UI or the authenticated GitHub CLI. For example, this passes the token via standard input without displaying it or putting it in process arguments:

```powershell
Get-Content -Raw $tokenFile | gh secret set MICROSOFT_REFRESH_TOKEN --repo pakkei1212/cdc-btt-monitor
```

### Why a second GitHub credential is needed

Microsoft issues renewed refresh tokens, so the workflow must save the latest one privately for the next run. The standard workflow `GITHUB_TOKEN` cannot update Actions Secrets. Create a **fine-grained GitHub personal access token** in your GitHub account settings:

- Repository access: **Only select repositories → cdc-btt-monitor**.
- Repository permission: **Secrets → Read and write**; metadata read is implicit. No contents-write permission is needed.
- Choose an expiry you will track and renew. Save the PAT as repository secret `OAUTH_SECRETS_TOKEN`.

This credential can update repository secrets and must be treated as sensitive. The code invokes the runner's installed `gh` CLI to encrypt and store **only `MICROSOFT_REFRESH_TOKEN`**, feeding the refreshed token over stdin and suppressing command output. It does not print either credential, place tokens in command arguments, save them as artifacts, or grant the workflow's normal token extra permissions. No GitHub credential or permission has been created automatically.

Each required email follows this sequence:

1. Exchange the stored Microsoft refresh token for a short-lived access token and a replacement refresh token over verified HTTPS.
2. Save the replacement in GitHub Secrets (or atomically replace the local private file).
3. Connect to `smtp-mail.outlook.com:587`, verify STARTTLS, authenticate using XOAUTH2, and send.

If renewal or secret persistence fails, the application exits unsuccessfully and does not attempt email delivery. SMTP errors never cause a password fallback or automatic resend. Microsoft documents that use does not itself revoke the old refresh token, but this application still persists every returned replacement. It does not rely on an old token remaining usable indefinitely.

Avoid concurrent use of the same refresh credential in local tasks and GitHub; use separate sign-ins/registrations if you need independent deployments. The workflow's concurrency group serialises its runs. Refresh credentials are not accessed for dry runs or complete checks with no slots, so a long period without an email can require fresh sign-in due to token inactivity/expiry. Revocation can occur at any time.

## 5. Validate before activation

Keep `MONITOR_ENABLED` unset or `false`. First run the existing workflow manually with **dry_run=true** to validate GitHub browser access. This does not test Microsoft authentication. Then explicitly authorise and run the local test email above; a manual workflow with **dry_run=false** sends only if actual slots are confirmed. Do not change the slot-detection logic to manufacture an alert.

Schedule activation is still a separate step and depends on the unresolved CDC access-rule/full-coverage checks in the implementation report. No scheduled monitoring has been activated by this change.

## Recovery and revocation

- **Sign-in required / invalid grant:** run the one-time helper again and replace `MICROSOFT_REFRESH_TOKEN` in GitHub Secrets. No password or token belongs in logs or chat.
- **GitHub secret renewal refused:** check PAT expiry, selected repository and Secrets-write permission; the runner must have `gh` available. Do not substitute a broadly privileged credential unnecessarily.
- **SMTP rejected after successful OAuth:** confirm the Microsoft account matches `SMTP_USERNAME`, `EMAIL_FROM` is the same address, app permission is SMTP.Send, and the personal account permits the requested service. No app-password fallback is attempted.
- **Stop access:** pause the workflow, revoke the application's permission in your Microsoft account's app-consent settings, revoke the fine-grained GitHub PAT, and remove stored token secrets/files. Deleting a local file alone does not revoke tokens held elsewhere.

## Microsoft references

- [Outlook.com SMTP settings and OAuth requirement](https://support.microsoft.com/en-us/office/pop-imap-and-smtp-settings-for-outlook-com-d088b986-291d-42b8-9564-9c414e2aa040)
- [OAuth authentication for SMTP; SMTP.Send scope and XOAUTH2 format](https://learn.microsoft.com/en-us/exchange/client-developer/legacy-protocols/how-to-authenticate-an-imap-pop-smtp-application-by-using-oauth)
- [Device authorisation grant](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code)
- [Refresh-token lifecycle and revocation](https://learn.microsoft.com/en-us/entra/identity-platform/refresh-tokens)

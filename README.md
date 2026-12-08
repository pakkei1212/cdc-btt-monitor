# CDC BTT counter eAppointment monitor

A deterministic Python/Playwright application that inspects CDC counter eAppointments and emails confirmed times for manual booking. It never clicks a time, reserves an appointment, fills forms, signs in or pays. It does not monitor BTT exam dates, courses or lessons. No LLM or paid AI service is used by the application.

**Deployment status: scheduled monitoring remains inactive.** The GitHub calendar dry run now passes with complete window coverage, and the user confirmed Gmail-to-Hotmail test delivery. The latest dry run found no slots at 11:10 SGT on 8 December 2026 across 8 December–5 January inclusive. The earlier timezone-label failure is fixed. CDC's official page returned 403 during discovery: review applicable access rules and confirm BTT-only eligibility before activating unattended monitoring. Standalone Chromium in this Cloud environment remains unverified. See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) and [discovery evidence](evidence/discovery.md).

## Design

```mermaid
flowchart LR
    A[Local CLI or GitHub schedule] --> B[Validated environment configuration]
    B --> C[Fresh Chromium context in Singapore time]
    C --> D[Verify CDC identity and visible booking policy]
    D --> E[Read date columns and enabled time buttons]
    E --> F[More Times navigation and coverage checks]
    F --> G[Explicit result classification]
    G --> H[JSON logs and diagnostic artifacts]
    G --> I{Confirmed slots?}
    I -->|yes| J[Dry-run email or verified-TLS SMTP]
    I -->|no| K[No routine email]
```

`config.py` validates URLs, timezone and SMTP; `browser.py` launches Chromium and captures sanitised evidence; `calendar.py` parses the observed Acuity DOM; `monitor.py` traverses the window and classifies results; `notifier.py` formats and delivers email; `__main__.py` provides the CLI. Tests and synthetic HTML are under `tests/`; workflows under `.github/workflows/`; recorded verification under `evidence/`.

The advertised window is read afresh each run (currently four weeks). The application checks today through today + 28 days inclusively, deliberately covering the boundary day. It reads each visible date, checks navigation progress, rejects repeats/backtracking, and stops after at most 32 ranges. It does not assume a skipped date, Sunday, holiday or disabled arrow means unavailable. This can conservatively produce a partial check even when the UI omits dates with no slots.

| Result | Meaning |
|---|---|
| AVAILABLE | Enabled, visible, correctly labelled time buttons found on the verified counter calendar; coverage may be partial. |
| NO_AVAILABILITY | Every date in the advertised window explicitly inspected; no slots; no errors. |
| PARTIAL_CHECK | Some dates inspected but gaps or errors remain, with no confirmed slots. |
| CHECK_FAILED | Loading, access, verification or parsing failed before useful inspection. |

Available slots are sorted and deduplicated. If later navigation fails, confirmed slots still trigger an alert describing the **earliest confirmed** slot and partial coverage. A nonzero exit also surfaces the operational failure. Every run with confirmed slots alerts; there is no cross-run suppression.

## Windows installation (PowerShell)

Install a supported Python 3.12 release, then open a terminal in this folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -q
```

No activation script is necessary. `tzdata` is pinned for Windows, where the system IANA timezone database may be absent. Windows itself has not been tested in this environment.

Linux/Actions use Python 3.12 and `python -m playwright install --with-deps chromium`. In a virtual environment, run `python -m pip install -r requirements.txt` followed by `python -m pip install --no-deps -e .`.

## Local checks

```powershell
.\.venv\Scripts\python.exe -m cdc_btt_monitor --dry-run
.\.venv\Scripts\python.exe -m cdc_btt_monitor --headed --dry-run
.\.venv\Scripts\python.exe -m cdc_btt_monitor --headless --dry-run --output-dir artifacts --log-level INFO
```

Dry-run is the default. `.env.example` documents environment variables; **the application does not automatically load `.env` files**. Configure the process environment yourself. `--dry-run` explicitly overrides `DRY_RUN=false`. `--send-email` overrides the safe default. Mutually exclusive CLI options prevent ambiguous modes.

Every run writes `artifacts/<execution-id>/result.json`; logs are JSON, apart from the intentionally printed dry-run email. Browser attempts have sanitised HTML, screenshots where possible, console error counts and redacted traceback frames. Unknown failure pages are masked; full raw pages, headers, browser storage and third-party console payloads are not retained. This privacy choice limits diagnostics. Artifacts contain only public appointment information; review before sharing.

Exit codes: `0` complete successful check; `2` failed/incomplete monitoring (even if a partial alert succeeds); `3` configuration or required email delivery failure. A complete no-slot check returns `0` and sends nothing. Transient connection/timeouts/5xx errors before progress get at most two retries, after 2 and 4 seconds. CAPTCHA, 401/403/429 and TLS failures are not retried. Later failures preserve confirmed slots rather than restarting and possibly losing them. SMTP is attempted once to avoid duplicate delivery after ambiguous failures.

## Hotmail / Outlook.com OAuth

Microsoft personal-account OAuth is now supported. Follow [HOTMAIL_SETUP.md](HOTMAIL_SETUP.md) for app registration, one-time sign-in, private refresh-token storage, GitHub Secrets renewal, and self-notifications. Set `SMTP_AUTH=microsoft_oauth`; blank sender/recipient fields default to `SMTP_USERNAME`. No password is used. Real Microsoft authorisation and email delivery remain unverified.

## SMTP and an explicitly authorised delivery test

Supported: SMTP AUTH username/provider-specific password with STARTTLS (normally port 587), implicit TLS (normally port 465), or a provider-authorised TLS relay without credentials. TLS certificates are verified. No plaintext SMTP or certificate bypass exists. Microsoft personal-account OAuth/XOAUTH2 is implemented; see the Hotmail guide above. Do not use ordinary Gmail/Outlook account passwords: providers may prohibit them. Gmail App Passwords may work when the account has two-step verification and permits app passwords. The OAuth implementation targets personal Hotmail/Outlook.com accounts; organisational Microsoft tenants are not supported by this personal-account flow.

Set non-sensitive options in PowerShell:

```powershell
$env:SMTP_HOST = 'smtp.your-provider.example'
$env:SMTP_PORT = '587'
$env:SMTP_SECURITY = 'starttls'
```

Set `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`, and `EMAIL_TO` privately in the execution environment. For the password mode, use a provider app password where supported. Hotmail instead uses the OAuth guide above. Do not paste credentials into chat, source files, shell history or issue reports. For interactive password entry without echo:

```powershell
$credential = Get-Credential -Message 'SMTP username and provider app password'
$env:SMTP_USERNAME = $credential.UserName
$env:SMTP_PASSWORD = $credential.GetNetworkCredential().Password
$env:EMAIL_FROM = Read-Host 'Sender address'
$env:EMAIL_TO = Read-Host 'Recipient address'
```

Only when you intend to send a real message, invoke:

```powershell
.\.venv\Scripts\python.exe -m cdc_btt_monitor --test-email
```

That command sends one explicit test and does not access CDC. Check the recipient's inbox/spam folder; SMTP acceptance is not proof of inbox delivery. Then, when approved, `--send-email` checks the calendar and sends only for confirmed availability. No real email has been sent during development.

## GitHub deployment and scheduler activation

This project is published at https://github.com/pakkei1212/cdc-btt-monitor with user approval. Scheduled live monitoring still requires separate approval. For another deployment, copy this project into the repository root and push to its default branch. The two workflows will appear under Actions. The CI workflow tests local fixtures without accessing CDC or SMTP.

1. Resolve the access-rule review blocker and verify standalone headed/headless dry runs on an allowed machine. Do not work around website restrictions.
2. In **Settings → Secrets and variables → Actions → Secrets**, add `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO`.
3. Under **Variables**, add `SMTP_HOST`, `SMTP_PORT` (587 or 465), `SMTP_SECURITY` (`starttls` or `tls`). Leave `MONITOR_ENABLED` unset initially.
4. Open **Actions → CDC BTT counter monitor → Run workflow** on the default branch. Keep **dry_run=true**. Inspect actual logs, result JSON and screenshots; a workflow starting is not proof of calendar coverage. A partial result intentionally fails the job.
5. Run the explicit local SMTP test above after configuration and authorisation. A manual workflow with `dry_run=false` will send an availability email only if it finds slots; it is not a standalone SMTP test.
6. **Only after approval and successful validation**, set repository variable `MONITOR_ENABLED` to the exact string `true` to activate the scheduled monitor job. Keep this unset while blockers remain.

The cron entries are `0 2 * * *` and `0 9 * * *`: **10:00 and 17:00 Asia/Singapore**, daily. GitHub schedules use UTC, run from the default branch and may be delayed; exact-minute execution is not guaranteed. Public repositories may have schedules disabled after inactivity. A 10-minute timeout, read-only token permission and concurrency group prevent overlapping runs. Actions are pinned to upstream tag-resolved commit SHAs; re-review before upgrading.

Artifacts upload even if the monitoring step fails, and expire after seven days. View the run under Actions and download its `cdc-monitor-…` artifact. GitHub account **Settings → Notifications → Actions** offers workflow email/web notifications (enable failures-only if preferred); confirm your notification email and any repository notification preferences. These are the initial failure alerts; the application does not send failure emails.

To pause: set `MONITOR_ENABLED=false`, remove the variable, or use **Actions → workflow menu → Disable workflow**. Manual runs remain possible with the variable off; disabling the workflow stops both. Never enable live monitoring merely to test whether setup works.

## Windows Task Scheduler fallback

If GitHub runners are denied access but normal local automation is permitted, use the same application locally. First pass a headed and headless dry-run on Windows and test SMTP explicitly. Do not change identity or networking to bypass an access restriction.

Create one Windows Task Scheduler task under your Windows user with two daily triggers at **10:00 and 17:00 Singapore time**. Set Windows timezone to Singapore or convert the triggers to your machine's timezone (including DST). Set **If the task is already running: Do not start a new instance**, a 10-minute runtime limit, and optionally run missed starts. Use:

- Program: `C:\path\cdc-btt-monitor\.venv\Scripts\python.exe`
- Arguments initially: `-m cdc_btt_monitor --headless --dry-run --output-dir C:\path\cdc-btt-monitor\artifacts`
- Start in: `C:\path\cdc-btt-monitor`

The scheduled account must have the configured environment variables; variables set in an interactive PowerShell session do not automatically propagate to an already running scheduler. Supply secrets through a private, access-controlled task wrapper or your approved secret-management mechanism, never in the task arguments or repository. Once authorised, replace `--dry-run` with `--send-email`. Inspect Last Run Result and artifacts. GitHub failure notifications do not apply to local tasks; monitor task history yourself or add a separately approved local alerting mechanism. Disable the task to pause.

## Website changes and troubleshooting

- **403/CAPTCHA/rate limit:** stop; do not solve or evade protections. Ask CDC about permitted monitoring. Check access rules before resuming.
- **TLS error:** fix the trusted CA configuration through your environment administrator. Do not disable verification.
- **Browser startup:** install Chromium and Linux system dependencies; headed mode requires a working display. Cloud's managed browser may differ from standalone Playwright.
- **Blank/generic 200 page:** classified as failure. Successful HTTP alone is insufficient.
- **Partial coverage:** examine visited dates and missing navigation. The live calendar can skip dates; these remain unknown. Do not weaken coverage checks to make the workflow green.
- **Changed URL/category:** inspect the official public CDC eAppointment link first, when accessible. Update `CALENDAR_URL` and the explicit path/calendar-ID allowlist in `config.py`, `.env.example`, tests and evidence only after confirming the same counter service. The program refuses arbitrary replacement URLs and never silently switches category. Automatic link migration is deliberately not implemented because the official page was inaccessible.
- **Changed DOM:** inspect visible rendered HTML and accessible names. Update `REGION`, date header extraction, time button parsing and the “More Times” locator in `calendar.py`; update synthetic fixtures to match new observations and rerun regression tests. Do not guess selectors or use private endpoints. Current adapter supports the observed weekly layout only; a date-picker layout fails closed until independently inspected.
- **Changed policy:** numeric days/weeks are read at run time, up to 84 days; unsupported wording/window sizes fail. Navigation is capped at 32 ranges. Dates crossing months/years use the window to resolve the year and verify weekdays.
- **SMTP rejected:** check app-password/provider policy, TLS mode, port, sender restrictions and recipient. For personal Microsoft accounts, follow HOTMAIL_SETUP.md; other OAuth providers need their own integration. No credentials belong in logs.

Known limitations: BTT-only eligibility and official linkage remain unverified; skipped dates cannot be treated as unavailable; GitHub and Windows execution are unverified; SMTP inbox delivery is unverified; no persisted state or duplicate suppression; no reservation guarantee; local artifacts are not automatically purged. The application deliberately prefers a visible partial/failure result over a false “no availability.”

# Implementation report

Date: 8 December 2026. Project: `cdc-btt-monitor`.

Publication update: the user authorised uploading this project to https://github.com/pakkei1212/cdc-btt-monitor. The report below records the pre-publication validation results; publication alone does not validate GitHub execution or activate monitoring.

**Outcome: implementation and deterministic tests complete; not fully operational.** No remote repository, push, active schedule, booking or real email was created. Deployment and real email testing require explicit approval/configuration. The implementation plan is in `PLAN.md`.

## Latest live validation — timezone fix

A case-sensitive timezone-label check incorrectly rejected CSS-rendered uppercase text. The regression was reproduced and fixed without relaxing timezone or coverage requirements. The subsequent GitHub dry run passed at 11:10 SGT on 8 December 2026, checking every date from 8 December through 5 January inclusive (29 dates) and reporting NO_AVAILABILITY with complete coverage. See [timezone regression and live evidence](evidence/timezone-regression.md) and [result JSON](evidence/github-dry-run-result.json).

The user also confirmed receipt of the Gmail-to-Hotmail test email. No email was sent by the calendar dry run and scheduled monitoring remains unactivated. Official CDC access-rule review and standalone BTT eligibility still require resolution. Earlier discovery observations below are historical, not the current availability result.

## OAuth implementation update — 8 December 2026

User-approved Microsoft personal-account OAuth is now implemented in `oauth.py`, with a local device-code sign-in helper, refresh-token exchange, atomic local token replacement or encrypted GitHub Secret renewal through `gh`, and XOAUTH2 over verified STARTTLS. No new Python dependency is required. GitHub renewal uses an explicitly configured repository-scoped Secrets-write credential; the built-in workflow token remains read-only. Sending stops if token persistence fails. SMTP password mode remains available for other supported providers.

The requested account address is held only in private local configuration. The public repository has no account credentials. The workflow accepts Microsoft settings through Variables/Secrets. See `HOTMAIL_SETUP.md` for registration, sign-in, self-notification defaults, token rotation, expiry/revocation and explicit test delivery. Tokens are neither logged nor uploaded as artifacts.

The full suite now passes 110 tests, including execution with GitHub runner environment variables set. The pre-OAuth CI run also passed on GitHub: https://github.com/pakkei1212/cdc-btt-monitor/actions/runs/47966865637. This validates fixture tests on the runner, not live CDC access.

New deterministic tests exercise OAuth polling/pending/slow-down/rejection/expiry, refresh and persistence, GitHub stdin/permission failures, TLS-before-XOAUTH2, absence of password fallback, redaction, invalid configuration and file permissions. Real Microsoft consent, real GitHub Secret writes and real email delivery remain NOT VERIFIED. No app registration or PAT was created, no test email was sent and monitoring remains unactivated.

## Confirmed facts

- Python 3.12.14, Playwright 1.62.0 and its downloaded Chromium execute the local fixture tests successfully on this Linux environment.
- The managed Cloud browser rendered the supplied Acuity URL as COMFORTDELGRO DRIVING CENTRE PTE. LTD's counter service, advertising a four-week window and Singapore timezone. Actual enabled appointment time buttons were observed: 20 times across 21, 22, 23, 28, 29 and 30 December 2026. Earliest confirmed during inspection: 21 December at 09:30 SGT. This is a historical observation, not a promise of present availability.
- Only “More Times” buttons were clicked. The managed browser advanced through 21–29 December, 30 December, 31 December–4 January and 5–9 January. The last two ranges explicitly had no appointments. Skipped earlier/intermediate dates were not verified.
- The official CDC eAppointment page returned HTTP 403 to a normal TLS-verified request. No bypass was attempted. The reason was not determined. CDC's robots URL returned an HTML not-found page. Acuity's robots file was read; it did not disallow the supplied calendar path but did disallow private APIs and various personal-data paths.
- Standalone headless application live validation failed certificate validation (exit 2). Standalone headed Chromium failed to start (exit 2). These failures produced CHECK_FAILED, never NO_AVAILABILITY. The managed browser is a distinct environment and its success does not establish standalone success.
- No live GitHub-hosted execution or real SMTP delivery has occurred.

Evidence: [discovery observations](evidence/discovery.md), [Acuity robots](evidence/acuity-robots.txt), `evidence/live-headless/`, `evidence/live-headed/`, [pytest XML](evidence/pytest.xml), [workflow validation](evidence/workflow-validation.txt). Browser observations were recorded from the visible accessibility tree and read-only rendered DOM inspection; they are distinct from synthetic fixtures.

## Assumptions and conservative decisions

- Four weeks is interpreted as today through today + 28 days inclusive. A boundary-day overcheck is preferable to an omitted day. The policy is parsed each run; numeric days/weeks from 1–84 days are supported.
- A visible enabled time-selection button with matching date, weekday and visible time is evidence of a bookable slot. It is never clicked, and availability can change before manual booking.
- A date without a visible time is only considered inspected as unavailable when the rendered range explicitly says no appointments. Omitted dates and non-working days remain unknown. The live UI included a Sunday, so “try again next working day (Mon–Sat)” is not treated as permission to skip Sundays.
- Expected URL identifiers plus the visible company heading/counter description establish calendar identity. They do not establish BTT-only eligibility. All emails state that limitation.
- An incomplete check with confirmed slots sends an availability alert, then exits nonzero so operational failure remains visible. It never calls the earliest confirmed slot the earliest across the entire calendar.

## Implemented functionality

- Modular Python package, validated URL/category identifiers and SMTP configuration, timezone-aware models and explicit result statuses.
- Headed/headless Playwright contexts with Singapore timezone and locale, meaningful DOM waits, observed semantic selectors, chronological deduplication and read-only navigation.
- Full-window accounting, visited date records, gap detection, overlap/backtracking/repeat detection, navigation-progress verification and 32-range safety bound.
- Transient retries before progress (three attempts maximum, 2/4 second backoff); no retries for explicit access restrictions, rate limits, certificate errors or unrecognised structure. Progress and slots survive later traversal errors.
- JSON results and standard logging; per-attempt sanitised calendar HTML, screenshots where possible, console-error counts, traceback frames without local values or exception payloads. No raw browser session storage, headers or private endpoint calls.
- STARTTLS and implicit TLS SMTP with certificate verification; optional SMTP AUTH/provider app passwords; dry-run output and explicit standalone test-email command. Microsoft personal-account OAuth/XOAUTH2 is supported; no paid service is used.
- Pinned Python dependencies; Windows `tzdata` dependency; editable package installation verified; `pip check` passed.
- SHA-pinned CI/monitor Actions workflows with correct UTC cron, default manual dry-run, 10-minute timeout, seven-day artifacts, read-only token, and concurrency. Scheduled monitoring is gated off until `MONITOR_ENABLED=true`.
- README with Windows installation, execution, SMTP/provider caveats, GitHub deployment/approval steps, failure notifications, diagnostics, pausing, Windows Task Scheduler fallback and selector maintenance; Mermaid architecture diagram.

## Tested functionality

Final deterministic suite: **110 tests passed** on Python 3.12.14 / Linux. The final XML report is `evidence/pytest.xml`. Both workflows parsed as YAML and their schedule, timeout, permission, SHA-pin, concurrency and dry-run invariants passed local checks. This is not a GitHub Actions execution test.

Browser fixtures cover all 16 requested scenario classes: initial no availability; initial slots; later-only slots; complete unavailable window; multiple times; delayed rendering; month and year transitions; missing/stalled navigation; missing/unexpected dates; partial rendering; changed structure; CAPTCHA; wrong identity; and confirmed slots followed by later failure. Additional tests cover disabled time buttons, duplicate slots, unknown columns, date/weekday validation, policy changes and timezone conversion.

Mocked tests verify STARTTLS/implicit TLS certificate settings, availability-only email, dry-run suppression/redaction, failed SMTP delivery, configuration validation, bounded retries, failure artifacts and exit codes. A full Playwright-to-mocked-SMTP pipeline passes against intercepted fixture HTML without network access. Generic HTTP-200 content fails safely. Fixture time buttons flag any click; all browser tests assert that none was clicked.

## Unverified functionality and remaining blockers

1. **Access-rule review:** CDC's official page could not be read. Its current booking link, terms and any automation restrictions need review before activating unattended monitoring. No explicit permission to automate is inferred from robots.txt.
2. **Standalone live browser:** headless certificate trust and headed startup need resolution on a permitted execution machine. Certificate validation must stay enabled. The browser adapter matches observed live semantic DOM, but has not completed a standalone live traversal.
3. **Full live coverage:** calendar dates were skipped. No complete-window live result can be claimed. The conservative implementation will report partial coverage until every relevant date is established. A future supported UI mode may help, but no unobserved selectors or private APIs were invented.
4. **BTT-only eligibility:** not independently confirmed. Confirm the counter service accepts standalone BTT booking with CDC; the application does not claim otherwise.
5. **GitHub execution:** remote publication, secrets and workflow dispatch have not been authorised/configured. After approval, perform a manual dry-run; do not assume the GitHub browser can access CDC. If restricted, report it and use permitted local Windows execution instead.
6. **Real email:** credentials have not been provided or used. Run the explicit `--test-email` command only when authorised and verify the recipient's inbox.
7. **Windows:** instructions and compatibility dependencies are supplied but no Windows host was available to execute them.

## Known limitations and deviations

- Full live validation A/B/C cannot be signed off here. Managed-browser inspection is reported separately from application validation.
- The official-page fallback is a documented manual inspection/update process, not automatic link migration, because the source page was inaccessible. Arbitrary changed URLs are rejected.
- Only the actually observed Acuity weekly layout is supported. A different date-picker layout fails closed rather than clicking unverified controls.
- The application does not infer absence from omitted dates or an unavailable next arrow. It may produce conservative partial failures more often than a human would infer from the UI. Alerts still include confirmed slots.
- Unknown failure screenshots are masked, console message bodies are omitted, and exception payloads are not retained to avoid accidental personal data/token leakage. This reduces diagnostic detail; original public calendar markup is sanitised rather than stored verbatim.
- SMTP is not automatically retried because a lost response can otherwise cause duplicate delivery. No cross-run duplicate suppression is implemented, as requested.
- Authentication supports provider-authorised password/app-password SMTP or a TLS relay; Microsoft personal-account OAuth is implemented; other OAuth providers/organisational tenants are not supported.
- YAML and local invariants were validated. A full Actions-specific linter was unavailable; GitHub-hosted execution remains unverified.
- Local diagnostic artifacts need manual retention cleanup. GitHub artifacts expire after seven days.

## Acceptance criteria

| Criterion | Status | Supporting evidence / limit |
|---|---|---|
| AC-01 Expected CDC counter calendar identified | PASS | Supplied appointment/calendar IDs and managed-browser heading, counter description and timezone matched. Official outgoing link and BTT-only eligibility remain unverified. |
| AC-02 JavaScript-capable browser renders calendar | PASS | Managed browser rendered date ranges and enabled times. Standalone app browser rendering is not verified. |
| AC-03 Full advertised window inspected | PASS | GitHub dry run 47976665657 verified all 29 dates, 2026-12-08 through 2027-01-05; complete coverage. |
| AC-04 Genuine slot extracted in deterministic tests | PASS | Enabled time extraction, multi-slot/dedup, later-only slots and full fixture-to-email pipeline pass. Synthetic data is not presented as live availability. |
| AC-05 No-availability requires complete verified coverage | PASS | Full coverage and no errors required; gap/disabled/missing-range regressions pass. |
| AC-06 Technical failures cannot produce false no-availability | PASS | Generic 200, blank/partial DOM, navigation, access, retry and live failures produce CHECK_FAILED/PARTIAL_CHECK or AVAILABLE with incomplete coverage. |
| AC-07 Automated tests pass | PASS | 110 passing deterministic tests; XML included. |
| AC-08 GitHub Actions executes monitoring | PASS | Real dry run 47976665657 successfully rendered and inspected the calendar. |
| AC-09 Correct twice-daily schedule | PASS | UTC `0 2 * * *` and `0 9 * * *`; gated activation. |
| AC-10 Secure email credential management | PASS | Environment/secrets configuration, no committed secrets, repr/output redaction tests and TLS contexts. Real provider configuration not verified. |
| AC-11 Mocked availability notifications work | PASS | SMTP mocks, both TLS modes, suppression/dry-run, failures and pipeline pass. |
| AC-12 Authorised real email succeeds | PASS | User-triggered Gmail test run 47975582724 succeeded; user confirmed receipt in Hotmail. Microsoft OAuth delivery remains unverified. |
| AC-13 No booking/payment/personal submission | PASS | No time-button clicks or form entry; fresh unauthenticated contexts; no real SMTP transmissions. Fixture assertions enforce read-only time inspection. |

The project must not be labelled fully operational until the live coverage, permitted browser execution, GitHub and authorised email checks are resolved.

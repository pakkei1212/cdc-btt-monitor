# Discovery evidence — 8 December 2026

These are observations from this session, not fixtures or claims of current ongoing availability.

## Access checks

- `https://www.cdc.com.sg/robots.txt` returned an HTML “Page not found” page rather than a robots file.
- A standard TLS-verified request to `https://www.cdc.com.sg/eappointment/` returned HTTP 403. It was not retried or bypassed. The reason for the denial is unknown; a bare 403 does not establish bot detection.
- Acuity's public robots file was accessible and saved in `acuity-robots.txt`. Its disallowed patterns include private APIs and personal-data appointment URLs; the supplied calendar path was not disallowed.
- CDC's applicable terms/access rules and current official outgoing booking link could not be reviewed. This remains a blocker to activating unattended monitoring. Robots rules alone are not proof of permission.

## Managed browser observations

A fresh managed Cloud browser tab loaded the exact user-provided URL:
`https://app.acuityscheduling.com/schedule/b210657d/appointment/15643979/calendar/any?calendarIds=4222722`

Visible title: “Schedule Appointment with COMFORTDELGRO DRIVING CENTRE PTE. LTD”.
Visible heading: “COMFORTDELGRO DRIVING CENTRE PTE. LTD”.
Visible service text: “Counter Services by Appointment Only. No Walk-ins. Appointments are available for booking up to 4 weeks in advance.”
Visible timezone: “Singapore (GMT+08:00)”.
No text established standalone BTT eligibility.

DOM inspected using read-only outerHTML of `#weekly-calendar-region`:
- Region: `role="region"`, `aria-label="Currently showing Dec 21 to Dec 29"`.
- Date headers: visible `<p>Monday</p><p>Dec 21</p>` sibling pairs.
- Enabled time button example: `<button class="time-selection …" aria-label="09:30, Monday Dec 21" type="button"><p>09:30</p></button>`.
- Navigation: `<button aria-label="More Times">…</button>`; later ranges also expose “Previous Times”.
- CSS hash classnames were observed but are deliberately not used by the adapter.

Observed initial selectable times (SGT; no time button was clicked):

| Date | Times |
|---|---|
| 2026-12-21 | 09:30, 10:20, 14:50 |
| 2026-12-22 | 10:20 |
| 2026-12-23 | 10:20, 14:10, 14:50, 16:10 |
| 2026-12-28 | 10:20, 11:30, 14:50, 16:10 |
| 2026-12-29 | 09:40, 10:20, 11:20, 14:10, 14:50, 16:10 |

One “More Times” click advanced to 30 December, with 09:40 and 14:10 visible.
The next click advanced to 31 December–4 January with the explicit message “No appointments are available on these dates.” This range included Sunday 3 January: Sundays must not be silently omitted on the strength of the “next working day” text.
The next click advanced to 5–9 January with the same no-availability message.

20 time buttons across six dates were observed. Earliest confirmed: 21 December 2026, 09:30 SGT. Availability can change. Initial and intermediate dates were skipped by the calendar; full coverage was **not established**. The navigation controls were the only controls clicked.

## Standalone application validation

Pinned Playwright 1.62.0 Chromium headless: CHECK_FAILED, TLS category, exit 2. Certificate verification was preserved.
Pinned Chromium headed on the shared display: CHECK_FAILED, browser startup category, exit 2. No application calendar observations were possible in that mode.
See `live-headless/` and `live-headed/` for machine-readable results and redacted diagnostics.
The managed browser's successful render does not validate the application's independent browser setup or GitHub-hosted runners.

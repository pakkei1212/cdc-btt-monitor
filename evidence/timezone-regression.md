# GitHub calendar timezone verification regression

The user-triggered dry run https://github.com/pakkei1212/cdc-btt-monitor/actions/runs/47976102475 reached the calendar but exited 2 with CHECK_FAILED: Calendar timezone is not Singapore GMT+08:00.

Its uploaded calendar HTML contains `Time Zone: Singapore (GMT+08:00)`. The initial displayed dates were 8–12 December 2026 with explicit no availability; no later dates were inspected by that failed run. This is not evidence that the full booking window was unavailable.

A deterministic Chromium regression reproduces the same failure with `text-transform: uppercase`: Playwright inner_text returns `SINGAPORE (GMT+08:00)` and the original case-sensitive substring check rejects it. The regression failed against the previous implementation before the fix.

The fix normalises case and whitespace while still requiring the Time Zone label, Singapore, and the exact GMT+08:00 offset. Regression tests also reject missing offsets, other offsets and other timezone names. No availability or coverage requirement was relaxed.

## Live verification after the fix

Fresh dry run: https://github.com/pakkei1212/cdc-btt-monitor/actions/runs/47976665657
Commit: 0e7e155643d5f3653142eb2cf7d46469dbdc3beb
Time: 8 December 2026, 11:10 SGT.
Outcome: successful; verified counter calendar; NO_AVAILABILITY; all 29 relevant dates from 8 December 2026 through 5 January 2027 inspected across six displayed ranges. Coverage complete, no errors, no email sent. This supersedes the earlier full-coverage blocker for this observed run; availability remains time-dependent. See github-dry-run-result.json.

Gmail test workflow also succeeded, and the user confirmed receipt: https://github.com/pakkei1212/cdc-btt-monitor/actions/runs/47975582724. Official CDC access-rule review and standalone BTT eligibility are still unresolved. Scheduled monitoring remains unactivated.

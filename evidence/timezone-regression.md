# GitHub calendar timezone verification regression

The user-triggered dry run https://github.com/pakkei1212/cdc-btt-monitor/actions/runs/47976102475 reached the calendar but exited 2 with CHECK_FAILED: Calendar timezone is not Singapore GMT+08:00.

Its uploaded calendar HTML contains `Time Zone: Singapore (GMT+08:00)`. The initial displayed dates were 8–12 December 2026 with explicit no availability; no later dates were inspected by that failed run. This is not evidence that the full booking window was unavailable.

A deterministic Chromium regression reproduces the same failure with `text-transform: uppercase`: Playwright inner_text returns `SINGAPORE (GMT+08:00)` and the original case-sensitive substring check rejects it. The regression failed against the previous implementation before the fix.

The fix normalises case and whitespace while still requiring the Time Zone label, Singapore, and the exact GMT+08:00 offset. Regression tests also reject missing offsets, other offsets and other timezone names. No availability or coverage requirement was relaxed.

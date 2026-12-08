# Implementation plan

1. Inspect public access rules and official/calendar pages without bypassing denial. Record observed DOM only; do not present synthetic selectors as live selectors.
2. Implement validated configuration, explicit result models, conservative coverage accounting, a read-only Playwright adapter, retries and diagnostics.
3. Exercise the traversal engine with deterministic rendered local fixtures, mock SMTP, and test failures that must never yield NO_AVAILABILITY.
4. Prepare opt-in scheduled workflows, Windows setup and deployment instructions.
5. Run permitted live validation and report every acceptance criterion. If DOM inspection or category verification is blocked, keep live operation fail-closed and clearly document the missing integration.

No remote repository, push, scheduled activation or real email without approval.

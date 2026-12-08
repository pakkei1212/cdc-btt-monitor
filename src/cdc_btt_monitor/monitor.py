import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from .models import Result, CheckError, SGT, Status
from .calendar import AcuityCalendar
from .browser import open_browser, navigate, translate_error, evidence
from .notifier import notify
from .oauth import OAuthError

LOG = logging.getLogger(__name__)


def inspect_calendar(adapter, result):
    result.expected_window_days = adapter.verify()
    result.verified = True
    result.warnings.append("Official CDC linkage and BTT-only eligibility require independent confirmation; live calendar identity checked by URL and visible service content.")
    expected = {adapter.today + timedelta(days=i) for i in range(result.expected_window_days + 1)}
    seen = set()
    previous_last = None
    for _ in range(32):
        snapshot = adapter.snapshot()
        if snapshot.signature in seen:
            raise CheckError("navigation", "Repeated date range")
        seen.add(snapshot.signature)
        result.visited_ranges.append([d.isoformat() for d in snapshot.displayed_dates])
        if previous_last and min(snapshot.displayed_dates) <= previous_last:
            raise CheckError("navigation", "Date ranges overlap or move backwards")
        previous_last = max(snapshot.displayed_dates)
        result.inspected_dates.extend(snapshot.dates)
        result.slots.extend(snapshot.slots)
        LOG.info(json.dumps({"execution_id": result.execution_id, "event": "range_inspected", "range": result.visited_ranges[-1], "confirmed_slots": len(snapshot.slots)}))
        if expected <= set(result.inspected_dates):
            result.coverage_complete = True
            return
        if max(snapshot.displayed_dates) >= max(expected):
            raise CheckError("coverage", "Reached window boundary with unverified dates; omitted/non-working days are not assumed unavailable")
        adapter.advance(snapshot.signature)
    raise CheckError("navigation", "Navigation iteration limit reached")


def run(config, browser_factory=open_browser, sleeper=time.sleep):
    config.validate()
    result = Result(str(uuid.uuid4()), config.calendar_url, datetime.now(SGT))
    directory = config.output_dir / result.execution_id
    directory.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        page = None
        console_errors = []
        try:
            with browser_factory(config) as page:
                page.on("console", lambda msg: console_errors.append("error") if msg.type == "error" else None)
                page.on("pageerror", lambda error: console_errors.append("javascript_error"))
                try:
                    navigate(page, config.calendar_url)
                    inspect_calendar(AcuityCalendar(page, config.calendar_url, result.started_at.date()), result)
                    evidence(page, directory / f"attempt-{attempt + 1}", config, console_errors)
                except Exception as exc:
                    evidence(page, directory / f"attempt-{attempt + 1}", config, console_errors, exc)
                    raise
            break
        except Exception as exc:
            error = translate_error(exc)
            if page is None:
                evidence(None, directory / f"attempt-{attempt + 1}", config, console_errors, exc)
            if error.transient and attempt < 2 and not result.inspected_dates and not result.slots:
                result.warnings.append(f"Transient {error.category} on attempt {attempt + 1}; retrying")
                sleeper(2 ** (attempt + 1))
                continue
            result.errors.append({"category": error.category, "description": config.redact(str(error)), "attempt": attempt + 1})
            break
    result.finish()
    try:
        notify(result, config)
    except Exception as exc:
        result.email_outcome = "failed"
        result.errors.append({"category": "oauth" if isinstance(exc, OAuthError) else "smtp", "description": str(exc) if isinstance(exc, OAuthError) else f"Email delivery failed ({type(exc).__name__}); check provider configuration"})
        evidence(None, directory / "smtp", config, [], exc)
    payload = config.redact(json.dumps(result.to_dict(), default=str, indent=2))
    (directory / "result.json").write_text(payload, encoding="utf-8")
    LOG.info(config.redact(json.dumps(result.to_dict(), default=str)))
    return result


def exit_code(result):
    if result.email_outcome == "failed":
        return 3
    # Alert on positively confirmed slots even if traversal fails, but surface failure in Actions.
    if not result.coverage_complete or result.errors:
        return 2
    return 0 if result.status in (Status.AVAILABLE, Status.NO_AVAILABILITY) else 2

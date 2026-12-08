import argparse
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from .config import Config, CALENDAR_URL
from .models import Result, SGT
from .monitor import run, exit_code
from .notifier import test_email
from .oauth import OAuthError


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only CDC counter eAppointment monitor")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--send-email", action="store_true")
    mode.add_argument("--test-email", action="store_true", help="Explicitly send a real configuration test; no calendar access")
    browser = parser.add_mutually_exclusive_group()
    browser.add_argument("--headed", action="store_true")
    browser.add_argument("--headless", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args(argv)
    started_at = datetime.now(SGT)
    try:
        config = Config.from_env()
        if args.headed or args.headless:
            config.headless = not args.headed
        if args.dry_run or args.send_email:
            config.dry_run = not args.send_email
        config.output_dir = args.output_dir
        config.log_level = args.log_level or config.log_level
        logging.basicConfig(level=config.log_level, format="%(message)s")
        if args.test_email:
            config.validate(email=True)
            test_email(config)
            print(json.dumps({"email_outcome": "test_sent"}))
            return 0
        if not config.dry_run:
            config.validate(email=True)
        return exit_code(run(config))
    except Exception as exc:
        # Arbitrary SMTP/provider exception text can contain secrets: report type only.
        result = Result(str(uuid.uuid4()), CALENDAR_URL, started_at)
        result.errors.append({"category": "configuration_or_email", "description": str(exc) if isinstance(exc, OAuthError) else f"Configuration or explicit email test failed ({type(exc).__name__}); check configured environment variables"})
        result.email_outcome = "failed" if args.test_email else "not_requested"
        payload = json.dumps(result.finish().to_dict(), default=str, indent=2)
        print(payload)
        try:
            directory = args.output_dir / result.execution_id
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "result.json").write_text(payload, encoding="utf-8")
        except OSError:
            pass  # The same machine-readable result remains on stdout.
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

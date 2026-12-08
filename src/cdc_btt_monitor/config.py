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
        if email:
            if not all((self.smtp_host, self.email_from, self.email_to)):
                raise ValueError("SMTP_HOST, EMAIL_FROM and EMAIL_TO are required")
            if bool(self.smtp_username) != bool(self.smtp_password):
                raise ValueError("SMTP username and password must be configured together")
            if any(ch in self.email_from + self.email_to for ch in "\r\n"):
                raise ValueError("Email headers must not contain newlines")

    def redact(self, text):
        for value in (self.smtp_password, self.smtp_username, self.email_from, self.email_to):
            if value:
                text = text.replace(value, "[REDACTED]")
        return text

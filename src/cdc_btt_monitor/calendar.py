"""DOM adapter based on the Acuity weekly calendar observed on 2026-12-08.

Only navigation buttons are clicked. Time buttons are read, never clicked.
Missing days (including Sundays) are unknown, not assumed unavailable.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from .models import CheckError, SGT, SERVICE, Slot

REGION = "#weekly-calendar-region"
NO_AVAILABILITY = "No appointments are available on these dates."
DATE_RE = re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2})(?:,? (\d{4}))?$")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def booking_window(text: str) -> int:
    match = re.search(r"Appointments are available for booking up to (\d+) (weeks?|days?) in advance", text, re.I)
    if not match:
        raise CheckError("policy", "Advertised booking-window policy missing or unrecognised")
    n = int(match[1]) * (7 if match[2].lower().startswith("week") else 1)
    if not 1 <= n <= 84:
        raise CheckError("policy", "Advertised booking window outside supported 1–84 days")
    return n


def parse_date(label: str, start: date, end: date, weekday: str | None = None) -> date:
    match = DATE_RE.fullmatch(label.strip())
    if not match:
        raise CheckError("parsing", "Unrecognised date label")
    candidates = []
    years = [int(match[3])] if match[3] else range(start.year, end.year + 1)
    for year in years:
        try:
            d = date(year, MONTHS.index(match[1]) + 1, int(match[2]))
        except ValueError:
            continue
        if start <= d <= end and (weekday is None or WEEKDAYS[d.weekday()] == weekday):
            candidates.append(d)
    if len(candidates) != 1:
        raise CheckError("parsing", "Date outside window, ambiguous, or weekday mismatch")
    return candidates[0]


def parse_time(label: str):
    for fmt in ("%H:%M", "%I:%M %p"):
        try:
            return datetime.strptime(label.strip().upper(), fmt).time()
        except ValueError:
            pass
    raise CheckError("parsing", "Unrecognised appointment time")


def detect_access(text: str):
    if re.search(r"captcha|verify (?:that )?you are human|access denied|access forbidden|too many requests|automated (?:access|traffic).*(?:blocked|denied)", text, re.I):
        raise CheckError("access_denied", "Access restriction or human verification detected; no retry")


@dataclass
class Snapshot:
    dates: list[date]
    slots: list[Slot]
    signature: str
    displayed_dates: list[date]


class AcuityCalendar:
    def __init__(self, page, url: str, today: date, timeout_ms=15000):
        self.page, self.url, self.today = page, url, today
        self.timeout_ms = timeout_ms
        self.days = None

    def verify(self):
        detect_access(self.page.locator("body").inner_text())
        self.page.get_by_role("heading", name="COMFORTDELGRO DRIVING CENTRE PTE. LTD", exact=True).wait_for(timeout=self.timeout_ms)
        text = self.page.locator("body").inner_text()
        if "Counter Services by Appointment Only. No Walk-ins." not in text:
            raise CheckError("verification", "Expected CDC counter service was not established")
        self.days = booking_window(text)
        self.wait_ready()
        # inner_text reflects CSS text-transform (the live label is uppercase).
        # Normalise presentation only; still require Singapore and the exact offset.
        timezone_text = " ".join(self.page.locator(REGION).inner_text().split()).casefold()
        if not re.search(r"\btime zone:\s*singapore\s*\(gmt\+08:00\)", timezone_text):
            raise CheckError("verification", "Calendar timezone is not Singapore GMT+08:00")
        return self.days

    def wait_ready(self, previous=None):
        try:
            self.page.wait_for_function("""({selector, previous, empty}) => {
                const r = document.querySelector(selector);
                if (!r || !r.getClientRects().length || r.getAttribute('aria-busy') === 'true') return false;
                const label = r.getAttribute('aria-label');
                if (!label || (previous && label === previous)) return false;
                const times = [...r.querySelectorAll('button.time-selection')].some(b => b.getClientRects().length);
                return times || r.innerText.includes(empty);
            }""", arg={"selector": REGION, "previous": previous, "empty": NO_AVAILABILITY}, timeout=self.timeout_ms)
        except PlaywrightTimeout as exc:
            detect_access(self.page.locator("body").inner_text())
            raise CheckError("navigation" if previous else "rendering", "Calendar did not render a new, explicit availability state") from exc

    def snapshot(self) -> Snapshot:
        detect_access(self.page.locator("body").inner_text())
        region = self.page.locator(REGION)
        end = self.today + timedelta(days=self.days)
        labels = region.locator("p").evaluate_all("""els => els.filter(e => e.getClientRects().length).map(e => ({
            label: e.innerText.trim(), weekday: e.previousElementSibling?.innerText.trim()
        }))""")
        dates = []
        for item in labels:
            if DATE_RE.fullmatch(item["label"]):
                if item["weekday"] not in WEEKDAYS:
                    raise CheckError("structure", "Date lacks its observed weekday heading")
                dates.append(parse_date(item["label"], self.today, end + timedelta(days=6), item["weekday"]))
        if not dates or dates != sorted(set(dates)):
            raise CheckError("structure", "Missing, duplicate or unordered date columns")
        slots = []
        buttons = region.locator("button.time-selection")
        for i in range(buttons.count()):
            button = buttons.nth(i)
            if not button.is_visible() or not button.is_enabled() or button.get_attribute("aria-disabled") == "true":
                continue
            label = button.get_attribute("aria-label") or ""
            match = re.fullmatch(r"(.+?), (Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (.+)", label)
            if not match:
                raise CheckError("parsing", "Time button has an unrecognised accessible label")
            d = parse_date(match[3], self.today, end, match[2])
            if d not in dates:
                raise CheckError("structure", "Time button does not belong to a displayed date")
            t = parse_time(match[1])
            if parse_time(button.inner_text()) != t:
                raise CheckError("parsing", "Visible time conflicts with accessible label")
            slots.append(Slot(datetime.combine(d, t, SGT), SERVICE, self.url, datetime.now(SGT)))
        if not slots and NO_AVAILABILITY not in region.inner_text():
            raise CheckError("rendering", "No enabled times and no explicit no-availability message")
        # With slots present, absence of a time in another column is not proof of no availability.
        inspected = dates if NO_AVAILABILITY in region.inner_text() else sorted({s.starts_at.date() for s in slots})
        if slots and NO_AVAILABILITY in region.inner_text():
            raise CheckError("structure", "Conflicting availability states")
        signature = region.get_attribute("aria-label")
        return Snapshot([d for d in inspected if d <= end], slots, signature, dates)

    def advance(self, previous):
        button = self.page.locator(REGION).get_by_role("button", name="More Times", exact=True)
        if button.count() != 1 or not button.is_visible() or not button.is_enabled() or button.get_attribute("aria-disabled") == "true":
            raise CheckError("navigation", "No usable More Times control before verified full coverage")
        button.click(timeout=self.timeout_ms)
        self.wait_ready(previous)

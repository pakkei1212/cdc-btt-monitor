"""Fresh unauthenticated browser contexts; no requests to private APIs."""
import json
import re
import traceback
from contextlib import contextmanager
from playwright.sync_api import sync_playwright, Error as PlaywrightError, TimeoutError as PlaywrightTimeout
from .models import CheckError


def translate_error(exc):
    if isinstance(exc, CheckError):
        return exc
    if isinstance(exc, PlaywrightTimeout):
        return CheckError("timeout", "Browser operation timed out", transient=True)
    message = str(exc)
    if "ERR_CERT" in message:
        return CheckError("tls", "Browser certificate validation failed; TLS verification remains enabled")
    if any(s in message for s in ("ERR_NAME_NOT_RESOLVED", "ERR_CONNECTION", "ERR_TIMED_OUT", "ERR_NETWORK")):
        return CheckError("network", "Browser DNS or connection failure", transient=True)
    if isinstance(exc, PlaywrightError):
        return CheckError("browser", "Browser startup or DOM operation failed")
    return CheckError("internal", f"Unexpected {type(exc).__name__}; inspect redacted traceback")


def navigate(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
    if response is None:
        raise CheckError("http", "Navigation did not return a response")
    if response.status in (401, 403, 429):
        raise CheckError("access_denied", f"HTTP {response.status}; no retry")
    if response.status >= 400:
        raise CheckError("http", f"HTTP {response.status}", transient=response.status >= 500)
    if page.url != url:
        raise CheckError("verification", "Calendar redirected; inspect official public link manually")


@contextmanager
def open_browser(config):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=config.headless)
        try:
            context = browser.new_context(timezone_id=config.timezone, locale=config.locale,
                                          viewport={"width": 1280, "height": 900})
            page = context.new_page()
            page.set_default_timeout(15000)
            yield page
        finally:
            browser.close()


def evidence(page, directory, config, console_errors, exc=None):
    """Export a minimal DOM without scripts, inputs, links, tokens or hidden data.

    Screenshots mask user-input controls. No authenticated contexts are used.
    Console text is omitted because third-party messages can contain tokens/PII.
    """
    directory.mkdir(parents=True, exist_ok=True)
    if exc:
        # Do not retain arbitrary exception payloads (SMTP can echo authentication data).
        frames = ''.join(traceback.format_tb(exc.__traceback__))
        (directory / "traceback.txt").write_text(config.redact(frames + type(exc).__name__), encoding="utf-8")
    (directory / "console-errors.json").write_text(json.dumps({"error_count": len(console_errors), "messages": "omitted to avoid third-party tokens or personal data"}), encoding="utf-8")
    if page is None:
        return
    try:
        # Allow only public calendar text lines matching the known presentation.
        safe = page.locator("#weekly-calendar-region").evaluate("""el => {
            const copy = el.cloneNode(true);
            copy.querySelectorAll('script,style,input,textarea,select,iframe,a').forEach(e=>e.remove());
            for (const e of [copy, ...copy.querySelectorAll('*')]) {
                for (const a of [...e.attributes]) if (!['role','aria-label','disabled'].includes(a.name)) e.removeAttribute(a.name);
            }
            return copy.outerHTML;
        }""") if page.locator("#weekly-calendar-region").count() else "<p>No recognised calendar region was rendered.</p>"
        # Public unauthenticated region only; never export full raw document/session state.
        safe = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[REDACTED EMAIL]', safe)
        (directory / "calendar.html").write_text(config.redact(safe), encoding="utf-8")
        region = page.locator("#weekly-calendar-region")
        if region.count() and region.is_visible():
            region.screenshot(path=str(directory / "calendar.png"), mask=region.locator("input,textarea,select").all())
        else:
            # Mask all unknown content on failure pages rather than capture potential personal data.
            page.screenshot(path=str(directory / "page.png"), mask=[page.locator("body")])
    except Exception:
        (directory / "capture-warning.txt").write_text("Browser evidence capture unavailable; see result and traceback.", encoding="utf-8")

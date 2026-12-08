import json
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()

@pytest.fixture
def page(browser):
    context = browser.new_context(timezone_id="Asia/Singapore", locale="en-SG")
    page = context.new_page()
    page.set_default_timeout(800)
    yield page
    assert page.locator('body').get_attribute('data-forbidden') is None
    context.close()

@pytest.fixture
def fixture_page(page):
    template = (Path(__file__).parent / 'fixtures/calendar.html').read_text()
    def load(scenario):
        page.set_content(template.replace('__SCENARIO__', json.dumps(scenario)))
        return page
    return load

"""Full monitor pipeline against intercepted local fixture HTML; no network/SMTP."""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import json
from unittest.mock import MagicMock
from cdc_btt_monitor.config import Config, CALENDAR_URL
from cdc_btt_monitor.models import SGT, Status
from cdc_btt_monitor.monitor import run, exit_code
from test_calendar import ranges


def test_pipeline_available_sends_mock_email(browser,monkeypatch,tmp_path):
    template=(Path(__file__).parent/'fixtures/calendar.html').read_text()
    rs=ranges(datetime.now(SGT).date(),2)
    @contextmanager
    def factory(config):
        context=browser.new_context(timezone_id='Asia/Singapore')
        context.route('**/*',lambda route: route.fulfill(status=200,content_type='text/html',body=template.replace('__SCENARIO__',json.dumps({'ranges':rs}))))
        page=context.new_page()
        try:yield page
        finally:
            assert page.locator('body').get_attribute('data-forbidden') is None
            context.close()
    smtp=MagicMock();smtp.return_value.__enter__.return_value.send_message.return_value={}
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',smtp)
    r=run(Config(output_dir=tmp_path,dry_run=False,smtp_host='smtp.example.invalid',email_from='a@example.invalid',email_to='b@example.invalid'),browser_factory=factory)
    assert r.status==Status.AVAILABLE and r.email_outcome=='sent' and exit_code(r)==0
    assert len(r.slots)==10
    assert list(tmp_path.glob('*/attempt-1/calendar.png'))
    assert list(tmp_path.glob('*/attempt-1/calendar.html'))
    assert 'b@example.invalid' not in next(tmp_path.glob('*/result.json')).read_text()


def test_generic_http_200_fails(browser,tmp_path):
    @contextmanager
    def factory(config):
        context=browser.new_context()
        context.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html',body='<h1>Welcome</h1>'))
        page=context.new_page()
        try:yield page
        finally:context.close()
    # Exercise the HTTP path with a short adapter timeout, without live access.
    from cdc_btt_monitor.browser import navigate
    from cdc_btt_monitor.calendar import AcuityCalendar
    from cdc_btt_monitor.monitor import inspect_calendar
    from cdc_btt_monitor.models import Result
    with factory(None) as page:
        navigate(page,CALENDAR_URL)
        r=Result('generic',CALENDAR_URL,datetime.now(SGT))
        try:inspect_calendar(AcuityCalendar(page,CALENDAR_URL,datetime.now(SGT).date(),timeout_ms=100),r)
        except Exception:r.errors.append({'category':'rendering'})
        assert r.finish().status==Status.CHECK_FAILED

from contextlib import contextmanager
from datetime import datetime, timedelta, date
from unittest.mock import MagicMock
import json
import pytest
from cdc_btt_monitor.config import Config, CALENDAR_URL
from cdc_btt_monitor.models import Result, SGT, Status, CheckError
from cdc_btt_monitor.monitor import run, exit_code
from cdc_btt_monitor.browser import navigate, translate_error
from cdc_btt_monitor.__main__ import main

@pytest.mark.parametrize('status',[401,403,429,404,500])
def test_http_errors(status):
    page=MagicMock();page.goto.return_value.status=status
    with pytest.raises(CheckError) as e:navigate(page,CALENDAR_URL)
    assert e.value.transient==(status==500)

@pytest.mark.parametrize('transient,attempts',[(True,3),(False,1)])
def test_bounded_retry(tmp_path,transient,attempts):
    calls=[];sleeps=[]
    @contextmanager
    def factory(config):
        calls.append(1)
        raise CheckError('network' if transient else 'access_denied','Failure',transient)
        yield
    r=run(Config(output_dir=tmp_path),browser_factory=factory,sleeper=sleeps.append)
    assert len(calls)==attempts
    assert sleeps==([2,4] if transient else [])
    assert r.status==Status.CHECK_FAILED and exit_code(r)==2
    artifact=json.loads(next(tmp_path.glob('*/result.json')).read_text())
    assert artifact['status']=='CHECK_FAILED'
    assert list(tmp_path.glob('*/attempt-1/traceback.txt'))


def test_unknown_verification_discards_slots():
    r=Result('test',CALENDAR_URL,datetime.now(SGT),coverage_complete=True).finish()
    assert r.status==Status.CHECK_FAILED


def test_complete_no_availability_exit():
    r=Result('test',CALENDAR_URL,datetime.now(SGT),verified=True,coverage_complete=True).finish()
    assert r.status==Status.NO_AVAILABILITY and exit_code(r)==0
    r.email_outcome='failed'
    assert exit_code(r)==3


def test_cli_conflicting_modes():
    with pytest.raises(SystemExit):main(['--dry-run','--send-email'])


def test_smtp_failure_is_redacted(monkeypatch,tmp_path):
    from cdc_btt_monitor.models import Slot,SERVICE
    @contextmanager
    def factory(config):yield MagicMock()
    monkeypatch.setattr('cdc_btt_monitor.monitor.navigate',lambda *a:None)
    def inspect(adapter,r):
        r.verified=True;r.coverage_complete=True
        r.slots=[Slot(datetime.now(SGT),SERVICE,CALENDAR_URL,datetime.now(SGT))]
    monkeypatch.setattr('cdc_btt_monitor.monitor.inspect_calendar',inspect)
    monkeypatch.setattr('cdc_btt_monitor.monitor.evidence',lambda *a:None)
    def fail(*args):raise RuntimeError('password-secret private@example.invalid')
    monkeypatch.setattr('cdc_btt_monitor.monitor.notify',fail)
    r=run(Config(output_dir=tmp_path,smtp_password='password-secret'),browser_factory=factory)
    assert r.status==Status.AVAILABLE and exit_code(r)==3
    text=next(tmp_path.glob('*/result.json')).read_text()
    assert 'password-secret' not in text and 'private@example.invalid' not in text


def test_invalid_config_still_writes_result(monkeypatch,tmp_path,capsys):
    monkeypatch.setenv('SMTP_PORT','not-a-port-secret')
    assert main(['--dry-run','--output-dir',str(tmp_path)])==3
    text=next(tmp_path.glob('*/result.json')).read_text()
    assert json.loads(text)['status']=='CHECK_FAILED'
    assert 'not-a-port-secret' not in text
    assert 'not-a-port-secret' not in capsys.readouterr().out

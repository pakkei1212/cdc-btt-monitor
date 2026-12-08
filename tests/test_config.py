from dataclasses import replace
import pytest
from cdc_btt_monitor.config import Config, validate_url, CALENDAR_URL, boolean

@pytest.mark.parametrize('url',[CALENDAR_URL.replace('15643979','1'),CALENDAR_URL.replace('4222722','2'),CALENDAR_URL.replace('https:','http:'),CALENDAR_URL+'&email=test',CALENDAR_URL.replace('app.acuityscheduling.com','example.com')])
def test_url_validation(url):
    with pytest.raises(ValueError):validate_url(url)


def test_safe_defaults(monkeypatch):
    monkeypatch.delenv('DRY_RUN',raising=False)
    assert Config.from_env().dry_run

@pytest.mark.parametrize('kwargs',[{'smtp_security':'none'},{'smtp_port':0},{'timezone':'UTC'},{'log_level':'NOPE'}])
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):replace(Config(),**kwargs).validate()


def test_boolean():
    with pytest.raises(ValueError):boolean('yes')
    assert boolean('TRUE')


def test_email_requires_config():
    with pytest.raises(ValueError):Config().validate(email=True)


def test_secrets_redacted():
    c=Config(smtp_username='private-user',smtp_password='secret-token',email_from='me@example.com',email_to='you@example.com')
    assert c.redact('private-user secret-token me@example.com you@example.com')=='[REDACTED] [REDACTED] [REDACTED] [REDACTED]'
    assert 'secret-token' not in repr(c)

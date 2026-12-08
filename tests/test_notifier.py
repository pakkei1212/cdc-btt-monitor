from datetime import datetime
from unittest.mock import MagicMock
import smtplib
import pytest
from cdc_btt_monitor.config import Config, CALENDAR_URL
from cdc_btt_monitor.models import Result, Slot, SGT, SERVICE
from cdc_btt_monitor.notifier import notify, format_email

@pytest.fixture
def config():
    return Config(dry_run=False,smtp_host='smtp.example.invalid',smtp_username='user-secret',smtp_password='password-secret',email_from='from@example.invalid',email_to='to@example.invalid')

@pytest.fixture
def available():
    now=datetime.now(SGT)
    r=Result('test',CALENDAR_URL,now,verified=True,coverage_complete=True)
    r.slots=[Slot(now,SERVICE,CALENDAR_URL,now)]
    return r.finish()

@pytest.mark.parametrize('security',['starttls','tls'])
def test_sends_only_confirmed_slots(monkeypatch,config,available,security):
    factory=MagicMock();factory.return_value.__enter__.return_value.send_message.return_value={}
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',factory)
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP_SSL',factory)
    config.smtp_security=security
    notify(available,config)
    smtp=factory.return_value.__enter__.return_value
    smtp.send_message.assert_called_once()
    if security=='starttls':
        assert smtp.starttls.call_args.kwargs['context'].check_hostname
    else:assert factory.call_args.kwargs['context'].check_hostname
    assert available.email_outcome=='sent'


def test_dry_run_redacts_and_does_not_send(monkeypatch,capsys,config,available):
    factory=MagicMock();monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',factory)
    config.dry_run=True
    notify(available,config)
    factory.assert_not_called()
    output=capsys.readouterr().out
    assert 'Earliest confirmed slot' in output
    assert config.email_to not in output and config.smtp_password not in output

@pytest.mark.parametrize('verified,complete',[(True,True),(False,False),(True,False)])
def test_no_unconfirmed_email(monkeypatch,config,verified,complete):
    factory=MagicMock();monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',factory)
    r=Result('test',CALENDAR_URL,datetime.now(SGT),verified=verified,coverage_complete=complete).finish()
    notify(r,config)
    factory.assert_not_called()


def test_smtp_failure(monkeypatch,config,available):
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',MagicMock(side_effect=smtplib.SMTPAuthenticationError(535,b'bad credentials')))
    with pytest.raises(smtplib.SMTPAuthenticationError):notify(available,config)


def test_partial_email_wording(config,available):
    available.coverage_complete=False
    body=format_email(available,config).get_content()
    assert 'Earliest confirmed slot' in body and 'Calendar coverage: Partial' in body
    assert 'eligibility not independently verified' in body

from dataclasses import replace
from io import BytesIO
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.error import HTTPError, URLError

import pytest
from cdc_btt_monitor import oauth
from cdc_btt_monitor.config import Config
from cdc_btt_monitor.notifier import send
from email.message import EmailMessage

CLIENT = '11111111-2222-3333-4444-555555555555'
PAIR = {'access_token':'access-secret','refresh_token':'renewed-secret','token_type':'Bearer','expires_in':3600}

@pytest.fixture(autouse=True)
def isolate_actions_environment(monkeypatch):
    # These local/file tests also run inside GitHub CI; opt into Actions per test.
    monkeypatch.delenv('GITHUB_ACTIONS', raising=False)
    monkeypatch.delenv('GITHUB_REPOSITORY', raising=False)

@pytest.fixture
def config(tmp_path):
    file=tmp_path/'refresh-token'
    oauth.save_token(file,'old-secret')
    return Config(smtp_auth='microsoft_oauth',smtp_host='smtp-mail.outlook.com',smtp_username='self@hotmail.com',
                  email_from='self@hotmail.com',email_to='self@hotmail.com',microsoft_client_id=CLIENT,microsoft_token_file=file)


def test_refresh_persists_before_smtp(monkeypatch,config):
    post=MagicMock(return_value=PAIR);monkeypatch.setattr(oauth,'post',post)
    assert oauth.access_token(config)=='access-secret'
    assert oauth.read_token(config.microsoft_token_file)=='renewed-secret'
    endpoint,data=post.call_args.args
    assert endpoint=='token' and data['grant_type']=='refresh_token'
    assert data['refresh_token']=='old-secret' and data['scope']==oauth.SCOPE
    if os.name=='posix':assert config.microsoft_token_file.stat().st_mode & 0o777==0o600


def test_github_rotation_uses_stdin_not_arguments(monkeypatch,config):
    c=replace(config,microsoft_token_file=None,microsoft_refresh_token='old-secret',oauth_github_repository='owner/repo',oauth_secrets_token='pat-secret')
    monkeypatch.setattr(oauth,'post',lambda *a:PAIR)
    call=MagicMock(return_value=SimpleNamespace(returncode=0));monkeypatch.setattr(oauth.subprocess,'run',call)
    monkeypatch.setenv('GH_DEBUG','api')
    assert oauth.access_token(c)=='access-secret'
    args,kwargs=call.call_args
    assert args[0]==['gh','secret','set','MICROSOFT_REFRESH_TOKEN','--repo','owner/repo']
    assert kwargs['input']=='renewed-secret' and kwargs['env']['GH_TOKEN']=='pat-secret'
    assert 'GH_DEBUG' not in kwargs['env'] and kwargs['env']['GH_HOST']=='github.com'
    assert kwargs['stdout']==oauth.subprocess.DEVNULL and kwargs['stderr']==oauth.subprocess.DEVNULL


def test_failed_rotation_never_opens_smtp(monkeypatch,config):
    c=replace(config,microsoft_token_file=None,microsoft_refresh_token='old-secret',oauth_github_repository='owner/repo',oauth_secrets_token='pat-secret')
    monkeypatch.setattr(oauth,'post',lambda *a:PAIR)
    monkeypatch.setattr(oauth.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=1))
    smtp=MagicMock();monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',smtp)
    with pytest.raises(oauth.OAuthError,match='refused'):send(EmailMessage(),c)
    smtp.assert_not_called()


def test_xoauth2_and_no_password_fallback(monkeypatch,config):
    monkeypatch.setattr(oauth,'post',lambda *a:PAIR)
    factory=MagicMock();smtp=factory.return_value.__enter__.return_value
    smtp.send_message.return_value={}
    order=[]
    smtp.starttls.side_effect=lambda **kw:order.append('tls')
    def auth(mechanism,callback,**kwargs):
        order.append('auth')
        assert mechanism=='XOAUTH2'
        assert callback()=='user=self@hotmail.com\x01auth=Bearer access-secret\x01\x01'
        assert callback(b'error challenge')==''
        assert oauth.read_token(config.microsoft_token_file)=='renewed-secret'
    smtp.auth.side_effect=auth
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',factory)
    send(EmailMessage(),config)
    assert order==['tls','auth']
    smtp.login.assert_not_called()
    smtp.send_message.assert_called_once()


def test_auth_rejection_does_not_send_or_fallback(monkeypatch,config):
    import smtplib
    monkeypatch.setattr(oauth,'post',lambda *a:PAIR)
    factory=MagicMock();smtp=factory.return_value.__enter__.return_value
    smtp.auth.side_effect=smtplib.SMTPAuthenticationError(535,b'token payload must not leak')
    monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',factory)
    with pytest.raises(smtplib.SMTPAuthenticationError):send(EmailMessage(),config)
    smtp.login.assert_not_called();smtp.send_message.assert_not_called()


@pytest.mark.parametrize('update',[
 {'smtp_host':'evil.example'}, {'smtp_port':465}, {'smtp_security':'tls'},
 {'smtp_password':'do-not-use'}, {'microsoft_client_id':'invalid'},
 {'smtp_username':'self\x01@hotmail.com'}, {'email_from':'other@hotmail.com'},
 {'microsoft_token_file':None}, {'microsoft_refresh_token':'two-sources'},
 {'microsoft_token_file':None,'microsoft_refresh_token':'old'},
 {'oauth_github_repository':'owner/repo'},
])
def test_invalid_configuration_rejected(config,update):
    with pytest.raises(oauth.OAuthError):replace(config,**update).validate(email=True)


def test_actions_requires_own_repository(monkeypatch,config):
    monkeypatch.setenv('GITHUB_ACTIONS','true');monkeypatch.setenv('GITHUB_REPOSITORY','owner/repo')
    with pytest.raises(oauth.OAuthError):config.validate(email=True)
    c=replace(config,microsoft_token_file=None,microsoft_refresh_token='token',oauth_github_repository='other/repo',oauth_secrets_token='pat')
    with pytest.raises(oauth.OAuthError):c.validate(email=True)
    c.oauth_github_repository='owner/repo';c.validate(email=True)


def test_personal_account_defaults(monkeypatch):
    for name in ('SMTP_HOST','EMAIL_FROM','EMAIL_TO'):monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv('SMTP_AUTH','microsoft_oauth');monkeypatch.setenv('SMTP_USERNAME','self@hotmail.com')
    c=Config.from_env()
    assert c.smtp_host=='smtp-mail.outlook.com' and c.email_from==c.email_to==c.smtp_username
    assert c.dry_run


def test_revoked_token_error_is_safe(monkeypatch,config):
    monkeypatch.setattr(oauth,'post',lambda *a:{'error':'invalid_grant','error_description':'access-secret old-secret'})
    with pytest.raises(oauth.OAuthError) as e:oauth.access_token(config)
    assert 'sign-in helper' in str(e.value) and 'secret' not in str(e.value)
    assert oauth.read_token(config.microsoft_token_file)=='old-secret'


@pytest.mark.parametrize('response',[{}, {'error':'invalid_client','error_description':'secret'},dict(PAIR,token_type='wrong'),dict(PAIR,expires_in=5),dict(PAIR,access_token='injection\x01')])
def test_bad_token_response(response):
    with pytest.raises(oauth.OAuthError):oauth.token_pair(response)


def test_device_flow_polling_and_slow_down(monkeypatch,tmp_path):
    responses=iter([
        {'user_code':'ABCD-EFGH','device_code':'device-secret','expires_in':900,'interval':5},
        {'error':'authorization_pending'}, {'error':'slow_down'}, PAIR])
    monkeypatch.setattr(oauth,'post',lambda *a:next(responses))
    elapsed=[0];sleeps=[];messages=[]
    def sleep(n):sleeps.append(n);elapsed[0]+=n
    dest=tmp_path/'refresh-token'
    oauth.device_sign_in(CLIENT,dest,emit=messages.append,sleep=sleep,clock=lambda:elapsed[0])
    assert sleeps==[5,5,10] and oauth.read_token(dest)=='renewed-secret'
    assert 'ABCD-EFGH' in '\n'.join(messages)
    assert not any(token in '\n'.join(messages) for token in ('device-secret','access-secret','renewed-secret'))


@pytest.mark.parametrize('error',['access_denied','authorization_declined','expired_token'])
def test_device_decline_expiry(monkeypatch,tmp_path,error):
    responses=iter([{'user_code':'ABCD','device_code':'device','expires_in':900}, {'error':error}])
    monkeypatch.setattr(oauth,'post',lambda *a:next(responses))
    with pytest.raises(oauth.OAuthError):oauth.device_sign_in(CLIENT,tmp_path/'refresh-token',emit=lambda x:None,sleep=lambda n:None,clock=lambda:0)
    assert not (tmp_path/'refresh-token').exists()


def test_device_deadline(monkeypatch,tmp_path):
    monkeypatch.setattr(oauth,'post',lambda endpoint,data:{'user_code':'ABCD','device_code':'device','expires_in':11} if endpoint=='devicecode' else {'error':'authorization_pending'})
    elapsed=[0]
    with pytest.raises(oauth.OAuthError,match='timed out'):
        oauth.device_sign_in(CLIENT,tmp_path/'refresh-token',emit=lambda x:None,sleep=lambda n:elapsed.__setitem__(0,elapsed[0]+n),clock=lambda:elapsed[0])
    assert elapsed[0]==10


def test_http_transport_hides_provider_body(monkeypatch):
    opener=MagicMock();opener.open.side_effect=HTTPError('https://login.microsoftonline.com',400,'bad',{},BytesIO(b'{"error":"invalid_grant","error_description":"private-secret"}'))
    monkeypatch.setattr(oauth,'build_opener',lambda *args:opener)
    response=oauth.post('token',{'refresh_token':'private-secret'})
    with pytest.raises(oauth.OAuthError) as e:oauth.token_pair(response)
    assert 'private-secret' not in str(e.value)
    request=opener.open.call_args.args[0]
    assert request.full_url==oauth.AUTHORITY+'/token'
    assert request.data==b'refresh_token=private-secret'


def test_no_redirect():
    with pytest.raises(oauth.OAuthError):oauth.NoRedirect().redirect_request(None,None,307,'redirect',{},'https://evil.example')


def test_no_secret_in_config_repr_or_redaction(config):
    config.microsoft_refresh_token='refresh-secret';config.oauth_secrets_token='pat-secret'
    assert 'refresh-secret' not in repr(config) and 'pat-secret' not in repr(config)
    assert config.redact('refresh-secret pat-secret')=='[REDACTED] [REDACTED]'


def test_unsafe_file_permissions(tmp_path):
    if os.name!='posix':pytest.skip('POSIX permissions')
    file=tmp_path/'refresh-token';file.write_text('token');file.chmod(0o644)
    with pytest.raises(oauth.OAuthError):oauth.read_token(file)


def test_file_write_failure_leaves_old_token(monkeypatch,config):
    monkeypatch.setattr(oauth.os,'replace',MagicMock(side_effect=OSError('private-secret')))
    with pytest.raises(oauth.OAuthError) as e:oauth.save_token(config.microsoft_token_file,'new-secret')
    assert 'private-secret' not in str(e.value)
    assert oauth.read_token(config.microsoft_token_file)=='old-secret'
    assert not list(config.microsoft_token_file.parent.glob('.oauth-*'))


def test_helper_rejected_inside_actions(monkeypatch):
    monkeypatch.setenv('GITHUB_ACTIONS','true')
    with pytest.raises(SystemExit):oauth.main([])


def test_dry_run_never_uses_oauth(monkeypatch,config,capsys):
    from cdc_btt_monitor.models import Result,Slot,SGT,SERVICE
    from cdc_btt_monitor.config import CALENDAR_URL
    from cdc_btt_monitor.notifier import notify
    from datetime import datetime
    now=datetime.now(SGT)
    r=Result('dry',CALENDAR_URL,now,verified=True,coverage_complete=True)
    r.slots=[Slot(now,SERVICE,CALENDAR_URL,now)];r.finish()
    config.dry_run=True
    refresh=MagicMock();monkeypatch.setattr('cdc_btt_monitor.notifier.access_token',refresh)
    smtp=MagicMock();monkeypatch.setattr('cdc_btt_monitor.notifier.smtplib.SMTP',smtp)
    notify(r,config)
    refresh.assert_not_called();smtp.assert_not_called()
    assert config.smtp_username not in capsys.readouterr().out


def test_oauth_failure_result_is_actionable_and_redacted(monkeypatch,tmp_path,capsys):
    from cdc_btt_monitor.__main__ import main
    monkeypatch.setenv('SMTP_AUTH','microsoft_oauth')
    monkeypatch.setenv('SMTP_USERNAME','private@hotmail.com')
    monkeypatch.setenv('MICROSOFT_CLIENT_ID',CLIENT)
    monkeypatch.setenv('MICROSOFT_TOKEN_FILE',str(tmp_path/'refresh-token'))
    for name in ('SMTP_PASSWORD','MICROSOFT_REFRESH_TOKEN','OAUTH_GITHUB_REPOSITORY','EMAIL_FROM','EMAIL_TO'):
        monkeypatch.delenv(name,raising=False)
    oauth.save_token(tmp_path/'refresh-token','old-private-token')
    monkeypatch.setattr(oauth,'post',lambda *a:{'error':'invalid_grant','error_description':'private@hotmail.com old-private-token'})
    assert main(['--test-email','--output-dir',str(tmp_path/'artifacts')])==3
    text=capsys.readouterr().out+next((tmp_path/'artifacts').glob('*/result.json')).read_text()
    assert 'sign-in helper' in text
    assert 'old-private-token' not in text and 'private@hotmail.com' not in text


def test_secret_persistence_transport_failure_is_safe(monkeypatch):
    monkeypatch.setattr(oauth.subprocess,'run',MagicMock(side_effect=OSError('private-token')))
    with pytest.raises(oauth.OAuthError) as e:oauth.save_github_secret('owner/repo','refresh-secret','pat-secret')
    assert 'private-token' not in str(e.value)


def test_device_rejects_untrusted_instructions(monkeypatch,tmp_path):
    monkeypatch.setattr(oauth,'post',lambda *a:{'user_code':'https://evil.invalid','device_code':'private','expires_in':900,'message':'send me credentials'})
    output=[]
    with pytest.raises(oauth.OAuthError):oauth.device_sign_in(CLIENT,tmp_path/'refresh-token',emit=output.append)
    assert output==[]

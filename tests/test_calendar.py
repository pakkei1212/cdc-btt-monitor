from datetime import date, datetime, timedelta, timezone
import pytest
from cdc_btt_monitor.calendar import AcuityCalendar, parse_date, parse_time, booking_window
from cdc_btt_monitor.config import CALENDAR_URL
from cdc_btt_monitor.models import CheckError, Result, SGT, Status
from cdc_btt_monitor.monitor import inspect_calendar


def ranges(start, slot_index=None):
    dates = [start + timedelta(days=i) for i in range(29)]
    result=[]
    for offset in range(0,29,5):
        ds=dates[offset:offset+5]
        # Slot-bearing ranges deliberately include slots for every displayed date,
        # otherwise coverage of empty columns must remain unknown.
        result.append({'dates':[d.isoformat() for d in ds], 'slots':[
            {'date':d.isoformat(),'time':t} for d in ds for t in ('09:30','14:10')
        ] if offset//5 == slot_index else []})
    return result


def check(fixture_page, scenario, start=date(2026,12,8)):
    page=fixture_page(scenario)
    result=Result('test',CALENDAR_URL,datetime.combine(start,datetime.min.time(),SGT))
    try:
        inspect_calendar(AcuityCalendar(page,CALENDAR_URL,start,timeout_ms=600),result)
    except Exception as exc:
        result.errors.append({'category':getattr(exc,'category','browser'),'description':str(exc)})
    return result.finish()


@pytest.mark.parametrize('start',[date(2026,12,8),date(2026,1,25),date(2026,12,24)])
@pytest.mark.parametrize('slot_index',[None,0,2])
def test_entire_window(fixture_page,start,slot_index):
    result=check(fixture_page,{'ranges':ranges(start,slot_index)},start)
    assert result.coverage_complete
    assert result.status == (Status.NO_AVAILABILITY if slot_index is None else Status.AVAILABLE)
    assert len(result.inspected_dates)==29
    assert len(result.visited_ranges)==6
    assert len(result.slots)==(0 if slot_index is None else 10)
    if slot_index==2:
        assert result.slots[0].starts_at.date()==start+timedelta(days=10)


def test_delayed_rendering(fixture_page):
    result=check(fixture_page,{'ranges':ranges(date(2026,12,8)), 'delay':100})
    assert result.status==Status.NO_AVAILABILITY


@pytest.mark.parametrize('failure',['noNav','stall','partial','changed'])
def test_later_failure_is_partial(fixture_page,failure):
    rs=ranges(date(2026,12,8));rs[1][failure]=True
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.PARTIAL_CHECK
    assert not result.coverage_complete


@pytest.mark.parametrize('failure',['blank','wrongType','captcha'])
def test_failed_pages_never_mean_unavailable(fixture_page,failure):
    result=check(fixture_page,{'ranges':ranges(date(2026,12,8)), failure:True})
    assert result.status==Status.CHECK_FAILED
    assert not result.coverage_complete


def test_initial_partial_content(fixture_page):
    result=check(fixture_page,{'ranges':[{'dates':['2026-12-08'],'partial':True}]})
    assert result.status==Status.CHECK_FAILED


def test_missing_dates(fixture_page):
    rs=ranges(date(2026,12,8));rs[1]['dates'].pop(1)
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.PARTIAL_CHECK
    assert result.errors[-1]['category']=='coverage'


def test_unexpected_date(fixture_page):
    rs=ranges(date(2026,12,8));rs[1]['dates'][0]='2026-11-01'
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.PARTIAL_CHECK


def test_confirmed_availability_survives_later_failure(fixture_page):
    rs=ranges(date(2026,12,8),0);rs[1]['stall']=True
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.AVAILABLE and len(result.slots)==10
    assert not result.coverage_complete
    assert any('earliest confirmed' in x for x in result.warnings)


def test_duplicate_slots(fixture_page):
    rs=ranges(date(2026,12,8),0);rs[0]['slots'].append(rs[0]['slots'][0])
    result=check(fixture_page,{'ranges':rs})
    assert len(result.slots)==10


def test_disabled_time_is_not_availability(fixture_page):
    result=check(fixture_page,{'ranges':[{'dates':['2026-12-08'],'slots':[{'date':'2026-12-08','time':'09:30','disabled':True}]}]})
    assert result.status==Status.CHECK_FAILED


def test_missing_slot_column_is_unknown(fixture_page):
    rs=ranges(date(2026,12,8),0);rs[0]['slots']=rs[0]['slots'][:2]
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.AVAILABLE and not result.coverage_complete


def test_repeated_range(fixture_page):
    rs=ranges(date(2026,12,8));rs[1]=rs[0]
    result=check(fixture_page,{'ranges':rs})
    assert result.status==Status.PARTIAL_CHECK


def test_weekday_and_year_parsing():
    assert parse_date('Jan 2',date(2026,12,20),date(2027,1,17),'Saturday')==date(2027,1,2)
    with pytest.raises(CheckError):parse_date('Jan 2',date(2026,12,20),date(2027,1,17),'Friday')
    with pytest.raises(CheckError):parse_date('Feb 30',date(2026,2,1),date(2026,3,1))
    assert parse_time('2:10 PM').hour==14
    with pytest.raises(CheckError):parse_time('25:30')
    dt=datetime.combine(date(2026,12,8),parse_time('09:30'),SGT)
    assert dt.astimezone(timezone.utc).hour==1


@pytest.mark.parametrize('policy,expected',[('4 weeks',28),('6 weeks',42),('14 days',14)])
def test_policy_changes(policy,expected):
    assert booking_window(f'Appointments are available for booking up to {policy} in advance.')==expected


def test_unknown_policy():
    with pytest.raises(CheckError):booking_window('Please book soon')


def test_uppercase_timezone_rendering(fixture_page):
    page=fixture_page({'ranges':ranges(date(2026,12,8))})
    page.add_style_tag(content='#weekly-calendar-region span { text-transform: uppercase; }')
    adapter=AcuityCalendar(page,CALENDAR_URL,date(2026,12,8),timeout_ms=600)
    adapter.wait_ready()
    assert 'SINGAPORE (GMT+08:00)' in page.locator('#weekly-calendar-region').inner_text()
    assert adapter.verify()==28


@pytest.mark.parametrize('label,valid',[
    ('Time Zone: Singapore\u00a0(GMT+08:00)',True),
    ('TIME ZONE:\nSINGAPORE (GMT+08:00)',True),
    ('Time Zone: Singapore (GMT+00:00)',False),
    ('Time Zone: Tokyo (GMT+08:00)',False),
    ('Time Zone: Singapore',False),
])
def test_timezone_identity_and_offset(fixture_page,label,valid):
    page=fixture_page({'ranges':ranges(date(2026,12,8))})
    adapter=AcuityCalendar(page,CALENDAR_URL,date(2026,12,8),timeout_ms=600)
    adapter.wait_ready()
    page.locator('#weekly-calendar-region > span').evaluate('(el, text) => el.textContent = text',label)
    if valid:
        assert adapter.verify()==28
    else:
        with pytest.raises(CheckError,match='timezone'):adapter.verify()

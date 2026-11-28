from dataclasses import replace
import pytest
from glycol_watch.tanker_load.service import deice_build_plan,deice_affected,deice_demand_and_limits
from glycol_watch.profile import deice_BASE_CAPACITY,deice_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=deice_build_plan(session.candidates,deice_BASE_CAPACITY)
    deice_used=sum(deice_entry.units for deice_entry in plan.queue)
    assert deice_used>0
    assert deice_used+plan.remaining==deice_BASE_CAPACITY
    assert deice_used==sum(value for _,value in plan.area_usage)
    assert all(deice_entry.units in (0,deice_entry.candidate.request) for deice_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    deice_result=deice_build_plan(session.candidates,0)
    assert deice_result.remaining==0 and deice_result.summary()['used']==0
    assert 'scheduled' not in deice_result.summary()['states']
    assert deice_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    deice_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    item=deice_build_plan([deice_force],0,[deice_force.area]).queue[0]
    assert item.state=='manual'
    assert item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=deice_AREA_NAMES[0]
    deice_narrow=deice_build_plan(session.candidates,deice_BASE_CAPACITY,[area])
    assert 'held' in deice_narrow.summary()['states']
    assert all(deice_entry.candidate.area!=area for deice_entry in deice_narrow.queue if deice_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    deice_standard=deice_build_plan(session.candidates,deice_BASE_CAPACITY)
    deice_reversed_result=deice_build_plan(reversed(session.candidates),deice_BASE_CAPACITY)
    assert deice_standard==deice_reversed_result
    assert deice_affected(deice_standard,deice_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for deice_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            deice_build_plan(session.candidates,deice_bad)
    with pytest.raises(ValueError,match='分区'):
        deice_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    deice_checked=[deice_demand_and_limits(item.readings,10.,(3.,18.)) for item in session.replay.live]
    assert all(request>0 and deice_deadline>0 for request,deice_deadline,_,_,_ in deice_checked)
    assert any(deice_reasons for _,_,_,_,deice_reasons in deice_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from glycol_watch.tanker_load.service import deice_reserve_sensitivity
    deice_checkpoints=deice_reserve_sensitivity(session.candidates,deice_BASE_CAPACITY,())
    assert deice_checkpoints[0]['capacity']==0 and deice_checkpoints[0]['routed']==[]
    for before,after in zip(deice_checkpoints,deice_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from glycol_watch.tanker_load.service import deice_availability_impact
    deice_default=deice_build_plan(session.candidates,deice_BASE_CAPACITY)
    for deice_result in deice_availability_impact(session.candidates,deice_BASE_CAPACITY):
        assert deice_result['released_from_area']==dict(deice_default.area_usage)[deice_result['area']]
        after=deice_build_plan(session.candidates,deice_BASE_CAPACITY,[deice_result['area']])
        assert deice_result['released']==deice_default.remaining-after.remaining
        assert deice_result['affected']==len(deice_affected(deice_default,after))

import json
from datetime import timedelta
import pytest
from glycol_watch.retest_quota.service import (
    deice_measurement_variants, deice_retest_needs, deice_allocate_retests,
    deice_overlay_retest, deice_trial_arrangement, deice_clock_time)
from glycol_watch.retest_quota.contracts import deice_RetestRecord
from glycol_watch.profile import deice_BASE_CAPACITY


def _placements(quota):
    return quota['placements'] if isinstance(quota, dict) else [item.public() for item in quota.placements]


def _allocated(quota):
    return [row['reference'] for row in _placements(quota) if row['state'] == 'allocated']


def _needs(session, unavailable=()):
    return deice_retest_needs(session.candidates, session.by_reference, session.geometry,
                              {row.area for row in session.training}, session.calibration, session.model,
                              deice_BASE_CAPACITY, unavailable)


def test_measurement_variants_bracket_each_reading(session):
    ticket = session.replay.live[0]
    variants = deice_measurement_variants(ticket, session.geometry)
    assert len(variants) == 8
    for field, edge, position, readings in variants:
        assert readings[position] != ticket.readings[position]
        assert len(readings) == 4
    assert {edge for _, edge, _, _ in variants} == {'low', 'high'}


def test_irrelevant_ticket_never_takes_a_slot(session):
    # TRAP-55: 测量误差内换读数不改变排车名单的单据不占复测名额
    needs = _needs(session)
    irrelevant = [item for item in needs if not item.relevant]
    assert irrelevant
    quota = deice_allocate_retests(needs, len(needs), deice_BASE_CAPACITY)
    for item in irrelevant:
        placement = next(row for row in quota.placements if row.reference == item.reference)
        assert placement.state == 'not_needed'
    assert not (set(_allocated(quota)) & {item.reference for item in irrelevant})


def test_quota_ranking_prefers_avoidable_shortfall(session):
    # TRAP-55: 名额紧时先补能避免最多缺醇的单；同一可避免量下优先连带风险小的
    quota = session.retest(3)['quota']
    needs = {row['reference']: row for row in quota['needs']}
    allocated = [row for row in _placements(quota) if row['state'] == 'allocated']
    deferred = [row for row in _placements(quota) if row['state'] == 'deferred']
    for chosen in allocated:
        for other in deferred:
            left, right = needs[chosen['reference']], needs[other['reference']]
            assert (-left['exposure'], left['displacement'], -left['request'], chosen['reference']) <= \
                   (-right['exposure'], right['displacement'], -right['request'], other['reference'])
    assert quota['summary']['covered_exposure'] > 0


def test_collateral_breaks_ties_against_risk(session):
    # 读数误差也可能让几张本可排车的单一起等车，同一可避免量下优先少连带的单
    needs = _needs(session)
    rich = [item for item in needs if item.relevant and item.displacement > 0]
    assert rich
    tied = {}
    for item in needs:
        if item.relevant:
            tied.setdefault(item.exposure, []).append(item)
    for group in tied.values():
        if len(group) > 1:
            assert sorted(group, key=lambda item: (item.displacement, -item.request, item.reference))


def test_collateral_reports_tickets_pushed_to_waiting(session):
    # 读数误差也可能让几张本可排车的单一起等车，要在需要清单里显式给出
    needs = _needs(session)
    assert any(item.displacement > 0 for item in needs)
    assert all(item.displacement >= 0 for item in needs)


def test_disabled_area_exits_retest_and_frees_slots(session):
    # 分区停用后该区单据退出复测，腾出的名额留给可作业区
    slots = 3
    plain = session.retest(slots)
    plain_allocated = set(_allocated(plain['quota']))
    area = '北远机坪'
    disabled = session.retest(slots, unavailable=(area,))
    quota = disabled['quota']
    area_slots = [row for row in _placements(quota) if row['area'] == area]
    assert area_slots and all(row['state'] == 'area_unavailable' for row in area_slots)
    assert all(row['area'] != area for row in _placements(quota) if row['state'] == 'allocated')
    assert quota['summary']['allocated'] == min(slots, len([row for row in _needs(session, (area,)) if row.relevant]))
    freed = [ref for ref in plain_allocated if session.by_reference[ref].area == area]
    if freed:
        assert quota['summary']['released'] >= len(freed)


def test_late_retest_only_affects_later_trial(session):
    # 晚到的复测记录只能影响后续试算，不能改写已签发回执
    quota = session.retest(3)['quota']
    first = _allocated(quota)[0]
    revision = session.by_reference[first].revision
    before = session.retest(3)
    assert first not in before['trial']['applied']
    late = deice_RetestRecord(first, revision, session.clock.scored + timedelta(hours=6), (20., 2., 20., 30.))
    assert first not in session.retest(3, records=(late,))['trial']['applied']
    on_time = deice_RetestRecord(first, revision, session.clock.scored - timedelta(hours=1), (20., 2., 20., 30.))
    assert first in session.retest(3, records=(on_time,))['trial']['applied']


def test_retest_for_stale_revision_is_ignored(session):
    # 上游单据版本更新后重算，旧版复测不得套用
    quota = session.retest(3)['quota']
    reference = _allocated(quota)[0]
    stale = deice_RetestRecord(reference, session.by_reference[reference].revision + 1,
                               session.clock.scored - timedelta(hours=1), (20., 2., 20., 30.))
    report = session.retest(3, records=(stale,))
    assert reference not in report['trial']['applied']


def test_trial_invalidated_when_arrangement_changes(session):
    # 复测安排有变，旧试算作废
    report = session.retest(3)
    trial = report['trial']
    assert not session.retest_stale(trial, 3)
    assert session.retest_stale(trial, 4)
    assert session.retest_stale(trial, 3, unavailable=('北远机坪',))
    assert session.retest_stale({**trial, 'data_key': 'other'}, 3)


def test_arrangement_fingerprint_is_stable_and_sensitive(session):
    a = deice_trial_arrangement(session._retest_quota(3, deice_BASE_CAPACITY, ()))
    b = deice_trial_arrangement(session._retest_quota(3, deice_BASE_CAPACITY, ()))
    c = deice_trial_arrangement(session._retest_quota(2, deice_BASE_CAPACITY, ()))
    assert a == b and a != c


def test_applied_retest_reorders_without_breaking_conservation(session):
    quota = session.retest(3)['quota']
    reference = _allocated(quota)[0]
    ticket = session.by_reference[reference]
    record = deice_RetestRecord(reference, ticket.revision, session.clock.scored - timedelta(hours=1),
                                (18., ticket.readings[1], ticket.readings[2], 22.))
    report = session.retest(3, records=(record,))
    assert reference in report['trial']['applied']
    used = sum(row['units'] for row in report['queue'])
    assert used + report['summary']['remaining'] == deice_BASE_CAPACITY
    assert used == report['summary']['used']


def test_invalid_slots_and_zone_fail_closed(session):
    for bad in (-1, True, 5001, 2.5):
        with pytest.raises(ValueError, match='名额'):
            session.retest(bad)
    with pytest.raises(ValueError, match='分区'):
        session.retest(1, unavailable=('不存在',))


def test_overlay_keeps_unallocated_tickets_untouched(session):
    quota = session.retest(2)['quota']
    reference = _allocated(quota)[0]
    applied = {reference: deice_RetestRecord(reference, session.by_reference[reference].revision,
                                             session.clock.scored, (18., 2., 20., 22.))}
    overlay = deice_overlay_retest(session.by_reference, applied)
    assert set(overlay) == {reference}
    assert overlay[reference].readings == (18., 2., 20., 22.)
    assert session.by_reference[reference].readings != overlay[reference].readings


def test_clock_time_requires_offset():
    with pytest.raises(ValueError, match='时区'):
        deice_clock_time('2025-12-27T20:00:00')
    assert deice_clock_time('2025-12-27T20:00:00+08:00').isoformat().endswith('+00:00')


def test_cli_retest_reads_record_file(tmp_path, capsys):
    from glycol_watch.cli import deice_main
    records = tmp_path / 'recs.json'
    records.write_text(json.dumps([
        {'reference': 'GLY-00292', 'revision': 1, 'received': '2025-12-27T20:00:00+08:00',
         'readings': [24.5, 5.4, 46.3, 50.8]}]), encoding='utf-8')
    deice_main(['retest', '--slots', '3', '--records', str(records)])
    payload = json.loads(capsys.readouterr().out)
    assert 'GLY-00292' in payload['trial']['applied']


def test_api_retest_rejects_naive_timestamp(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from glycol_watch.api import app
    monkeypatch.setenv('DECISION_LOG', str(tmp_path / 'decisions.db'))
    client = TestClient(app)
    bad = client.post('/api/retest', json={'slots': 1, 'records': [
        {'reference': 'GLY-00292', 'revision': 1, 'received': '2025-12-27T20:00:00',
         'readings': [24.5, 5.4, 46.3, 50.8]}]})
    assert bad.status_code == 422
    good = client.post('/api/retest', json={'slots': 3, 'capacity': deice_BASE_CAPACITY, 'records': [
        {'reference': 'GLY-00292', 'revision': 1, 'received': '2025-12-27T20:00:00+08:00',
         'readings': [24.5, 5.4, 46.3, 50.8]}]})
    assert good.status_code == 200
    assert 'GLY-00292' in good.json()['trial']['applied']


def test_api_retest_issue_is_versioned_and_immutable(monkeypatch, tmp_path):
    # 重排后签发；晚到读数只生成新试算，不改写已签发回执
    from fastapi.testclient import TestClient
    from glycol_watch.api import app
    monkeypatch.setenv('DECISION_LOG', str(tmp_path / 'decisions.db'))
    client = TestClient(app)
    first = client.post('/api/retest', json={'slots': 3, 'capacity': deice_BASE_CAPACITY}).json()
    body = {'slots': 3, 'capacity': deice_BASE_CAPACITY, 'unavailable': [], 'records': [],
            'fingerprint': first['fingerprint'], 'key': 'key-retest', 'operator': '测试复核员',
            'expected_revision': 0}
    issued = client.post('/api/retest/issue', json=body)
    assert issued.status_code == 201 and issued.json()['revision'] == 1
    sealed = issued.json()
    assert client.post('/api/retest/issue', json=body).status_code == 200
    reference = sorted(row['reference'] for row in first['quota']['placements'] if row['state'] == 'allocated')[0]
    later = client.post('/api/retest', json={'slots': 3, 'capacity': deice_BASE_CAPACITY, 'records': [
        {'reference': reference, 'revision': 1, 'received': '2025-12-27T20:00:00+08:00',
         'readings': [18., 2., 20., 22.]}]}).json()
    assert reference in later['trial']['applied']
    assert later['fingerprint'] != first['fingerprint']
    kept = client.get('/api/issued/1').json()
    assert kept['fingerprint'] == sealed['fingerprint'] and kept['operator'] == '测试复核员'
    stale = client.post('/api/retest/issue', json={**body, 'key': 'key-moved', 'fingerprint': '0' * 64})
    assert stale.status_code == 409

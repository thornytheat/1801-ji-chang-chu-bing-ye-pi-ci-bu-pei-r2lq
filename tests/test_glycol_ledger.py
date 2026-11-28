from dataclasses import replace
from datetime import timedelta
from glycol_watch.glycol_ledger.service import deice_for_decision, deice_revision_chain,deice_embargo_audit
from glycol_watch.glycol_ledger.timeline import deice_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    deice_original=session.replay.fit.booked[0]
    deice_future=replace(deice_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    deice_second=deice_for_decision(session.source.rows+(deice_future,),session.clock)
    assert deice_second.fit.booked==session.replay.fit.booked
    assert deice_second.calibration.booked==session.replay.calibration.booked
    assert deice_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    deice_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(deice_groups[i].isdisjoint(deice_groups[j]) for i in range(len(deice_groups)) for j in range(i+1,len(deice_groups)))
    assert sum(map(len,deice_groups))==deice_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    deice_delays=[deice_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,deice_reason in window.excluded]
    assert 'LATE_DELIVERY' in deice_delays
    assert 'EMBARGO' in deice_delays
    assert 'LABEL_NOT_MATURE' in deice_delays


def test_revision_chain_marks_future_unavailable(session):
    deice_original=next(row for row in session.replay.live if row.revision>1)
    deice_history=deice_revision_chain(session.source.rows,deice_original.reference,session.clock.scored)
    assert [row['state'] for row in deice_history]==['已替代','使用中','未到达']
    assert deice_history[1]['revision']==deice_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    deice_reversed_replay=deice_for_decision(reversed(session.source.rows),session.clock)
    assert deice_reversed_replay.fit.booked==session.replay.fit.booked
    assert deice_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    deice_record=session.replay.live[0]
    deice_later=replace(deice_record,received=session.clock.scored+timedelta(minutes=1))
    assert not deice_visible_versions([deice_later],session.clock.scored)
    assert deice_visible_versions([deice_record],session.clock.scored)==(deice_record,)


def test_clock_reconciles_every_stored_revision(session):
    from glycol_watch.glycol_ledger.service import deice_clock_diagnostics
    deice_total=deice_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert deice_total['total']==len(session.source.rows)
    assert deice_total['by_status']['FUTURE']>=1
    assert deice_total['by_status']['SUPERSEDED']>=1
    assert deice_total['queued']==len(session.replay.live)
    assert deice_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from glycol_watch.glycol_ledger.service import deice_cutoff_comparison
    ticket=next(item for item in session.replay.live if item.revision==2)
    deice_result=deice_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert deice_result['before'] is None
    assert deice_result['after']['revision']==2
    assert deice_result['changed']
    deice_same=deice_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert deice_same['before']==deice_same['after']
    assert not deice_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from glycol_watch.glycol_ledger.contracts import deice_Window
    from glycol_watch.glycol_ledger.timeline import deice_drop_overlaps
    deice_record=session.replay.calibration.booked[0]
    window=deice_Window('later',(session.clock.fit_end,session.clock.calibration_end),(deice_record,),())
    after=deice_drop_overlaps(window,{deice_record.reference})
    assert after.count()==0
    assert after.excluded==((deice_record.reference,'ALREADY_SEEN'),)

import math
from glycol_watch.tow_drift.service import deice_fit_breaks,deice_hist_counts,deice_psi,deice_watch,deice_largest_contributors
from glycol_watch.frost_curve.service import deice_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=deice_fit_breaks(reference)
    assert len(cuts)==2
    assert deice_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert deice_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert deice_psi([0,15,5],[0,0,0])==0
    assert deice_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(deice_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(deice_entry['current_buckets'])==report['live_count'] for deice_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[deice_signal_row(row) for row in session.replay.fit.booked]
    deice_empty=deice_watch(reference,(),session.geometry)
    assert deice_empty.level=='EMPTY' and deice_empty.reviewed==0
    assert all(value.divergence==0 for value in deice_empty.features)


def test_report_preserves_training_fences(session):
    reference=[deice_signal_row(row) for row in session.replay.fit.booked]
    deice_empty=deice_watch(reference,(),session.geometry)
    deice_full=deice_largest_contributors(session.shift,take=8)
    deice_limits={deice_entry.column:deice_entry.cuts for deice_entry in deice_empty.features}
    assert all(tuple(deice_entry['cuts'])==deice_limits[deice_entry['feature']] for deice_entry in deice_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from glycol_watch.tow_drift.service import deice_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=deice_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for deice_subset in report:
        assert len(deice_subset['variables'])==8
        for deice_variable in deice_subset['variables']:
            assert deice_variable['excess']==deice_variable['conditional_psi']-deice_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from glycol_watch.tow_drift.service import deice_isolate_mix
    deice_full=session.training
    deice_left=deice_full[0].area
    deice_first=[deice_part for deice_part in deice_full if deice_part.area==deice_left]
    deice_rest=[deice_part for deice_part in deice_full if deice_part.area!=deice_left]
    assert deice_isolate_mix(deice_first,deice_rest)['balance']>0.999
    assert deice_isolate_mix(deice_first,deice_first)['balance']==0.
    assert deice_isolate_mix(deice_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from glycol_watch.tow_drift.service import deice_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=deice_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected

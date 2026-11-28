from dataclasses import replace
import numpy as np
import pytest
from glycol_watch.frost_curve.service import deice_signal_row,deice_learn_geometry,deice_as_matrix,deice_support_check,deice_feature_facts,deice_FEATURE_NAMES,deice_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    deice_position=deice_signal_row(session.replay.fit.booked[0])
    deice_shape=deice_learn_geometry([deice_position]*15)
    assert tuple(deice_shape.scales)==(1.,)*8
    assert set(deice_shape.constant)==set(deice_FEATURE_NAMES)
    assert np.array_equal(deice_to_standard(deice_position.number,deice_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=deice_signal_row(ticket)
    deice_facts=deice_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(deice_facts)==4
    assert [deice_fact['raw'] for deice_fact in deice_facts]==list(ticket.readings)
    assert deice_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=deice_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=deice_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert deice_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    deice_fit=[deice_signal_row(row) for row in session.replay.fit.booked]
    assert deice_learn_geometry(deice_fit)==session.geometry
    deice_extended=deice_learn_geometry(deice_fit+[replace(deice_fit[0],number=(9000.,)*8)]*len(deice_fit))
    assert deice_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=deice_signal_row(session.replay.live[0])
    deice_result=deice_support_check(row,session.geometry,set())
    assert not deice_result.accepted and 'AREA_WITHOUT_HISTORY' in deice_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        deice_as_matrix([])
    row=deice_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        deice_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from glycol_watch.frost_curve.service import deice_perturbation_paths
    ticket=session.replay.live[0]
    deice_details=deice_perturbation_paths(ticket,session.geometry)
    assert len(deice_details)==4
    assert tuple(row['original'] for row in deice_details)==ticket.readings
    for deice_index,deice_check in enumerate(deice_details):
        assert deice_check['upper_input'][deice_index]>deice_check['lower_input'][deice_index]
        assert deice_check['field'] in deice_check['affected']
        assert deice_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in deice_details)


def test_perturbation_reads_physical_lower_bound(session):
    from glycol_watch.frost_curve.service import deice_perturbation_paths
    deice_original=session.replay.live[0]
    deice_at_zero=replace(deice_original,readings=(0.,*deice_original.readings[1:]))
    deice_first=deice_perturbation_paths(deice_at_zero,session.geometry)[0]
    assert deice_first['low']==0.
    assert deice_first['low']==deice_first['original']<deice_first['high']
    assert deice_first['lower_input']==deice_signal_row(deice_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from glycol_watch.frost_curve.service import deice_feature_quality
    deice_roster=list(session.training)
    deice_standard=deice_feature_quality(deice_roster,session.geometry)
    deice_addition=replace(deice_roster[0],number=(1000.,)*8)
    deice_modified=deice_feature_quality(deice_roster+[deice_addition],session.geometry)
    assert all(deice_new['max_robust_distance']>deice_prior['max_robust_distance'] for deice_new,deice_prior in zip(deice_modified,deice_standard,strict=True))
    assert [row['feature'] for row in deice_standard]==list(deice_FEATURE_NAMES)

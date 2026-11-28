from dataclasses import replace
import numpy as np
import pytest
from glycol_watch.mix_validation.service import deice_calibrate,deice_evaluate,deice_average_precision,deice_benchmark,deice_residual_radius
from glycol_watch.mix_validation.calibration import deice_stable_probability


def test_empty_calibration_signals_manual_review(session):
    deice_rule=deice_calibrate([],session.model.classification)
    assert deice_rule.status=='NO_LABELS' and deice_rule.count==0
    deice_result=deice_evaluate([],deice_rule,0.,session.model.classification)
    assert deice_result.model is None and deice_result.baseline is None and deice_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert deice_average_precision([(.9,0),(.2,0)]) is None
    assert deice_average_precision([(.9,1),(.2,0)])==1.
    assert deice_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=deice_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert deice_residual_radius([3,1,7,2,2])==7.
    assert deice_residual_radius([.5])==.5
    assert deice_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert deice_benchmark([1,1,100],False)==1
    assert deice_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        deice_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(deice_group['n'] for deice_group in row['strata'])==row['count']
    assert sum(deice_group['covered'] for deice_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    deice_anchor=next(iter(session.live_signals.values()))
    deice_pair=[(.9,replace(deice_anchor,target=1.,censored=True))]
    assert deice_evaluate(deice_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from glycol_watch.mix_validation.service import deice_audit_residuals
    deice_anchor=next(iter(session.live_signals.values()))
    deice_known=replace(deice_anchor,target=.8,censored=False)
    pairs=[(.5,deice_known),(.9,replace(deice_known,censored=True))]
    report=deice_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from glycol_watch.mix_validation.service import deice_reliability_points
    deice_anchor=next(iter(session.live_signals.values()))
    deice_given=[(p,replace(deice_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    deice_output=deice_reliability_points(deice_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in deice_output)==len(deice_given)
        assert deice_output[-1]['bounds']==[.8,1.]
        assert all(item['predicted'] is None for item in deice_output if item['n']==0)
    else:
        assert deice_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from glycol_watch.mix_validation.service import deice_choose_operating_threshold
    deice_anchor=next(iter(session.live_signals.values()))
    deice_measured=[(.1,replace(deice_anchor,target=0.)),(.7,replace(deice_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        deice_choose_operating_threshold(deice_measured,session.calibration,missed_cost=0)
    deice_result=deice_choose_operating_threshold(deice_measured,session.calibration)
    if session.model.classification:
        deice_best=deice_result['minimum']
        assert deice_best['dispatch_loss']==min(item['dispatch_loss'] for item in deice_result['grid'])
    else:
        assert deice_result is None

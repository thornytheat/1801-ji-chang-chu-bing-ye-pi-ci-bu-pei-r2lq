from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import deice_Fitted
from .estimator import train
from ..profile import deice_ALGORITHM,deice_CLASSIFICATION
from ..frost_curve.service import deice_as_matrix, deice_FEATURE_NAMES


def deice_fit(signals):
    deice_pool = tuple(signals)
    if len({row.reference for row in deice_pool})!=len(deice_pool):
        raise ValueError('训练存在重复单据')
    deice_matured = [r for r in deice_pool if r.target is not None and (deice_ALGORITHM=='survival' or not r.censored)]
    if len(deice_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = deice_as_matrix(deice_matured)
    y = np.asarray([row.target for row in deice_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if deice_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in deice_matured],dtype=bool)
    if deice_CLASSIFICATION and len(set(y))==1:
        deice_rate = float((y.sum()+1)/(len(y)+2))
        deice_callback = lambda matrix: np.full(len(matrix),deice_rate)
        deice_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':deice_rate}
    else:
        deice_callback,deice_parameters = train(x,y,censored)
    deice_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return deice_Fitted(deice_ALGORITHM,deice_callback,{**deice_parameters,'fit_sha256':deice_signature},len(deice_FEATURE_NAMES),deice_CLASSIFICATION,len(x))


def deice_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    deice_forecasts = model.batch(deice_as_matrix(rows))
    return tuple((float(deice_estimate),row) for deice_estimate,row in zip(deice_forecasts,rows,strict=True))


def deice_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    deice_origin = row.vector()
    deice_patterns = np.repeat(deice_origin[None,:],len(deice_origin),axis=0)
    deice_locations = np.arange(len(deice_origin))
    deice_patterns[deice_locations,deice_locations]+=delta
    prediction = model.predict(deice_origin)
    deice_change = model.batch(deice_patterns)-prediction
    return [{'feature':name,'difference':round(float(deice_effect),8),'change':delta}
            for name,deice_effect in zip(deice_FEATURE_NAMES,deice_change,strict=True)]


def deice_measurement_uncertainty(model, measurements):
    from .contracts import deice_Fitted
    deice_variants = tuple(measurements)
    if not deice_variants:
        return []
    deice_alternatives = []
    for deice_probe in deice_variants:
        deice_alternatives += [deice_probe['lower_input'],deice_probe['upper_input']]
    forecast = model.batch(deice_alternatives)
    deice_summary = []
    for deice_position,deice_probe in enumerate(deice_variants):
        low,high = forecast[2*deice_position:2*deice_position+2]
        deice_center = {key:deice_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        deice_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        deice_summary.append(deice_center)
    return deice_summary


def deice_grouped_fit_effects(model, samples):
    from collections import defaultdict
    deice_observations = deice_paired(model,[item for item in samples if not item.censored and item.target is not None])
    deice_lanes = defaultdict(list)
    for deice_projection,deice_point in deice_observations:
        deice_lanes[deice_point.area].append((deice_projection,deice_point.target))
    deice_evidence = []
    for deice_district,pairs in sorted(deice_lanes.items()):
        deice_predictions, deice_actual = np.asarray(pairs).T
        deice_evidence.append({'district':deice_district,'votes':len(pairs),'residual_mean':float(np.mean(deice_actual-deice_predictions)),
                         'prediction_min':float(deice_predictions.min()),'prediction_max':float(deice_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(deice_predictions>deice_actual)),
                         'underestimate_count':int(np.count_nonzero(deice_predictions<deice_actual))})
    return deice_evidence
def deice_attribution_breakdown(model,signal):
    deice_measures = sorted(deice_local_sensitivity(model,signal),key=lambda item:(-abs(item['difference']),item['feature']))
    deice_total = sum(abs(item['difference']) for item in deice_measures)
    return [{**deice_score,'share':abs(deice_score['difference'])/deice_total if deice_total else 0.} for deice_score in deice_measures]


def deice_scored_revisions(model,records):
    deice_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':deice_score,
             'mature':row.target is not None,'censored':row.censored} for deice_score,row in deice_paired(model,deice_features)]

def deice_low_high_accounts(model, data):
    deice_result = list(deice_paired(model,data))
    if not deice_result:
        return {'smallest':None,'largest':None,'n':0}
    deice_sorted_results = sorted(deice_result,key=lambda item:(item[0],item[1].reference))
    deice_edges = deice_sorted_results[0], deice_sorted_results[-1]
    return {'smallest':{'forecast':deice_edges[0][0],'ref':deice_edges[0][1].reference},
            'largest':{'forecast':deice_edges[1][0],'ref':deice_edges[1][1].reference},'n':len(deice_result)}

from math import ceil, isfinite
from .contracts import deice_Candidate
from ..frost_curve.service import deice_feature_facts, deice_scaled_inputs


def deice_demand_and_limits(readings, prediction, band):
    deice_glycol, deice_icing, deice_holdover, deice_volume = deice_scaled_inputs(readings)
    deice_expected_glycol_watch = prediction
    deice_requested_glycol_watch = 2+0.55*deice_expected_glycol_watch+5*deice_volume
    deice_deadline_glycol_watch = ceil(14+24*deice_icing+12*deice_volume)
    deice_cutoff_glycol_watch = 9.00 + .06 * deice_glycol
    deice_priority_glycol_watch = (band[1] + deice_expected_glycol_watch) * (1 + .15*deice_glycol)

    deice_reasons = []
    if deice_glycol>.72 and deice_icing>.67:
        deice_reasons.append('CONCENTRATION_CONFLICT')
    if deice_holdover<.18 and deice_icing>.58:
        deice_reasons.append('HOLDOVER_EXPIRED')
    if deice_volume>.86 and deice_glycol>.80:
        deice_reasons.append('TANK_HEADSPACE')

    return (deice_requested_glycol_watch, deice_deadline_glycol_watch, deice_cutoff_glycol_watch,
            deice_priority_glycol_watch, tuple(deice_reasons))


def deice_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, deice_deadline, threshold, deice_priority, deice_errors = deice_demand_and_limits(ticket.readings, prediction, band)
    deice_reasons = deice_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        deice_reasons += ('CALIBRATION_REVIEW',)
    return deice_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(deice_priority,8), deice_reasons, threshold,
                     tuple(deice_feature_facts(ticket.readings)), deice_deadline, ticket.revision)

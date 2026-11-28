import numpy as np
from .contracts import deice_Scaling, deice_Support
from .derivations import deice_FEATURE_NAMES, deice_feature_facts, deice_signal_row, deice_scaled_inputs
from ..profile import deice_AREA_NAMES


def deice_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(deice_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def deice_learn_geometry(rows):
    matrix = deice_as_matrix(rows)
    deice_center = np.median(matrix, axis=0)
    deice_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    deice_width = deice_quantiles[1] - deice_quantiles[0]
    deice_degenerate = deice_width <= 1e-9
    return deice_Scaling(tuple(deice_center), tuple(np.where(deice_degenerate, 1., deice_width)),
                   tuple(name for name, deice_closed in zip(deice_FEATURE_NAMES, deice_degenerate, strict=True) if deice_closed), len(matrix))


def deice_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def deice_support_check(row, geometry, seen_areas):
    deice_standard = deice_to_standard(row.number, geometry)
    deice_raw_positions = deice_scaled_inputs(row.source_values)
    deice_reasons = []
    deice_novel = [deice_FEATURE_NAMES[i] for i, deice_position in enumerate(deice_raw_positions) if not -.18 <= deice_position <= 1.18]
    if deice_novel:
        deice_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        deice_reasons.append('AREA_WITHOUT_HISTORY')
    deice_columns = tuple(deice_FEATURE_NAMES[i] for i in np.argsort(-np.abs(deice_standard), kind='stable')[:3])
    deice_distance = float(np.max(np.abs(deice_standard)))
    if deice_distance > 4.2:
        deice_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return deice_Support(deice_distance, tuple(deice_reasons), tuple(deice_novel) or deice_columns)


def deice_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in deice_AREA_NAMES}


def deice_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import deice_FIELDS
    deice_origin = deice_signal_row(ticket)
    raw = deice_origin.source_values
    deice_positive = []
    deice_negative = []
    for deice_position, (field,deice_label,deice_lower,deice_upper) in enumerate(deice_FIELDS):
        deice_span = float(deice_upper)-float(deice_lower)
        deice_step = max(.01, deice_span*.04)
        deice_measure = raw[deice_position]
        deice_upper_perturbation = list(raw)
        deice_lower_perturbation = list(raw)
        deice_upper_perturbation[deice_position] = deice_measure + deice_step
        deice_lower_perturbation[deice_position] = max(0.,deice_measure-deice_step)
        deice_up = deice_signal_row(replace(ticket,readings=tuple(deice_upper_perturbation)))
        deice_down = deice_signal_row(replace(ticket,readings=tuple(deice_lower_perturbation)))
        deice_positive.append((field,deice_label,deice_measure,deice_upper_perturbation[deice_position],deice_up))
        deice_negative.append((field,deice_label,deice_measure,deice_lower_perturbation[deice_position],deice_down))
    deice_findings = []
    baseline = deice_to_standard(deice_origin.number,geometry)
    for deice_up,deice_down in zip(deice_positive,deice_negative,strict=True):
        deice_high_delta = deice_to_standard(deice_up[-1].number,geometry)-baseline
        deice_low_delta = deice_to_standard(deice_down[-1].number,geometry)-baseline
        deice_fields = tuple(deice_FEATURE_NAMES[deice_slot] for deice_slot,value in enumerate(deice_high_delta) if abs(value)>1e-8)
        deice_findings.append({'field':deice_up[0],'label':deice_up[1],'original':deice_up[2],'low':deice_down[3],'high':deice_up[3],
                         'lower_input':deice_down[-1].number,'upper_input':deice_up[-1].number,'affected':deice_fields,
                         'span_movement':float(np.linalg.norm(deice_high_delta-deice_low_delta))})
    return deice_findings


def deice_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = deice_to_standard(deice_as_matrix(samples),geometry)
    deice_violations = []
    for deice_slot, name in enumerate(deice_FEATURE_NAMES):
        deice_column = matrix[:,deice_slot]
        deice_center = float(np.median(deice_column))
        deice_deviations = np.abs(deice_column-deice_center)
        deice_violations.append({'feature':name,'max_robust_distance':float(np.max(deice_deviations)),
                           'beyond_training_width':int(np.count_nonzero(deice_deviations>1.)),
                           'same_center':int(np.count_nonzero(deice_deviations<1e-6))})
    return deice_violations
def deice_summarize_feature_flags(rows, geometry, observed_areas):
    items = [deice_support_check(row,geometry,observed_areas) for row in rows]
    deice_counters = {}
    for item in items:
        for deice_column in item.contributing:
            if item.reasons:
                deice_counters[deice_column] = deice_counters.get(deice_column,0) + 1
    return {'review_columns':deice_counters,'observed':len(items),'accepted':sum(item.accepted for item in items),
            'out_of_support':sum(not item.accepted for item in items)}

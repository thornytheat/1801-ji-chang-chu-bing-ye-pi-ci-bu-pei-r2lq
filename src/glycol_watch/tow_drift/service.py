from collections import Counter
from .contracts import deice_ShiftReport
from .buckets import deice_column_shift, deice_fit_breaks, deice_hist_counts, deice_psi
from ..frost_curve.service import deice_FEATURE_NAMES, deice_support_check
from ..profile import deice_AREA_NAMES


def deice_watch(reference, present, geometry):
    deice_known = {row.area for row in reference}
    deice_outside = Counter(row.area for row in present if not deice_support_check(row, geometry, deice_known).accepted)
    deice_old_areas = Counter(row.area for row in reference)
    deice_new_areas = Counter(row.area for row in present)
    deice_buckets = [deice_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(deice_FEATURE_NAMES)]
    deice_risk = sum(deice_outside.values())
    deice_areas = tuple({'area': name, 'training': deice_old_areas[name], 'current': deice_new_areas[name], 'outside': deice_outside[name],
                   'share_delta': round(deice_new_areas[name]/max(1,len(present))-deice_old_areas[name]/max(1,len(reference)), 5)}
                  for name in deice_AREA_NAMES)
    deice_maximum = max(deice_entry.divergence for deice_entry in deice_buckets)
    if not present:
        deice_level = 'EMPTY'
    elif deice_risk/len(present) > .25:
        deice_level = 'HIGH_OOD'
    elif deice_maximum >= .25:
        deice_level = 'WATCH_SHIFT'
    else:
        deice_level = 'STABLE'
    return deice_ShiftReport(tuple(sorted(deice_buckets,key=lambda row: (-row.divergence, row.column))), deice_areas, deice_level, len(present), deice_risk)


def deice_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(deice_feature.public() for deice_feature in report.features[:take])


def deice_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    deice_evidence = []
    for area in deice_AREA_NAMES:
        deice_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not deice_previous or not current:
            deice_evidence.append({'area':area,'state':'NO_PAIR','source':len(deice_previous),'present':len(current),'variables':[]})
            continue
        deice_components = []
        for deice_column, name in enumerate(deice_FEATURE_NAMES):
            source = [row.number[deice_column] for row in deice_previous]
            deice_delivered = [row.number[deice_column] for row in current]
            deice_candidate = deice_column_shift(name,source,deice_delivered)
            deice_overall = next(item for item in report.features if item.column==deice_candidate.column)
            deice_components.append({'feature':name,'conditional_psi':deice_candidate.divergence,
                               'global_psi':deice_overall.divergence,'excess':deice_candidate.divergence-deice_overall.divergence})
        deice_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(deice_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(deice_previous),'present':len(current),
                         'variables':sorted(deice_components,key=lambda item:(-item['conditional_psi'],item['feature']))})
    return deice_evidence


def deice_isolate_mix(reference,present):
    deice_source_areas = Counter(item.area for item in reference)
    deice_current_areas = Counter(item.area for item in present)
    if not deice_source_areas or not deice_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    deice_n_old,deice_n_new = sum(deice_source_areas.values()),sum(deice_current_areas.values())
    deice_entries = []
    for area in deice_AREA_NAMES:
        deice_previous = deice_source_areas[area]/deice_n_old
        current = deice_current_areas[area]/deice_n_new
        deice_entries.append({'area':area,'before':deice_previous,'now':current,'distance':abs(current-deice_previous)})
    deice_dominant = max(deice_entries,key=lambda item:(item['distance'],item['area']))
    return {'balance':sum(item['distance'] for item in deice_entries)/2,'focus':deice_dominant['area'],'rows':deice_entries}


def deice_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    deice_identified = []
    for deice_column, name in enumerate(deice_FEATURE_NAMES):
        deice_score = deice_column_shift(name,[row.number[deice_column] for row in baseline],[row.number[deice_column] for row in current])
        if deice_score.divergence>=threshold:
            deice_identified.append(deice_score.public())
    return sorted(deice_identified,key=lambda item:(-item['psi'],item['feature']))
def deice_paired_historical_reasons(present,geometry,reference):
    deice_known = {deice_record.area for deice_record in reference}
    deice_suspect = [deice_support_check(deice_record,geometry,deice_known) for deice_record in present]
    counts = Counter(code for deice_finding in deice_suspect for code in deice_finding.reasons)
    return {'items':len(deice_suspect),'review':sum(not deice_finding.accepted for deice_finding in deice_suspect),
            'reasons':dict(counts),'furthest':max((item.novelty for item in deice_suspect),default=0.)}

def deice_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    deice_training = tuple(reference)
    deice_changes = deice_watch(deice_training,current,geometry)
    return [{'area':area,'alerts':deice_window_feedback(area,deice_training,current)} for area in deice_AREA_NAMES
            if any(deice_part['area']==area and deice_part['current']>=3 for deice_part in deice_changes.areas)]

from collections import Counter
from .contracts import deice_Placement
from .rules import deice_judge, deice_demand_and_limits
from .solver import deice_ranking, deice_reconcile
from ..profile import deice_AREA_NAMES


def deice_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(deice_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    deice_remaining = budget
    quantities = Counter()
    placements = []
    deice_sequence = 0
    for item in deice_ranking(candidates):
        if item.reasons:
            deice_placement = deice_Placement(item,'manual',0,None,item.reasons)
        elif item.area in scope:
            deice_placement = deice_Placement(item,'held',0,None,('AREA_UNAVAILABLE',))
        elif item.prediction < item.cutoff:
            deice_placement = deice_Placement(item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif item.request > deice_remaining:
            deice_placement = deice_Placement(item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            deice_sequence += 1
            deice_remaining -= item.request
            quantities[item.area] += item.request
            deice_placement = deice_Placement(item,'scheduled',item.request,deice_sequence,('CAPACITY_RESERVED',))
        placements.append(deice_placement)
    return deice_reconcile(placements,budget,quantities)


def deice_affected(before, after):
    deice_previous = {item.candidate.reference: item for item in before.queue}
    if set(deice_previous) != {item.candidate.reference for item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': item.candidate.reference,'from': deice_previous[item.candidate.reference].state,
             'to': item.state, 'units_delta': item.units-deice_previous[item.candidate.reference].units}
            for item in after.queue if item.state != deice_previous[item.candidate.reference].state or item.units != deice_previous[item.candidate.reference].units]


def deice_reserve_sensitivity(candidates, budget, scope):
    deice_pool = tuple(candidates)
    deice_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    deice_previous = None
    deice_output = []
    for deice_tests in deice_scenarios:
        deice_projected = deice_build_plan(deice_pool,deice_tests,scope)
        deice_totals = deice_projected.summary()
        deice_winner = {deice_job.candidate.reference for deice_job in deice_projected.queue if deice_job.state=='scheduled'}
        deice_output.append({'capacity':deice_tests,'used':deice_totals['used'],'remaining':deice_totals['remaining'],
                       'routed':sorted(deice_winner),'gained':sorted(deice_winner-deice_previous) if deice_previous is not None else [],
                       'lost':sorted(deice_previous-deice_winner) if deice_previous is not None else []})
        deice_previous = deice_winner
    return deice_output


def deice_availability_impact(candidates, budget):
    deice_frozen = tuple(candidates)
    deice_actual = deice_build_plan(deice_frozen,budget)
    deice_studies = []
    for area in deice_AREA_NAMES:
        deice_withheld = deice_build_plan(deice_frozen,budget,[area])
        deice_changes = deice_affected(deice_actual,deice_withheld)
        deice_studies.append({'area':area,'released':deice_actual.remaining-deice_withheld.remaining,
                        'affected':len(deice_changes),'released_from_area':dict(deice_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in deice_changes)})
    return deice_studies

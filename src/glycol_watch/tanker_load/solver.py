from collections import Counter, defaultdict, deque
from .contracts import deice_Placement, deice_Plan
from ..profile import deice_AREA_NAMES

def deice_ranking(items):
    """Reserve scarce equipment by expected benefit per unit, then earliest deadline."""
    def sort_key(item):
        return bool(item.reasons), -item.priority / item.request, item.deadline, item.reference
    return sorted(items, key=sort_key)


def deice_reconcile(placements, budget, quantities):
    deice_booked = sum(item.units for item in placements)
    deice_identifiers = {item.candidate.reference for item in placements}
    if len(deice_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if deice_booked != sum(quantities.values()) or not 0 <= deice_booked <= budget:
        raise ValueError('方案容量不守恒')
    for item in placements:
        if (item.state == 'scheduled') != (item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if item.units and item.units != item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return deice_Plan(budget, budget-deice_booked, tuple(placements), tuple((area, quantities[area]) for area in deice_AREA_NAMES))

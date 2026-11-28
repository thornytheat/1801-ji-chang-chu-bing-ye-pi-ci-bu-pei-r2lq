from dataclasses import replace
from datetime import datetime, timezone
from .contracts import deice_RetestNeed, deice_RetestQuota, deice_RetestSlot, deice_RetestTrial
from ..frost_curve.service import deice_perturbation_paths, deice_signal_row, deice_support_check
from ..tanker_load.rules import deice_judge
from ..tanker_load.service import deice_build_plan
from ..dispatch_receipt.wire import deice_fingerprint
from ..profile import deice_AREA_NAMES


def deice_clock_time(value):
    """复测收件时点须带时区，统一换算到 UTC。"""
    if not isinstance(value, str):
        raise ValueError('复测收件时点格式错误')
    deice_parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    if deice_parsed.utcoffset() is None:
        raise ValueError('复测收件时点须带时区')
    return deice_parsed.astimezone(timezone.utc)


def deice_measurement_variants(ticket, geometry):
    """在实测误差内给出上下两端的读数组合，供判断排车名单是否稳定。"""
    deice_paths = deice_perturbation_paths(ticket, geometry)
    deice_variants = []
    for deice_position, deice_path in enumerate(deice_paths):
        for deice_edge in ('low', 'high'):
            deice_readings = list(ticket.readings)
            deice_readings[deice_position] = deice_path[deice_edge]
            deice_variants.append((deice_path['field'], deice_edge, deice_position, tuple(deice_readings)))
    return tuple(deice_variants)


def deice_rejudge(ticket, geometry, known_areas, mapping, model):
    deice_signal = deice_signal_row(ticket)
    deice_support = deice_support_check(deice_signal, geometry, known_areas)
    return deice_judge(ticket, deice_signal, mapping, deice_support, model)


def _roster(plan):
    return frozenset(item.candidate.reference for item in plan.queue if item.state == 'scheduled')


def _replace(candidates, replacement):
    return tuple(replacement if item.reference == replacement.reference else item for item in candidates)


def deice_retest_needs(candidates, tickets, geometry, known_areas, mapping, model, capacity, unavailable=()):
    """逐单评估：误差内换读数是否改变排车名单，以及最多能避免多少升短补。"""
    deice_pool = tuple(candidates)
    scope = set(unavailable)
    base = deice_build_plan(deice_pool, capacity, scope)
    deice_base_state = {item.candidate.reference: item for item in base.queue}
    deice_roster = _roster(base)
    deice_requests = {item.reference: item.request for item in deice_pool}
    deice_needs = []
    for deice_candidate in deice_pool:
        deice_reference = deice_candidate.reference
        deice_state = deice_base_state[deice_reference].state
        if deice_candidate.area in scope:
            deice_needs.append(deice_RetestNeed(deice_reference, deice_candidate.area, deice_state,
                                               deice_candidate.request, 0, 0, False, 0., 0))
            continue
        deice_ticket = tickets[deice_reference]
        deice_exposure = deice_candidate.request if deice_state == 'waiting' else 0
        deice_displacement = 0
        deice_relevant = False
        variants = deice_measurement_variants(deice_ticket, geometry)
        for _, _, _, deice_readings in variants:
            deice_variant = deice_rejudge(replace(deice_ticket, readings=deice_readings),
                                          geometry, known_areas, mapping, model)
            deice_projected = deice_build_plan(_replace(deice_pool, deice_variant), capacity, scope)
            deice_variant_roster = _roster(deice_projected)
            if deice_variant_roster != deice_roster:
                deice_relevant = True
            deice_variant_state = next(item.state for item in deice_projected.queue
                                       if item.candidate.reference == deice_reference)
            if deice_variant_state == 'waiting':
                deice_exposure = max(deice_exposure, deice_variant.request)
            deice_lost = (deice_roster - deice_variant_roster) - {deice_reference}
            deice_displacement = max(deice_displacement, sum(deice_requests[name] for name in deice_lost))
        deice_needs.append(deice_RetestNeed(deice_reference, deice_candidate.area, deice_state,
                                           deice_candidate.request, deice_exposure, deice_displacement,
                                           deice_relevant, float(deice_exposure), len(variants)))
    return tuple(deice_needs)


def deice_allocate_retests(needs, slots, capacity, unavailable=(), shadow=None):
    """按可避免短补升数排名分配名额。

    名单不变的单不占名额；停用区单据退出复测，腾出的名额顺位补给可作业区。
    shadow 是未停用任何分区时的需要清单，用来统计停用后释放了几个名额。
    """
    if not isinstance(slots, int) or isinstance(slots, bool) or not 0 <= slots <= 5000:
        raise ValueError('复测名额须为 0 至 5000 的整数')
    deice_needs = tuple(needs)
    scope = set(unavailable)
    if scope.difference(deice_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    deice_eligible = sorted((item for item in deice_needs if item.relevant and item.area not in scope),
                            key=lambda item: (-item.priority, item.displacement, -item.request, item.reference))
    deice_selected = {item.reference for item in deice_eligible[:slots]}
    deice_placements = []
    for item in deice_needs:
        if item.area in scope:
            deice_state = 'area_unavailable'
        elif not item.relevant:
            deice_state = 'not_needed'
        elif item.reference in deice_selected:
            deice_state = 'allocated'
        else:
            deice_state = 'deferred'
        deice_placements.append(deice_RetestSlot(item.reference, item.area, item.exposure,
                                                 item.displacement, item.priority, item.relevant, deice_state))
    deice_placements.sort(key=lambda item: item.reference)
    deice_released = 0
    if scope and shadow is not None:
        deice_before = sorted((row for row in shadow if row.relevant),
                              key=lambda row: (-row.priority, row.displacement, -row.request, row.reference))[:slots]
        deice_released = sum(1 for row in deice_before if row.area in scope)
    return deice_RetestQuota(slots, capacity, tuple(sorted(scope)),
                             tuple(sorted(deice_needs, key=lambda item: item.reference)),
                             tuple(deice_placements), deice_released)


def deice_retest_quota(candidates, tickets, geometry, known_areas, mapping, model, slots,
                       capacity, unavailable=()):
    deice_needs = deice_retest_needs(candidates, tickets, geometry, known_areas, mapping, model,
                                     capacity, unavailable)
    deice_shadow = deice_needs
    if unavailable:
        deice_shadow = deice_retest_needs(candidates, tickets, geometry, known_areas, mapping, model,
                                          capacity, ())
    return deice_allocate_retests(deice_needs, slots, capacity, unavailable, deice_shadow)


def deice_apply_retest(tickets, records, quota, as_of):
    """取复测期内已收件、占到名额且与当前单据同版的最新一条读数。

    未到件的记录不得进入本次试算；上游单据版本更新后，旧版复测随之失效。
    """
    deice_allocated = {item.reference for item in quota.placements if item.state == 'allocated'}
    deice_latest = {}
    for deice_record in records:
        if deice_record.reference not in deice_allocated or not deice_record.visible(as_of):
            continue
        deice_ticket = tickets.get(deice_record.reference)
        if deice_ticket is None or deice_record.revision != deice_ticket.revision:
            continue
        deice_current = deice_latest.get(deice_record.reference)
        if deice_current is None or (deice_record.revision, deice_record.received) > (
                deice_current.revision, deice_current.received):
            deice_latest[deice_record.reference] = deice_record
    return deice_latest


def deice_overlay_retest(tickets, applied):
    """把已收件的复测读数套回单据读数，其余保持原样。"""
    return {deice_reference: replace(deice_ticket, readings=applied[deice_reference].readings)
            for deice_reference, deice_ticket in tickets.items() if deice_reference in applied}


def deice_trial_arrangement(quota):
    return deice_fingerprint({'slots': quota.slots, 'capacity': quota.capacity,
                              'unavailable': list(quota.unavailable),
                              'placements': [[item.reference, item.state] for item in quota.placements]})


def deice_build_trial(tickets, as_of, data_key, quota, records):
    deice_applied = deice_apply_retest(tickets, records, quota, as_of)
    deice_arrangement = deice_trial_arrangement(quota)
    deice_applied_references = tuple(sorted(deice_applied))
    deice_bound = [[reference, list(deice_applied[reference].readings)] for reference in deice_applied_references]
    deice_fingerprint_value = deice_fingerprint({'as_of': as_of.isoformat(), 'data_key': data_key,
                                                 'arrangement': deice_arrangement,
                                                 'applied': deice_bound})
    return deice_RetestTrial(as_of, data_key, deice_arrangement, deice_applied_references,
                             deice_fingerprint_value), deice_overlay_retest(tickets, deice_applied)


def deice_trial_stale(trial, data_key, quota):
    """上游数据或复测安排任一变化，旧试算即作废。trial 可为契约对象或 public 字典。"""
    deice_view = trial.public() if isinstance(trial, deice_RetestTrial) else trial
    return deice_view['data_key'] != data_key or deice_view['arrangement'] != deice_trial_arrangement(quota)

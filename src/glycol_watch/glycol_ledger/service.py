from datetime import timedelta
from .contracts import deice_Replay
from .timeline import deice_make_window, deice_drop_overlaps, deice_outstanding, deice_visible_versions


def deice_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    deice_fit = deice_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if deice_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    deice_cal = deice_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    deice_cal = deice_drop_overlaps(deice_cal, deice_fit.row_keys())
    deice_audit = deice_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    deice_observed = deice_fit.row_keys() | deice_cal.row_keys()
    deice_audit = deice_drop_overlaps(deice_audit, deice_observed)
    live, deice_carried = deice_outstanding(records, clock.scored, deice_observed | deice_audit.row_keys())
    return deice_Replay(deice_fit, deice_cal, deice_audit, live, deice_carried)


def deice_revision_chain(records, reference, at):
    deice_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    deice_visible = deice_visible_versions(deice_relevant, at)
    deice_winner = deice_visible[0].revision if deice_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == deice_winner else '已替代'}
                 for row in deice_relevant)


def deice_embargo_audit(replay):
    deice_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(deice_group.count() for deice_group in deice_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(deice_reason == 'LABEL_NOT_MATURE' for deice_group in deice_groups for _, deice_reason in deice_group.excluded)}


def deice_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import deice_visible_versions
    deice_active = deice_visible_versions(records, clock.scored)
    deice_by_key = {ticket.reference: ticket for ticket in deice_active}
    deice_transitions = Counter()
    deice_changes = []
    for deice_record in sorted(records, key=lambda item:(item.reference,item.revision)):
        if deice_record.received > clock.scored or deice_record.happened > clock.scored:
            deice_transitions['FUTURE'] += 1
            deice_visible = deice_by_key.get(deice_record.reference)
            if deice_visible:
                deice_changes.append({'reference':deice_visible.reference,'active_version':deice_visible.revision,
                                'excluded_revision':deice_record.revision,'received':deice_record.received.isoformat()})
        elif deice_by_key[deice_record.reference].revision != deice_record.revision:
            deice_transitions['SUPERSEDED'] += 1
        elif deice_record.resolved and deice_record.resolved <= clock.scored:
            deice_transitions['CLOSED'] += 1
        else:
            deice_transitions['OPEN'] += 1
    return {'by_status':dict(deice_transitions),'changes':deice_changes,'total':sum(deice_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def deice_cutoff_comparison(records,reference,at,other):
    deice_earlier = deice_revision_chain(records,reference,min(at,other))
    deice_later = deice_revision_chain(records,reference,max(at,other))
    deice_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':deice_selected(deice_earlier),'after':deice_selected(deice_later),'changed':deice_selected(deice_earlier)!=deice_selected(deice_later)}

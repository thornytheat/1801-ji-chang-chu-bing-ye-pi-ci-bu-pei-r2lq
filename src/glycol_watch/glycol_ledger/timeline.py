from collections import defaultdict
from datetime import timedelta
from .contracts import deice_Window


def deice_visible_versions(records, at):
    deice_active = {}
    for deice_record in records:
        if deice_record.happened > at or deice_record.received > at:
            continue
        current = deice_active.get(deice_record.reference)
        if current is None or (deice_record.revision, deice_record.received) > (current.revision, current.received):
            deice_active[deice_record.reference] = deice_record
    return tuple(sorted(deice_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def deice_classify_interval(records, low, high, gap):
    deice_visible = deice_visible_versions(records, high)
    candidates = [deice_record for deice_record in deice_visible if low <= deice_record.happened < high]
    deice_exclusions = []
    deice_available = []
    for item in candidates:
        deice_resolved = item.resolved
        if item.happened >= high - gap:
            deice_exclusions.append((item.reference, 'EMBARGO'))
        elif deice_resolved is None or deice_resolved >= high:
            deice_exclusions.append((item.reference, 'LABEL_NOT_MATURE'))
        else:
            deice_available.append(item)
    deice_seen = {item.reference for item in candidates}
    deice_delayed = defaultdict(list)
    for deice_record in records:
        if deice_record.reference not in deice_seen and low <= deice_record.happened < high and deice_record.received > high:
            deice_delayed[deice_record.reference].append(deice_record)
    deice_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(deice_delayed))
    return tuple(deice_available), tuple(deice_exclusions)


def deice_make_window(records, name, low, high, gap):
    deice_staged, deice_exclusions = deice_classify_interval(records, low, high, gap)
    return deice_Window(name, (low, high), deice_staged, deice_exclusions)


def deice_drop_overlaps(window, keys):
    deice_flagged = tuple((deice_record.reference, 'ALREADY_SEEN') for deice_record in window.booked if deice_record.reference in keys)
    deice_remaining = tuple(deice_record for deice_record in window.booked if deice_record.reference not in keys)
    return deice_Window(window.position, window.dates, deice_remaining, window.excluded + deice_flagged)


def deice_outstanding(records, at, trained):
    keys = {deice_record.reference for deice_record in records if deice_record.happened <= at}
    deice_visible = deice_visible_versions(records, at)
    live = tuple(ticket for ticket in deice_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    deice_carried = tuple(sorted(keys.difference(ticket.reference for ticket in deice_visible)))
    return live, deice_carried

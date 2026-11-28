from collections import defaultdict
from hashlib import sha256
from .contracts import deice_ImportBatch, deice_Rejection
from .parser import deice_InvalidRow, deice_parse_rows, deice_parse_ticket


def deice_reconcile_delivery(payload):
    deice_indexed = defaultdict(list)
    deice_quarantine = []
    deice_delivery_count = 0
    for row, header, values in deice_parse_rows(payload):
        deice_delivery_count += 1
        if tuple(values) == header:
            deice_quarantine.append(deice_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        deice_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            deice_record = deice_parse_ticket(row, header, values)
        except deice_InvalidRow as deice_error:
            deice_quarantine.append(deice_Rejection(row, deice_candidate[:48], deice_error.code, str(deice_error)))
        else:
            deice_indexed[deice_record.identity()].append(deice_record)
    deice_accepted = []
    for key, deice_versions in sorted(deice_indexed.items()):
        deice_branches = {item.payload() for item in deice_versions}
        if len(deice_branches) == 1:
            deice_accepted.append(deice_versions[0])
            deice_rejected = deice_versions[1:]
            code = 'REDELIVERY'
        else:
            deice_rejected = deice_versions
            code = 'REVISION_CONFLICT'
        for deice_record in deice_rejected:
            deice_quarantine.append(deice_Rejection(deice_record.row, key[0], code, f'修订 {key[1]}'))
    deice_result = deice_ImportBatch(tuple(deice_accepted), tuple(sorted(deice_quarantine, key=lambda item: item.row)),
                         deice_delivery_count, sha256(payload).hexdigest())
    if not deice_result.reconciles:
        raise ValueError('导入笔数未对平')
    return deice_result

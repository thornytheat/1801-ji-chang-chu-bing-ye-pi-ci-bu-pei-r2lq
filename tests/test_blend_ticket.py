from io import StringIO
import csv
import pytest
from glycol_watch.workflow import deice_DEFAULT_INPUT
from glycol_watch.blend_ticket.service import deice_reconcile_delivery
from glycol_watch.blend_ticket.parser import number,deice_timestamp,deice_InvalidRow


def test_delivery_conservation():
    deice_result = deice_reconcile_delivery(deice_DEFAULT_INPUT.read_bytes())
    assert deice_result.reconciles
    assert deice_result.delivery_count > 220
    assert len(deice_result.digest) == 64
    assert len({deice_entry.identity() for deice_entry in deice_result.rows}) == len(deice_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    deice_batch = deice_reconcile_delivery(deice_DEFAULT_INPUT.read_bytes())
    deice_conflicts = [row for row in deice_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(deice_conflicts)==2
    assert deice_conflicts[0].reference==deice_conflicts[1].reference
    assert all(deice_entry.reference!=deice_conflicts[0].reference for deice_entry in deice_batch.rows)


def test_duplicate_is_not_a_conflict():
    deice_batch = deice_reconcile_delivery(deice_DEFAULT_INPUT.read_bytes())
    deice_duplicate = next(row for row in deice_batch.rejected if row.reason=='REDELIVERY')
    deice_winning = [row for row in deice_batch.rows if row.reference==deice_duplicate.reference]
    assert len(deice_winning)==1 and deice_winning[0].row<deice_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(deice_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(deice_InvalidRow) as deice_error:
        number('NaN','outcome')
    assert deice_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert deice_timestamp('2025-04-08T08:00+08:00','received')==deice_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(deice_InvalidRow) as deice_error:
        deice_timestamp('2025-04-08T08:00','received')
    assert deice_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        deice_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(deice_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    deice_stream=StringIO(newline='')
    csv.writer(deice_stream).writerows([deice_entry[::-1] for deice_entry in source])
    deice_reversed_batch=deice_reconcile_delivery(deice_stream.getvalue().encode())
    deice_compare=StringIO(newline='')
    csv.writer(deice_compare).writerows(source)
    deice_original=deice_reconcile_delivery(deice_compare.getvalue().encode())
    assert [deice_entry.payload() for deice_entry in deice_reversed_batch.rows]==[deice_entry.payload() for deice_entry in deice_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    deice_delivery = deice_reconcile_delivery(deice_DEFAULT_INPUT.read_bytes())
    deice_repeated = [deice_entry for deice_entry in deice_delivery.rejected if deice_entry.reason=='REPEATED_HEADER']
    assert len(deice_repeated)==1
    assert deice_repeated[0].row==deice_delivery.delivery_count+1
    assert deice_repeated[0].reference==''


def test_legacy_export_is_readable():
    deice_original = deice_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = deice_reconcile_delivery(deice_original.encode('utf-8'))
    deice_legacy = deice_reconcile_delivery(deice_original.encode('gb18030'))
    assert deice_legacy.rows==expected.rows
    assert deice_legacy.rejected==expected.rejected
    assert deice_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with deice_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        deice_cols,deice_entry = [next(deice_feed) for deice_feed in [csv.reader(source),csv.reader(source)]]
    deice_entry[3]='2020-04-08T00:00Z'
    deice_output=StringIO(newline='')
    csv.writer(deice_output).writerows([deice_cols,deice_entry])
    deice_result=deice_reconcile_delivery(deice_output.getvalue().encode())
    assert deice_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert deice_result.reconciles and not deice_result.rows

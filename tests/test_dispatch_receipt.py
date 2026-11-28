from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from glycol_watch.dispatch_receipt.service import deice_ReceiptStore,deice_export_plan,deice_fingerprint
from glycol_watch.dispatch_receipt.contracts import deice_StalePlan,deice_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    deice_result=deice_export_plan(plan,key)
    rows=list(DictReader(StringIO(deice_result.contents.decode('utf-8-sig'))))
    assert len(rows)==deice_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(deice_result.contents).hexdigest()==deice_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=deice_ReceiptStore(tmp_path/'book.db')
    deice_first,deice_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    deice_again,deice_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert deice_first==deice_again and deice_fresh and not deice_replayed
    deice_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert deice_next_row.revision==2 and deice_next_row.supersedes==deice_first.fingerprint
    assert store.revision(1)==deice_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    deice_different,_,_=session.preview(0)
    assert before!=deice_different
    assert before==session.preview()[0]
    assert deice_fingerprint({'b':2,'a':1})==deice_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=deice_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(deice_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=deice_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except deice_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as deice_workers:
        deice_results=list(deice_workers.map(perform,range(3)))
    assert deice_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=deice_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    deice_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert deice_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from glycol_watch.dispatch_receipt.service import deice_verify_receipt_chain
    store=deice_ReceiptStore(tmp_path/'book.db')
    deice_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert deice_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as deice_conn:
        deice_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',deice_original.revision))
    deice_audit=deice_verify_receipt_chain(store)
    assert not deice_audit['healthy']
    assert deice_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from glycol_watch.dispatch_receipt.service import deice_signed_batch_totals,deice_signed_review_queue
    store=deice_ReceiptStore(tmp_path/'book.db')
    deice_signed=session.document()
    deice_entry,_=store.publish('docket-check','测试复核员',0,deice_signed)
    report=deice_signed_batch_totals(store,deice_entry.revision)
    assert report['cleared'] and report['total']==deice_signed['summary']['total']
    assert sum(report['by_area'].values())==deice_signed['summary']['used']
    deice_jobs=deice_signed_review_queue(store,deice_entry.revision)
    assert all(row['state']=='manual' for row in deice_jobs)
    assert len(deice_jobs)==deice_signed['summary']['states']['manual']
    assert deice_signed_batch_totals(store,77) is None
    assert deice_signed_review_queue(store,77) is None

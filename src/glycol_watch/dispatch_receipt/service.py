from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import deice_Receipt, deice_ReplayConflict, deice_StalePlan
from .wire import deice_canonical_json, deice_fingerprint, deice_export_plan


class deice_ReceiptStore:
    def __init__(self,path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS runbook(
                revision INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                operator TEXT NOT NULL, issued_at TEXT NOT NULL, document TEXT NOT NULL, supersedes TEXT)''')

    def connect(self):
        connection = sqlite3.connect(self.path,timeout=12,isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def hydrate(row):
        if row is None:
            return None
        return deice_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
                       json.loads(row['document']),row['supersedes'])

    def latest(self):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())

    def revision(self, number):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook WHERE revision=?',(number,)).fetchone())

    def timeline(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(
                'SELECT revision, fingerprint,operator,issued_at,supersedes FROM runbook ORDER BY revision DESC')]

    def publish(self,key,operator,expected,content):
        operator = operator.strip()
        if not 4 <= len(key) <= 96 or not 1 <= len(operator) <= 64:
            raise ValueError('签发人或重放标识格式错误')
        identity = deice_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise deice_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise deice_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = deice_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,deice_canonical_json(content),supersedes))
            return receipt, True


def deice_verify_receipt_chain(store):
    deice_index = list(reversed(store.timeline()))
    deice_previous = None
    deice_issues = []
    for deice_counter, deice_descriptor in enumerate(deice_index,1):
        row = store.revision(deice_descriptor['revision'])
        if row.revision!=deice_counter:
            deice_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=deice_previous:
            deice_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=deice_fingerprint(row.payload):
            deice_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        deice_previous = row.fingerprint
    return {'healthy':len(deice_issues)==0,'versions':len(deice_index),'last':deice_previous,'violations':deice_issues}


def deice_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    deice_numbers = defaultdict(int)
    deice_state_count = defaultdict(int)
    deice_references = set()
    for item in row.payload['queue']:
        if item['reference'] in deice_references:
            raise ValueError('签发快照含同号单据')
        deice_references.add(item['reference'])
        deice_numbers[item['area']] += item['units']
        deice_state_count[item['state']] += 1
    source = row.payload['summary']
    deice_cons = source['used']==sum(deice_numbers.values()) and len(deice_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':deice_cons,
            'by_area':dict(deice_numbers),'states':dict(deice_state_count),'total':len(deice_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def deice_signed_review_queue(store,revision):
    deice_signed = store.revision(revision)
    if deice_signed is None:
        return None
    return sorted((deice_entry for deice_entry in deice_signed.payload['queue'] if deice_entry['state']=='manual'),
                  key=lambda item:(item['deadline'],item['area'],item['reference']))

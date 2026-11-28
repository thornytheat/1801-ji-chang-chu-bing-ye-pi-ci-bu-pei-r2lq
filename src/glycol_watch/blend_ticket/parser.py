import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import deice_Record
from ..profile import deice_FIELDS, deice_AREA_NAMES, deice_CLASSIFICATION

deice_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
deice_SCHEMA = deice_BASE_COLUMNS + tuple(field[0] for field in deice_FIELDS)

class deice_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def deice_timestamp(value, field):
    try:
        deice_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if deice_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as deice_error:
        raise deice_InvalidRow('BAD_TIMESTAMP', field) from deice_error
    return deice_result.astimezone(timezone.utc)


def number(value, field):
    deice_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in deice_normalized:
        deice_groups = deice_normalized.partition('.')[0].split(',')
        if not (1 <= len(deice_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in deice_groups[1:])):
            raise deice_InvalidRow('BAD_NUMBER', field)
    try:
        deice_result = float(deice_normalized.replace(',', ''))
    except ValueError as deice_error:
        raise deice_InvalidRow('BAD_NUMBER', field) from deice_error
    if not math.isfinite(deice_result):
        raise deice_InvalidRow('NONFINITE_READING', field)
    return deice_result


def deice_decode(payload):
    for deice_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(deice_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def deice_parse_rows(payload):
    rows = csv.reader(io.StringIO(deice_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(deice_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as deice_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from deice_error


def deice_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise deice_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise deice_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in deice_AREA_NAMES:
        raise deice_InvalidRow('UNKNOWN_AREA', area)
    deice_happened = deice_timestamp(raw['happened'], 'happened')
    deice_received = deice_timestamp(raw['received'], 'received')
    if deice_received < deice_happened:
        raise deice_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    deice_rev = raw['revision'].strip()
    if not deice_rev.isascii() or not deice_rev.isdecimal() or not 1 <= int(deice_rev) <= 9999:
        raise deice_InvalidRow('BAD_REVISION', reference)
    deice_resolved = deice_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    deice_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if deice_resolved is not None and deice_resolved < deice_happened:
        raise deice_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (deice_resolved is None) != (deice_outcome is None):
        raise deice_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (deice_CLASSIFICATION or deice_outcome is None)):
        raise deice_InvalidRow('BAD_CENSORING', reference)
    if deice_outcome is not None and (deice_outcome < 0 or (deice_CLASSIFICATION and deice_outcome not in (0., 1.))):
        raise deice_InvalidRow('OUTCOME_RANGE', reference)
    readings = deice_parse_readings(raw)
    return deice_Record(reference, area, deice_happened, deice_received, int(deice_rev), deice_resolved, deice_outcome, readings, row, raw['censored']=='1')


def deice_parse_readings(raw):
    deice_glycol = number(raw['glycol'], 'glycol')
    if not 0 <= deice_glycol <= 336:
        raise deice_InvalidRow("READING_RANGE", '回收乙二醇浓度')
    deice_icing = number(raw['icing'], 'icing')
    if not 0 <= deice_icing <= 134:
        raise deice_InvalidRow("READING_RANGE", '积冰厚度')
    deice_holdover = number(raw['holdover'], 'holdover')
    if not 0 <= deice_holdover <= 384:
        raise deice_InvalidRow("READING_RANGE", '保护间隔')
    deice_volume = number(raw['volume'], 'volume')
    if not 0 <= deice_volume <= 512:
        raise deice_InvalidRow("READING_RANGE", '待配原液')
    return deice_glycol, deice_icing, deice_holdover, deice_volume

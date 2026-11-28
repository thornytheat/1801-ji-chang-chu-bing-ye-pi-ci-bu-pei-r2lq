import csv
import io
import json
from hashlib import sha256
from .contracts import deice_Export


def deice_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def deice_fingerprint(payload):
    return sha256(deice_canonical_json(payload).encode()).hexdigest()


def deice_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def deice_export_plan(plan, reference):
    deice_buffer = io.StringIO(newline='')
    deice_writer = csv.writer(deice_buffer,lineterminator='\r\n')
    deice_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for deice_entry in plan.queue:
        item = deice_entry.candidate
        deice_writer.writerow([deice_cell(item.reference),deice_cell(item.area),item.prediction,*item.band,item.source_revision,
                         deice_entry.state,deice_entry.units,'|'.join(deice_entry.resolution)])
    deice_contents = deice_buffer.getvalue().encode('utf-8-sig')
    return deice_Export(deice_contents,'glycol_watch-'+reference[:12]+'.csv',sha256(deice_contents).hexdigest(),len(plan.queue))

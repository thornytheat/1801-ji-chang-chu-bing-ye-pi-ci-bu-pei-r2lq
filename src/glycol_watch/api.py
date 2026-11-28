from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,deice_DEFAULT_INPUT,deice_DEFAULT_CLOCK
from .profile import deice_TITLE,deice_ROLE,deice_DOCUMENT,deice_OUTCOME,deice_UNIT,deice_ACTION,deice_HOLD,deice_BASE_CAPACITY,deice_CAPACITY_LABEL,deice_AREA_NAMES,deice_BRIEF
from .dispatch_receipt.service import deice_ReceiptStore, deice_export_plan, deice_verify_receipt_chain, deice_signed_batch_totals, deice_signed_review_queue
from .dispatch_receipt.contracts import deice_ReplayConflict, deice_StalePlan
from .retest_quota.contracts import deice_RetestRecord
from .retest_quota.service import deice_clock_time

app = FastAPI(title=deice_TITLE,description=deice_BRIEF,version='1.0.0')
deice_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=deice_WEB),name='assets')

class deice_Scenario(BaseModel):
    capacity: int = Field(default=deice_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)

class deice_Issue(deice_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

class deice_RetestReading(BaseModel):
    reference: str = Field(min_length=1,max_length=48)
    revision: int = Field(ge=1,le=9999)
    received: str
    readings: list[float] = Field(min_length=4,max_length=4)

class deice_RetestRequest(deice_Scenario):
    slots: int = Field(ge=0,le=5000)
    records: list[deice_RetestReading] = Field(default_factory=list)

class deice_RetestIssue(deice_RetestRequest):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def deice_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',deice_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',deice_DEFAULT_CLOCK))
        return deice_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error


def deice_storage():
    deice_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    deice_destination.parent.mkdir(parents=True,exist_ok=True)
    return deice_ReceiptStore(deice_destination)


def deice_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def deice_workbench():
    return (deice_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def deice_health():
    return {'status':'ok','project':'glycol_watch'}

@app.get('/api/catalog')
def deice_catalog():
    return {'title':deice_TITLE,'role':deice_ROLE,'document':deice_DOCUMENT,'outcome':deice_OUTCOME,'unit':deice_UNIT,'action':deice_ACTION,
            'hold':deice_HOLD,'capacity':deice_BASE_CAPACITY,'capacity_label':deice_CAPACITY_LABEL,'areas':deice_AREA_NAMES,'brief':deice_BRIEF}

@app.get('/api/plan')
def deice_active_plan():
    report = current().document()
    deice_latest = deice_storage().latest()
    return {'report':report,'revision':deice_latest.revision if deice_latest else 0}

@app.post('/api/preview')
def scenario(request:deice_Scenario):
    session = current()
    return {'report':deice_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.post('/api/retest')
def deice_retest(request:deice_RetestRequest):
    try:
        records = tuple(deice_RetestRecord(row.reference,row.revision,deice_clock_time(row.received),tuple(row.readings))
                        for row in request.records)
        return current().retest(request.slots,request.capacity,request.unavailable,records)
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error

@app.post('/api/retest/issue')
def deice_retest_issue(request:deice_RetestIssue):
    try:
        records = tuple(deice_RetestRecord(row.reference,row.revision,deice_clock_time(row.received),tuple(row.readings))
                        for row in request.records)
        report = current().retest_document(request.slots,request.capacity,request.unavailable,records)
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='试算已变更，请重算后签发')
    try:
        deice_entry,deice_created = deice_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (deice_StalePlan,deice_ReplayConflict) as deice_error:
        raise HTTPException(status_code=409,detail=str(deice_error)) from deice_error
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error
    return JSONResponse(deice_entry.public(),status_code=201 if deice_created else 200)

@app.get('/api/records/{reference}')
def deice_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as deice_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from deice_error

@app.get('/api/evidence')
def deice_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def deice_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def deice_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def deice_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=deice_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None):
    try:
        key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error
    deice_file = deice_export_plan(plan,key)
    return Response(deice_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{deice_file.filename}"','X-Content-SHA256':deice_file.sha256})

@app.post('/api/issue')
def deice_issue(request:deice_Issue):
    report = deice_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        deice_entry,deice_created = deice_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (deice_StalePlan,deice_ReplayConflict) as deice_error:
        raise HTTPException(status_code=409,detail=str(deice_error)) from deice_error
    except ValueError as deice_error:
        raise HTTPException(status_code=422,detail=str(deice_error)) from deice_error
    return JSONResponse(deice_entry.public(),status_code=201 if deice_created else 200)

@app.get('/api/issued')
def deice_signed_index():
    deice_book = deice_storage()
    return {'history':deice_book.timeline(),'integrity':deice_verify_receipt_chain(deice_book)}

@app.get('/api/issued/{revision}/review')
def deice_signed_review(revision:int):
    deice_tasks=deice_signed_review_queue(deice_storage(),revision)
    if deice_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':deice_tasks}

@app.get('/api/issued/{revision}/totals')
def deice_signed_totals(revision:int):
    deice_result=deice_signed_batch_totals(deice_storage(),revision)
    if deice_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return deice_result

@app.get('/api/issued/{revision}')
def deice_signed_revision(revision:int):
    deice_result=deice_storage().revision(revision)
    if deice_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return deice_result.public()

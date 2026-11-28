import csv
from io import StringIO
from fastapi.testclient import TestClient
from glycol_watch.api import app
from glycol_watch.profile import deice_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    deice_client=TestClient(app)
    assert deice_client.get('/health').json()['status']=='ok'
    before=deice_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    deice_response=deice_client.post('/api/preview',json={'capacity':0})
    assert deice_response.status_code==200
    after=deice_response.json()['report']
    assert after['summary']['used']==0
    assert deice_response.json()['comparison']['changed']
    deice_first=before['queue'][0]['reference']
    assert deice_client.get('/api/records/'+deice_first).json()['reference']==deice_first
    assert deice_client.get('/api/records/not-found').status_code==404
    deice_rejected=deice_client.get('/api/rejections').json()['rows']
    assert len(deice_rejected)==before['evidence']['source']['rejected']
    deice_csv_result=deice_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(deice_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    deice_issue=deice_client.post('/api/issue',json=payload)
    assert deice_issue.status_code==201 and deice_issue.json()['revision']==1
    assert deice_client.post('/api/issue',json=payload).status_code==200
    assert deice_client.post('/api/issue',json={**payload,'capacity':deice_BASE_CAPACITY}).status_code==409
    assert deice_client.get('/api/issued/1').json()==deice_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    deice_client=TestClient(app)
    reference=deice_client.get('/api/plan').json()['report']['queue'][0]['reference']
    deice_detail=deice_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in deice_detail['measurement_bounds']}=={row['field'] for row in deice_detail['signals']}
    deice_horizon=deice_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in deice_horizon['residuals']['bands'])>25
    assert len(deice_horizon['area_impact'])==3
    assert deice_horizon['capacity_sensitivity'][0]['capacity']==0
    assert deice_horizon['timeline']['queued']==deice_horizon['outlier_reasons']['items']


def test_workbench_offers_retest_controls(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    deice_client=TestClient(app)
    deice_page=deice_client.get('/').text
    assert 'retest-tools' in deice_page and '复测名额' in deice_page
    deice_arranged=deice_client.post('/api/retest',json={'slots':3})
    assert deice_arranged.status_code==200
    deice_body=deice_arranged.json()
    assert deice_body['quota']['summary']['allocated']==3
    assert sum(row['units'] for row in deice_body['queue'])==deice_body['summary']['used']

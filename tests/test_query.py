from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_select():
    r = client.post('/api/v1/query', json={'query':'SELECT ?s WHERE { ?s ?p ?o } LIMIT 2'})
    assert r.status_code == 200
    assert r.json()['returned_rows'] == 2
    assert r.json()['variables'] == ['s']

def test_ask():
    assert client.post('/api/v1/query',json={'query':'ASK { ?s ?p ?o }'}).json()['boolean'] is True

def test_block_remote():
    for q in ['SELECT * FROM <https://example.com> WHERE {?s ?p ?o}', 'SELECT * WHERE { SERVICE <https://example.com> {?s ?p ?o}}', 'DELETE WHERE {?s ?p ?o}']:
        assert client.post('/api/v1/query',json={'query':q}).status_code == 400

def test_update_rejected_with_specific_message():
    for q in ['INSERT DATA { <urn:a> <urn:b> <urn:c> }', 'DELETE WHERE {?s ?p ?o}', 'LOAD <http://example.com>']:
        r = client.post('/api/v1/query', json={'query': q})
        assert r.status_code == 400
        assert r.json()['detail']['message'] == 'Hanya SELECT dan ASK yang diizinkan.'

def test_malformed_query_reports_syntax_error():
    r = client.post('/api/v1/query', json={'query': 'SELECT ?s WHERE { ?s '})
    assert r.status_code == 400
    assert r.json()['detail']['message'] == 'Sintaks SPARQL tidak valid.'

def test_types_and_unbound():
    r=client.post('/api/v1/query',json={'query':'SELECT ?n ?text ?empty WHERE { BIND(42 AS ?n) BIND("SERVICE"@id AS ?text) OPTIONAL { <urn:none> <urn:none> ?empty }}'})
    assert r.status_code==200
    row=r.json()['rows'][0]
    assert row['n']['datatype'].endswith('integer')
    assert row['text']['language']=='id'
    assert row['empty'] is None

def test_empty_and_false():
    q='{ <urn:missing> <urn:missing> ?o }'
    assert client.post('/api/v1/query',json={'query':'SELECT ?o WHERE '+q}).json()['rows']==[]
    assert client.post('/api/v1/query',json={'query':'ASK '+q}).json()['boolean'] is False

def test_validation():
    for q in ['', '   ', 'x'*20001]:
        assert client.post('/api/v1/query',json={'query':q}).status_code==422
    assert client.post('/api/v1/query',json={'query':'not a query'}).status_code==400

def test_limits():
    for limit, truncated in [(200,False),(201,True)]:
        r=client.post('/api/v1/query',json={'query':f'SELECT ?s WHERE {{ ?s ?p ?o }} LIMIT {limit}'})
        assert r.json()['returned_rows']==200
        assert r.json()['truncated'] is truncated

def test_nested_remote():
    q='SELECT * WHERE { { SELECT * WHERE { SERVICE SILENT <https://example.com> {?s ?p ?o} } } }'
    assert client.post('/api/v1/query',json={'query':q}).status_code==400

def test_timeout_recovery(monkeypatch):
    from app.services import query_service
    monkeypatch.setattr(query_service,'TIMEOUT_SECONDS',.001)
    assert client.post('/api/v1/query',json={'query':'ASK {?s ?p ?o}'}).status_code==504
    monkeypatch.setattr(query_service,'TIMEOUT_SECONDS',10)
    assert client.post('/api/v1/query',json={'query':'ASK {?s ?p ?o}'}).status_code==200

def test_busy():
    from app.services.query_service import _gate
    _gate.acquire()
    try:
        assert client.post('/api/v1/query',json={'query':'ASK {?s ?p ?o}'}).status_code==429
    finally:
        _gate.release()

def test_all_unbound_row():
    r=client.post('/api/v1/query',json={'query':'SELECT ?empty WHERE { OPTIONAL { <urn:none> <urn:none> ?empty } }'})
    assert r.json()['rows']==[{'empty':None}]

def partial_worker(send, *args):
    import os, struct, time
    os.write(send.fileno(),struct.pack('!i',100))
    os.write(send.fileno(),b'x')
    time.sleep(5)

def test_partial_ipc_deadline(monkeypatch):
    import time
    from app.services import query_service
    original=query_service.worker
    monkeypatch.setattr(query_service,'worker',partial_worker)
    monkeypatch.setattr(query_service,'TIMEOUT_SECONDS',.4)
    start=time.monotonic()
    assert client.post('/api/v1/query',json={'query':'ASK {?s ?p ?o}'}).status_code==504
    assert time.monotonic()-start<2
    monkeypatch.setattr(query_service,'worker',original)
    monkeypatch.setattr(query_service,'TIMEOUT_SECONDS',10)
    assert client.post('/api/v1/query',json={'query':'ASK {?s ?p ?o}'}).status_code==200

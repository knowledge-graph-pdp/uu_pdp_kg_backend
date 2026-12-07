from fastapi.testclient import TestClient
from app.main import app


def test_examples():
    with TestClient(app) as c:
        r=c.get('/api/v1/query/examples')
        assert r.status_code==200
        examples=r.json()['examples']
        assert len(examples)==5
        assert len({e['id'] for e in examples})==5
        for e in examples:
            result=c.post('/api/v1/query',json={'query':e['query']})
            assert result.status_code==200, e['id']
            assert result.json()['returned_rows']>0, e['id']

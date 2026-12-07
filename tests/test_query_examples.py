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

            expected={'cq1':'Pasal_46_ayat_1','cq2':'Pasal_30','cq3':'DataPribadiUmum','cq4':'Norm_57_2','cq5':'Norm_25_1'}
            values={b['value'].rsplit('/',1)[-1] for row in result.json()['rows'] for b in row.values() if b}
            assert expected[e['id']] in values

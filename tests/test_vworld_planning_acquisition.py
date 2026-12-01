import io
import json

import pytest
from shapely.geometry import box

from services.source_geo.acquire_vworld_planning import fetch, reconcile_geometry, recover_invalid_evidence, subdivisions, tiles, write_partition


class Worker:
    def __init__(self, responses):
        self.stdin=io.StringIO()
        self.stdout=io.StringIO(''.join(json.dumps(x)+'\n' for x in responses))


def response(total, page, features):
    return {'http':200,'body':{'response':{'status':'OK','record':{'total':str(total),'current':str(len(features))},
        'page':{'total':str((total+99)//100),'current':str(page)},
        'result':{'featureCollection':{'features':features}}}}}


def test_partition_grid_covers_boundary_and_split_preserves_bbox():
    geometry=box(0,0,.04,.04)
    cells=list(tiles(geometry.bounds,geometry))
    assert len(cells)==4
    assert all((b[2]-b[0])<=.03 and (b[3]-b[1])<=.03 for _,_,b in cells)
    assert sum(box(*x).area for x in subdivisions((0,0,4,2)))==8


def test_fetch_all_pages():
    worker=Worker([response(101,1,[{'id':str(i)} for i in range(100)]),response(101,2,[{'id':'100'}])])
    features,requests=fetch(worker,'LT_C_UQ111',(0,0,1,1))
    assert len(features)==101 and requests==2
    assert len(worker.stdin.getvalue().splitlines())==2


def test_exact_ceiling_splits_without_accepting_truncated_result():
    worker=Worker([response(500,1,[{}]*100)])
    assert fetch(worker,'LT_C_UQ111',(0,0,1,1))==(None,1)


def test_changed_total_rejects_partition():
    worker=Worker([response(101,1,[{}]*100),response(102,2,[{},{}])])
    with pytest.raises(RuntimeError,match='provider_total_changed'):
        fetch(worker,'LT_C_UQ111',(0,0,1,1))


def test_provider_errors_are_not_empty_results():
    worker=Worker([{'http':200,'body':{'response':{'status':'ERROR','error':{'code':'LIMIT_EXCEEDED'}}}}])
    with pytest.raises(RuntimeError,match='LIMIT_EXCEEDED'):
        fetch(worker,'LT_C_UQ111',(0,0,1,1))


def test_recover_invalid_evidence_stores_only_requested_ids_and_fails_closed():
    class Transaction:
        def __enter__(self): pass
        def __exit__(self, *args): pass
    class Result:
        def __init__(self, rows): self.rows = rows
        def fetchall(self): return self.rows
    class Connection:
        def __init__(self, rows): self.rows, self.writes = rows, []
        def execute(self, sql, params):
            if sql.lstrip().startswith('SELECT'): return Result(self.rows)
            self.writes.append(params)
        def transaction(self): return Transaction()
    payload={'layer':'LT_C_UQ111','bounds':[0,0,1,1], 'invalid_ids':['LT_C_UQ111.bad']}
    conn=Connection([('partition',payload)])
    worker=Worker([response(2,1,[{'id':'LT_C_UQ111.bad'}, {'id':'LT_C_UQ111.other'}])])
    recover_invalid_evidence(conn,worker)
    assert len(conn.writes)==1 and conn.writes[0][2]=='LT_C_UQ111.bad'
    conn=Connection([('partition',payload)])
    with pytest.raises(RuntimeError, match='recovery_feature_missing_or_changed'):
        recover_invalid_evidence(conn,Worker([response(1,1,[{'id':'LT_C_UQ111.other'}])]))
    assert not conn.writes
    worker=Worker([])
    recover_invalid_evidence(Connection([]),worker)
    assert worker.stdin.getvalue()==''


def test_reconciliation_uses_transactional_sql():
    class Connection:
        def execute(self, sql, params=None): self.sql = sql
    conn=Connection()
    reconcile_geometry(conn)
    assert 'pg_advisory_xact_lock' in conn.sql
    assert 'planning_partition_resolution' in conn.sql
    assert conn.sql.rstrip().endswith('COMMIT;')


def test_valid_features_survive_invalid_and_conflict():
    class Cursor:
        rowcount = 0
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def execute(self,sql,params):
            if 'RETURNING source_key' in sql:
                self.result = [('LT_C_UQ111.new',)]
            elif sql.startswith('SELECT'):
                self.result = [('LT_C_UQ111.new',True),('LT_C_UQ111.conflict',False)]
            return self
        def fetchall(self): return self.result
    class Transaction:
        def __enter__(self): pass
        def __exit__(self,*args): pass
    class Connection:
        def cursor(self): return Cursor()
        def transaction(self): return Transaction()
    geom=box(0,0,1,1).__geo_interface__
    def feature(fid, geometry):
        return {'id':'LT_C_UQ111.'+fid,'properties':{'uname':'test'},'geometry':geometry}
    payload={'layer':'LT_C_UQ111','bounds':(0,0,2,2)}
    result=write_partition(Connection(),'p',payload,[feature('new',geom),feature('conflict',geom),feature('bad',None)],1)
    assert result['state']=='partial'
    assert result['inserted']==1 and result['conflict_ids']==['LT_C_UQ111.conflict']
    assert result['invalid_ids']==['LT_C_UQ111.bad']

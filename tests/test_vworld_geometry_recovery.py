"""PostGIS regressions; requires an explicitly marked disposable source_geo DB."""
import os
from pathlib import Path
from uuid import uuid4

import pytest

DSN = os.environ.get("PLANNING_TEST_POSTGRES_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="isolated PostGIS not configured")
LAYER = "LT_C_UPISUQ161"
SQL = Path(__file__).resolve().parents[1] / "services/source_geo/recover_vworld_planning.sql"


@pytest.fixture
def db():
    import psycopg
    assert os.environ.get("PLANNING_TEST_ISOLATED") == "yes"
    connection = psycopg.connect(DSN, autocommit=True)
    assert connection.execute("SELECT current_database(), current_setting('urf.test_instance', true)").fetchone() == (
        "source_geo", "planning-recovery-isolated")
    assert connection.info.host in ("127.0.0.1", "localhost")
    yield connection
    connection.close()


@pytest.fixture
def make_case(db):
    from psycopg.types.json import Jsonb
    created = []

    def create(wkt, *, wrong_prefix=False, outside=False):
        sid = "vworld:planning:test397-" + uuid4().hex
        created.append(sid)
        ident = ("LT_C_UQ111" if wrong_prefix else LAYER) + ".synthetic"
        geom = db.execute("SELECT public.ST_AsGeoJSON(public.ST_Transform(public.ST_GeomFromText(%s,5186),4326),15)::jsonb", (wkt,)).fetchone()[0]
        feature = {"id": ident, "properties": {"uname": "synthetic"}, "geometry": geom}
        key = LAYER + ":31010:0:0"
        payload = {"layer": LAYER, "region": "31", "admin_code": "31010", "state": "partial",
                   "bounds": [130, 40, 131, 41] if outside else [126, 36, 128, 39],
                   "invalid_ids": [ident], "conflict_ids": [], "duplicate_response_ids": []}
        db.execute("INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status) VALUES(%s,%s,%s,'acquiring')", (sid, sid, "a"*64))
        db.execute("INSERT INTO evidence.source_records VALUES(%s,%s,%s,'planning_partition',%s)", (sid, key, "31010", Jsonb(payload)))
        db.execute("INSERT INTO evidence.source_records VALUES(%s,%s,%s,'planning_invalid',%s)", (sid, key+":invalid:0", ident, Jsonb(feature)))
        return sid, key, ident, feature

    yield create
    db.rollback()
    for sid in created:
        db.execute("DELETE FROM geo.planning_validated_editions WHERE snapshot_id=%s", (sid,))
        db.execute("DELETE FROM geo.planning_zones WHERE snapshot_id=%s", (sid,))
        db.execute("DELETE FROM evidence.source_records WHERE snapshot_id=%s", (sid,))
        db.execute("DELETE FROM evidence.source_snapshots WHERE snapshot_id=%s", (sid,))


def recover(db, sid):
    db.execute("SELECT set_config('urf.planning_snapshot',%s,false)", (sid,))
    db.execute(SQL.read_text(encoding="utf-8"))


def assessment(db, sid):
    return db.execute("SELECT payload FROM evidence.source_records WHERE snapshot_id=%s AND status='planning_repair_assessment'", (sid,)).fetchall()


def spike(height):
    return f"POLYGON((200000 450000,200010 450000,200010 450010,200005 450010,200005 {450010+height},200005 450010,200000 450010,200000 450000))"


def test_collection_fallback_preserves_source_and_is_idempotent(db, make_case):
    sid, key, ident, _ = make_case(spike(.005))
    source = db.execute("SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s ORDER BY record_key", (sid,)).fetchall()
    recover(db, sid)
    result = assessment(db, sid)[0][0]
    assert result["decision"] == "accepted"
    assert result["policy"] == "dual-method-collection-v1"
    assert result["source_linework_type"] == "GEOMETRYCOLLECTION"
    zone = db.execute("SELECT status,attributes,public.ST_AsEWKB(geom),public.ST_IsValid(geom),public.ST_SRID(geom) FROM geo.planning_zones WHERE snapshot_id=%s", (sid,)).fetchone()
    assert zone[0] == "vworld_spatial_repaired_reference" and zone[3:] == (True, 5186)
    assert zone[1]["repair"]["repair_crs"] == "EPSG:4326"
    resolution = db.execute("SELECT payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=%s", (sid, "resolution:"+key)).fetchone()[0]
    assert resolution["resolution"] == "complete_with_derived_geometry"
    assert resolution["repair_policies"] == ["dual-method-collection-v1"]
    recover(db, sid)
    assert db.execute("SELECT status,attributes,public.ST_AsEWKB(geom),public.ST_IsValid(geom),public.ST_SRID(geom) FROM geo.planning_zones WHERE snapshot_id=%s", (sid,)).fetchone() == zone
    assert assessment(db, sid)[0][0] == result
    for record, payload in source:
        assert db.execute("SELECT payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=%s", (sid, record)).fetchone()[0] == payload


@pytest.mark.parametrize("wkt", [
    spike(.02),  # A remnant two centimetres off the boundary must remain blocked.
    "POLYGON((200000 450000,200010 450000,200010 450010,200000 450010,200000 450000),(200000 450000,200010 450000,200010 450010,200000 450010,200000 450000))",
    "MULTIPOLYGON(((200000 450000,200010 450000,200010 450010,200000 450010,200000 450000)),((200002 450002,200008 450002,200008 450008,200002 450008,200002 450002)))",
    "MULTIPOLYGON(((200000 450000,200010 450000,200010 450010,200000 450010,200000 450000)),((200005 450000,200006 450000,200005 450000,200005 450000)))",
])
def test_empty_unequal_off_boundary_and_component_loss_stay_blocked(db, make_case, wkt):
    sid, key, _, _ = make_case(wkt)
    recover(db, sid)
    assert all(r[0]["decision"] != "accepted" for r in assessment(db, sid))
    assert db.execute("SELECT count(*) FROM geo.planning_zones WHERE snapshot_id=%s", (sid,)).fetchone()[0] == 0
    assert db.execute("SELECT payload->>'resolution' FROM evidence.source_records WHERE snapshot_id=%s AND record_key=%s", (sid, "resolution:"+key)).fetchone()[0] == "partial_unresolved_geometry"


@pytest.mark.parametrize("options", [{"wrong_prefix": True}, {"outside": True}])
def test_fallback_keeps_identity_and_geographic_guards(db, make_case, options):
    sid, _, _, _ = make_case(spike(.005), **options)
    recover(db, sid)
    assert assessment(db, sid)[0][0]["decision"] == "geographic_or_identity_inconsistency"


def test_new_conflicting_observation_quarantines_prior_fallback(db, make_case):
    from psycopg.types.json import Jsonb
    sid, key, ident, feature = make_case(spike(.005))
    recover(db, sid)
    assert assessment(db, sid)[0][0]["decision"] == "accepted"
    feature["properties"]["uname"] = "conflicting observation"
    db.execute("INSERT INTO evidence.source_records VALUES(%s,%s,%s,'planning_invalid',%s)", (sid, key+":invalid:1", ident, Jsonb(feature)))
    recover(db, sid)
    assert all(r[0]["decision"] == "conflicting_observation_or_existing_feature" for r in assessment(db, sid))
    assert db.execute("SELECT status FROM geo.planning_zones WHERE snapshot_id=%s", (sid,)).fetchone()[0] == "vworld_spatial_repair_quarantined"


def test_existing_native_feature_is_not_overwritten(db, make_case):
    sid, _, ident, _ = make_case(spike(.005))
    db.execute("INSERT INTO geo.planning_zones VALUES(%s,%s,NULL,NULL,'vworld_spatial_unverified','{}',public.ST_MakeEnvelope(200000,450000,200010,450010,5186))", (sid, ident))
    recover(db, sid)
    assert assessment(db, sid)[0][0]["decision"] == "conflicting_observation_or_existing_feature"
    assert db.execute("SELECT status FROM geo.planning_zones WHERE snapshot_id=%s", (sid,)).fetchone()[0] == "vworld_spatial_unverified"


def test_legacy_acceptance_metadata_and_validated_immutability(db, make_case):
    sid, _, _, _ = make_case("POLYGON((200000 450000,200010 450010,200000 450010,200010 450000,200000 450000))")
    recover(db, sid)
    result = assessment(db, sid)[0][0]
    assert result["decision"] == "accepted" and result["policy"] == "dual-method-v1"
    assert "repair_crs" not in result
    db.execute("INSERT INTO geo.planning_validated_editions(snapshot_id,validation) VALUES(%s,'{}')", (sid,))
    with pytest.raises(Exception, match="validated planning edition is immutable"):
        recover(db, sid)
    db.rollback()
    assert assessment(db, sid)[0][0] == result

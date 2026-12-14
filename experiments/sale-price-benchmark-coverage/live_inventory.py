"""Read-only inventory and geographic resolver spot check for the pinned replay."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.market_intelligence.geographic import coverage_for, parse, query
from services.market_intelligence.sale_price_benchmark import _normalize_market, _resolve_transactions
from services.review_ui.source_geo_postgres import connection
from services.source_geo.edition_refs import scoped_editions


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path, required=True)
    cli.add_argument("--boundary", type=Path, required=True)
    args = cli.parse_args()
    expected = json.loads(args.bundle.read_bytes())
    with connection() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        ref, _, _, report = scoped_editions(db, ["market"])["market"]
        assert report["members"] == expected["members"]
        editions = db.execute("SELECT scope,snapshot_id FROM geo.planning_active_edition "
                              "WHERE scope LIKE 'catalog:%' ORDER BY scope").fetchall()
        months, _ = coverage_for(db, report["members"]["transactions"], report["districts"])
        assert {d: sorted(values) for d, values in months.items()} == report["district_months"]
        for kind, table in (("transactions", "apartment_transactions"),
                            ("complexes", "apartment_complexes"),
                            ("supply", "sale_announcements"), ("housing_models", "housing_models")):
            observed, = db.execute(f"SELECT count(*) FROM market.{table} WHERE snapshot_id=%s",
                                   (report["members"][kind],)).fetchone()
            assert observed == expected["counts"][kind]
        edition = "sgis-2025q2-nationwide"
        _, boundary_hash = db.execute("SELECT reference_date,source_sha256 FROM geo.administrative_editions "
                                      "WHERE edition=%s AND NOT synthetic", (edition,)).fetchone()
        units = db.execute("""SELECT p.code,b.code,p.name,b.name FROM geo.administrative_boundaries b
            JOIN geo.administrative_boundaries p ON p.edition=b.edition AND p.level='sido'
                AND p.code=left(b.code,2) WHERE b.edition=%s AND b.level='sigungu'
            ORDER BY p.code,b.code""", (edition,)).fetchall()
        edges = db.execute("""SELECT a.code,b.code FROM geo.administrative_boundaries a
            JOIN geo.administrative_boundaries b ON a.edition=b.edition AND a.level=b.level
                AND a.code<b.code AND a.geom && b.geom
            WHERE a.edition=%s AND a.level='sigungu' AND public.ST_Touches(a.geom,b.geom)
                AND public.ST_Dimension(public.ST_Intersection(a.geom,b.geom))=1
            ORDER BY a.code,b.code""", (edition,)).fetchall()
    args.boundary.write_text(json.dumps(dict(edition=edition, units=units, edges=edges), ensure_ascii=False),
                             encoding="utf8")
    print(json.dumps(dict(market=ref.edition_id, catalog=editions, boundary=boundary_hash,
                          district_months=sum(map(len, months.values()))), ensure_ascii=False))
    for region in ("서울특별시 구로구", "경기도 과천시", "인천광역시 부평구", "부산광역시 동구", "강원특별자치도 원주시"):
        packet = query(*parse(urlencode(dict(region=region, area_min=1, area_max=1000))),
                       include_regional=False, include_area_breakdown=True)
        market = _normalize_market(packet, None)
        result, reason, diag = _resolve_transactions(market, region, 84, "2026-10-31")
        print(json.dumps(dict(region=region, result=result is not None, reason=reason,
                              period=market["period"], **diag), ensure_ascii=False))


if __name__ == "__main__":
    main()

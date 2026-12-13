"""Load nationwide Bank of Korea ECOS daily reference rates into Source & Geo."""

import argparse
import hashlib
import json
import os
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

import psycopg
from dotenv import dotenv_values
from psycopg.types.json import Jsonb

API = "https://ecos.bok.or.kr/api"
INDICATORS = {
    "bok_base_rate": ("722Y001", "0101000"),
    "cd_91_day": ("817Y002", "010502000"),
}
UNIT = "연%"
KST = timezone(timedelta(hours=9))


def ecos_rows(key, service, tail):
    url = f"{API}/{service}/{quote(key, safe='')}/json/kr/1/1000/{tail}"
    try:
        with urlopen(url, timeout=30) as response:
            payload = json.load(response)
        if "RESULT" in payload:
            raise ValueError("ECOS returned an API error")
        result = payload[service]
        rows = result["row"]
        if not rows or len(rows) != int(result["list_total_count"]):
            raise ValueError("ECOS response is empty or incomplete")
        return rows
    except (URLError, OSError, KeyError, TypeError, ValueError):
        raise ValueError(f"ECOS {service} request failed for {tail}") from None


def collect(key, start, end, stat, item):
    metadata = ecos_rows(key, "StatisticItemList", stat)
    if not any(row["ITEM_CODE"] == item and row["CYCLE"] == "D"
               and row["UNIT_NAME"] == UNIT for row in metadata):
        raise ValueError(f"ECOS daily annual-percent metadata mismatch for {stat}/{item}")

    observations = {}
    for row in ecos_rows(key, "StatisticSearch", f"{stat}/D/{start:%Y%m%d}/{end:%Y%m%d}/{item}"):
        try:
            day = datetime.strptime(row["TIME"], "%Y%m%d").date()
            rate = Decimal(row["DATA_VALUE"])
            if (row["STAT_CODE"], row["ITEM_CODE1"], row["UNIT_NAME"]) != (stat, item, UNIT):
                raise ValueError
            if day in observations or not start <= day <= end or not rate.is_finite():
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation):
            raise ValueError(f"Invalid ECOS observation for {stat}/{item}") from None
        observations[day] = rate
    return observations


def store(db, indicator, stat, item, start, end, observations, retrieved_at):
    existing = db.execute(
        """SELECT DISTINCT ON (observation_date) observation_date, revision, rate_percent
           FROM macro.interest_rate_observations
           WHERE indicator_id = %s AND observation_date BETWEEN %s AND %s
           ORDER BY observation_date, revision DESC""",
        (indicator, start, end),
    ).fetchall()
    latest = {day: (revision, rate) for day, revision, rate in existing}
    changes = []
    for day, rate in sorted(observations.items()):
        previous = latest.get(day)
        if previous is None or previous[1] != rate:
            changes.append((day, rate, 1 if previous is None else previous[0] + 1))

    if changes:
        source_id = f"ecos:{stat}:{item}:D"
        rows = [(day.isoformat(), str(rate)) for day, rate in sorted(observations.items())]
        digest = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
        snapshot = f"{source_id}:{digest}"
        db.execute(
            """INSERT INTO evidence.source_snapshots
               (snapshot_id, source_id, sha256, reference_date, acquired_at, status, metadata)
               VALUES (%s, %s, %s, %s, %s, 'observed', %s)
               ON CONFLICT (snapshot_id) DO NOTHING""",
            (snapshot, source_id, digest, max(observations), retrieved_at, Jsonb({
                "source_url": API + "/", "statistics_code": stat, "item_code": item,
                "frequency": "D", "unit": UNIT, "hash_basis": "sorted_date_rate_pairs_v1",
                "observation_count": len(observations),
            })),
        )
        with db.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO macro.interest_rate_observations
                   (indicator_id, observation_date, rate_percent, revision, statistics_code,
                    item_code, retrieved_at, snapshot_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                [(indicator, day, rate, revision, stat, item, retrieved_at, snapshot)
                 for day, rate, revision in changes],
            )
    return len(changes)


def ingest(db, key, start, end):
    report = {}
    with db.transaction():
        if db.execute("SELECT current_database()").fetchone()[0] != "source_geo":
            raise ValueError("ECOS ingestion requires the source_geo database")
        db.execute("SELECT pg_advisory_xact_lock(hashtext('source_geo:ecos_ingest'))")
        for indicator, (stat, item) in INDICATORS.items():
            observations = collect(key, start, end, stat, item)
            retrieved_at = datetime.now(timezone.utc)
            inserted = store(db, indicator, stat, item, start, end, observations, retrieved_at)
            report[indicator] = {
                "observations": len(observations), "inserted_revisions": inserted,
                "first": min(observations).isoformat(), "latest": max(observations).isoformat(),
            }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("initial", "incremental"), required=True)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    key = os.environ.get("ECOS_API_KEY") or dotenv_values(
        args.env_file, interpolate=False, encoding="utf-8-sig"
    ).get("ECOS_API_KEY")
    dsn = os.environ.get("SOURCE_GEO_POSTGRES_DSN")
    if not key or not dsn:
        parser.error("ECOS_API_KEY and SOURCE_GEO_POSTGRES_DSN are required")

    end = datetime.now(KST).date()
    if args.mode == "initial":
        year = end.year - 1
        day = min(end.day, monthrange(year, end.month)[1])
        start = date(year, end.month, day) + timedelta(days=1)
    else:
        start = end - timedelta(days=13)

    try:
        with psycopg.connect(dsn, autocommit=True) as db:
            report = ingest(db, key, start, end)
    except (ValueError, psycopg.Error) as exc:
        parser.exit(1, f"ECOS ingestion failed ({type(exc).__name__})\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()

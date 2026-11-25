"""Export reference-only diagnostics from the existing R8 capture replay."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from domain.site_parcel_membership import compare_parcel_sets
from tools import verify_atlas_reference_intersections as replay

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def sample_pnus(case):
    if case == "guwol":
        return {
            row["pnu"]
            for row in replay.report("official_partial_parcel_crosscheck.json")["records"]
        }
    if case == "gocheok-control":
        crosswalk = ROOT / "experiments/g1-official-boundary/reports/parcel_crosswalk.csv"
        with crosswalk.open(encoding="utf-8", newline="") as stream:
            return {row["pnu"] for row in csv.DictReader(stream)}
    return set()


def reference_rows(case, archive, scratch, seoul_zip):
    path, body, entry, parcel_source = replay.setup(case, archive, scratch, seoul_zip)
    viewport = urlencode({"bbox": ",".join(map(str, replay.provider_body_extent(entry))), "zoom": 17})

    def boundaries(query_string):
        return replay.response_replay(body, entry, query_string)

    feature, = boundaries(viewport)["features"]
    identity = {key: feature["properties"][key] for key in ("boundary_id", "source_version")}
    result = replay.query(
        viewport + "&" + urlencode(identity),
        boundaries=boundaries,
        inventory=lambda: replay.FileInventory(path),
        membership=replay.recorded_membership(),
    )
    return identity, result, parcel_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktrees", type=Path, required=True)
    parser.add_argument("--seoul-zip", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True, help="Private working directory.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    ledger = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    projects, parcels = [], []
    for case in ledger:
        project = dict.fromkeys((
            "official_parcel_count", "generated_parcel_count", "exact_set_match",
            "matched", "missing", "additional", "precision", "recall", "f1", "jaccard",
            "official_partial_count", "official_touch_count",
        ))
        project.update(case=case, status="BLOCKED", reference_replay=None)
        projects.append(project)
        if not ledger[case]["reference_replay"]:
            continue

        identity, result, source = reference_rows(case, args.worktrees, args.scratch, args.seoul_zip)
        rows = result["intersections"]
        counts = Counter(row["relation"] for row in rows)
        candidates = {row["pnu"] for row in rows if row["relation"] == "positive_area"}
        sample = sample_pnus(case)
        project["official_comparison_gate"] = compare_parcel_sets(candidates, None)
        project["reference_replay"] = {
            **identity,
            "boundary_source": result["boundary_source"],
            "parcel_source": source,
            "tested_count": len(rows),
            "generated_count": len(candidates),
            "candidate_set_sha256": result["candidate_set_sha256"],
            "partial_count": sum(row.get("partial_parcel", False) for row in rows),
            "touch_count": counts["touch_only"],
            "disjoint_count": counts["disjoint"],
            "invalid_count": counts["invalid"],
            "sample_listed_count": len(sample) if sample else None,
            "sample_candidate_overlap_count": len(sample & candidates) if sample else None,
        }
        for row in rows:
            pnu = row["pnu"]
            parcels.append({
                "case": case,
                "pnu": pnu,
                "parcel_edition": row["source_edition"],
                "reference_relation": row["relation"],
                "reference_candidate": pnu in candidates,
                "reference_partial": row.get("partial_parcel"),
                "reference_area_m2": row["intersection_area_m2"],
                "reference_fraction": row["parcel_fraction"],
                "listed_in_nonoracle_sample": True if pnu in sample else None,
                "official_membership": None,
                "official_comparison": "blocked",
            })

    (args.output / "projects.json").write_text(
        json.dumps(projects, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    with (args.output / "parcels.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(parcels[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(parcels)


if __name__ == "__main__":
    main()

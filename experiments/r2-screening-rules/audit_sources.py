"""Reproduce the bounded real-document cross-check; does not activate legal rules.

Optional read-only dependencies: pypdf==6.16.2, olefile==0.47 (installed versions
are recorded in the output; use requirements-evidence.txt for the tested versions).
"""
from dataclasses import asdict
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
from html import unescape
import importlib.metadata
import json
from pathlib import Path
import re
import struct
import zlib

from screening import Area, Evidence, RuleDefinition, ScreeningInput, evaluate

ROOT = Path(__file__).resolve().parent


def hwp_text(path):
    import olefile
    paragraphs = []
    with olefile.OleFileIO(path) as source:
        compressed = struct.unpack_from("<I", source.openstream("FileHeader").read(), 36)[0] & 1
        for stream in source.listdir():
            if stream[0] != "BodyText":
                continue
            body = source.openstream(stream).read()
            if compressed:
                body = zlib.decompress(body, -15)
            pos = 0
            while pos + 4 <= len(body):
                header = struct.unpack_from("<I", body, pos)[0]
                pos += 4
                tag, size = header & 1023, header >> 20
                if size == 4095:
                    size = struct.unpack_from("<I", body, pos)[0]
                    pos += 4
                block = body[pos:pos + size]
                pos += size
                if tag == 67:
                    paragraphs.append(block.decode("utf-16le", errors="replace"))
    return "\n".join(paragraphs)


def reconcile_bcr(site_area, footprint, published_percent):
    """Document rounding consistency only; no legal ceiling or compliance outcome."""
    with localcontext() as ctx:
        ctx.prec = 40
        value = Decimal(footprint) / Decimal(site_area) * 100
        rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"calculated_percent": str(value), "rounded_percent": str(rounded),
            "published_percent": published_percent,
            "rounding_consistent": rounded == Decimal(published_percent),
            "legal_outcome": "unknown"}


def audit(raw):
    from pypdf import PdfReader
    manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    by_id = {x["id"]: x for x in manifest}
    for item in manifest:
        path = raw / (item["id"] + ".bin")
        if "sha256" in item and hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("source hash mismatch: " + item["id"])
    pdf = PdfReader(raw / "guro_gazette_attachment_2.bin")
    hwp = hwp_text(raw / "guro_notice_attachment_1.bin")
    pdf_text = pdf.pages[3].extract_text()
    expected = {"site_area_m2": "33,672.80", "building_footprint_m2": "6,820.3287",
                "total_gfa_m2": "147,240.4031", "published_bcr_percent": "20.25",
                "published_far_percent": "269.80", "height_m": "75.25"}
    checks = {key: {"pdf_present": value in pdf_text, "hwp_present": value in hwp}
              for key, value in expected.items()}
    if not all(c["pdf_present"] and c["hwp_present"] for c in checks.values()):
        raise ValueError("independent document table mismatch; manual review required")
    ordinance = unescape(re.sub(r"<[^>]+>", " ", (raw / "ordinance_body.bin").read_text(encoding="utf-8")))
    ordinance = re.sub(r"\s+", " ", ordinance)
    a44 = ordinance[ordinance.index("제44조("):ordinance.index("제45조(")]
    a48 = ordinance[ordinance.index("제48조("):ordinance.index("제49조(")]
    if not all(x in a44 for x in ("제3종일반주거지역: 50퍼센트", "준공업지역: 60퍼센트")):
        raise ValueError("ordinance BCR reference changed")
    if not all(x in a48 for x in ("제3종일반주거지역: 250퍼센트", "준공업지역: 400퍼센트")):
        raise ValueError("ordinance FAR reference changed")
    observed = {k: v.replace(",", "") for k, v in expected.items()}
    observed.update(notice_id="구로구 고시 제2025-134호", notice_date="2025-08-14",
                    far_counted_gfa_m2=None, current_legal_bcr_limit=None, current_legal_far_limit=None,
                    zoning=["제3종일반주거지역", "준공업지역"], parcel_ids=[],
                    source_locator="구보 제2330호 PDF pp.3–4 / 변경인가 HWP §6",
                    crosscheck=checks, bcr_reconciliation=reconcile_bcr("33672.80", "6820.3287", "20.25"),
                    independence_limit="동일 고시의 HWP/PDF 배포형식 대조; 독립 인허가 전문가 정답은 아님",
                    dependencies={x: importlib.metadata.version(x) for x in ("pypdf", "olefile")})
    # Minimal sanitized derivative; no personal names/addresses, no original tables redistributed.
    out = ROOT / "evidence"
    (out / "observations.json").write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "source_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sid, plan = "gocheok4", "2025-134-observed-unreconciled"
    evidence = tuple(Evidence(name, by_id[name]["url"], locator, by_id[name]["sha256"], "2025-08-14",
                              by_id[name]["retrieved_at"], "observed", sid, plan)
                     for name, locator in (("guro_gazette_attachment_2", "PDF pp.3-4, §6"),
                                           ("guro_notice_attachment_1", "HWP §6")))
    data = ScreeningInput(sid, (), "11530", "housing_redevelopment", tuple(observed["zoning"]), plan,
                          "r2-source-observation-1", "2026-11-05",
                          {"legal_site_area_m2": Area(observed["site_area_m2"], "m2", evidence[0].evidence_id, "unreviewed-2025-notice"),
                           "building_footprint_m2": Area(observed["building_footprint_m2"], "m2", evidence[1].evidence_id, "unreviewed-2025-notice"),
                           "far_counted_gfa_m2": Area(None, "m2", evidence[0].evidence_id, "unreviewed-2025-notice")},
                          evidence, "unknown", "unknown")
    fixtures, results = [], []
    for rule_id, numerator in (("SC-03", "building_footprint_m2"), ("SC-04", "far_counted_gfa_m2")):
        rule = RuleDefinition(rule_id, "candidate-20261105", "11530", "housing_redevelopment", sid, (),
                              tuple(observed["zoning"]), plan, observed["notice_id"], "2025-08-14", None,
                              "2026-11-05", None, numerator, "legal_site_area_m2", "unreviewed-2025-notice",
                              tuple(e.evidence_id for e in evidence), (), None, None, "unverified")
        fixtures.append({"rule": asdict(rule), "input": asdict(data), "expected_outcome": "needs_expert",
                         "basis": "복합 용도지역·필지/변경/특례 미확인. 상한값 없음. 인가 계획 수치는 허용 상한이 아님."})
        results.append(asdict(evaluate(rule, data)))
    (ROOT / "fixtures/gocheok4.json").write_text(json.dumps(fixtures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "reports/gocheok4_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return observed


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.raw)
    print(json.dumps(result["bcr_reconciliation"], ensure_ascii=False))

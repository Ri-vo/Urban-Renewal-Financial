"""Bounded official-source probe. No credentials; never treats HTTP 200 as validation."""
import hashlib
import json
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
SOURCES = {
    "guro_notice": "https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=47668",
    "guro_gazette": "https://www.guro.go.kr/www/selectBbsNttView.do?bbsNo=667&key=1795&nttNo=222799",
    "eum_2014": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?mobile_yn=&seq=332359",
    "seoul_summary": "https://cleanup.seoul.go.kr/cafe/mastr-cleanup-bsnsSumry/execute.do?cafeId=530900000056X73&div=sumry&stepSeCode=103",
    "ordinance": "https://www.law.go.kr/LSW/ordinInfoP.do?gubun=KLAW&ordinSeq=2149501",
    "ordinance_body": "https://www.law.go.kr/LSW/ordinInfoR.do?ordinSeq=2149501&chrClsCd=010202&gubun=KLAW",
    "area_article": "https://law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1024899579",
    "national_bcr": "https://law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1032699779",
    "national_far": "https://law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1032870073",
    "special_far": "https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1032029015",
}


def probe(output):
    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    pending = list(SOURCES.items())
    for name, url in pending:
        record = {"id": name, "url": url, "retrieved_at": datetime.now(timezone.utc).isoformat()}
        try:
            with urlopen(Request(quote(url, safe=":/?=&%+"), headers={"User-Agent": "R2-source-review/1.0"}), timeout=18) as response:
                body = response.read(12_000_000)
                record.update(http_status=response.status, content_type=response.headers.get("Content-Type"), bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
            # Save bytes only locally; redistribution not assumed. Manifest and analysis are shareable.
            (output / (name + ".bin")).write_bytes(body)
            if body.startswith(b"%PDF"):
                record["format"] = "pdf"
            elif body.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
                record["format"] = "hwp_ole"
            else:
                record["format"] = "html_or_other"
                text = body.decode("utf-8", errors="replace")
                record["expected_subject_present"] = any(x in text for x in ("고척", "제119조", "도시계획 조례", "제84조", "제85조", "제54조"))
                if name in ("guro_notice", "guro_gazette"):
                    links = re.findall(r'href=[\"\']([^\"\']+)[\"\']', text)
                    attachments = [urljoin(url, unescape(x)) for x in links if "FileDown" in x or "downloadBbsFile" in x]
                    record["attachment_urls"] = attachments
                    for i, link in enumerate(attachments[:3]):
                        pending.append((f"{name}_attachment_{i}", link))
        except Exception as exc:
            record["error"] = type(exc).__name__ + ": " + str(exc)
        manifest.append(record)
        (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True, help="Use a new folder to preserve previous evidence")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists; preserve evidence and choose a new folder")
    for item in probe(args.output):
        print(item["id"], item.get("http_status"), item.get("format"), item.get("error", ""))

"""Extract the dated REB apartment repeat-sales vintages used by Phase 2."""
import argparse
import csv
from datetime import datetime
import hashlib
from pathlib import Path

from openpyxl import load_workbook


RELEASES = {
    3929: ("2026-06-15", "2026-04", 4812, "d75b0abccf6938e1e118e76490b984d676626ba13f05ca31e5efd9c396e145f2"),
    3943: ("2026-07-15", "2026-05", 4849, "a16e4127368a38dcd4dacee3f025b01dd608e86e7fe9b33472840f8e9edb110a"),
    3975: ("2026-09-15", "2026-07", 4942, "49ef825b311e625f0b3c704d6802b859c933c1bf67505211e32bd92ef063e126"),
}
SOURCE = "https://www.reb.or.kr/r-one/portal/bbs/rpt/"
PROVINCES = {
    "서울": "서울특별시", "경기": "경기도", "인천": "인천광역시", "부산": "부산광역시",
    "대구": "대구광역시", "대전": "대전광역시", "울산": "울산광역시", "광주": "광주광역시",
    "세종": "세종특별자치시", "강원": "강원특별자치도", "충북": "충청북도", "충남": "충청남도",
    "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도", "경남": "경상남도",
    "제주": "제주특별자치도",
}


def extract(path, sequence):
    release, last_final, file_id, expected = RELEASES[sequence]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"Unexpected REB workbook digest for {sequence}")
    with path.open("rb") as stream:
        book = load_workbook(stream, read_only=True, data_only=True)
        try:
            rows = iter(book["매매_아파트"].values)
            title, tier1, tier2 = next(rows), next(rows), next(rows)
            columns = {}
            for index, (upper, lower) in enumerate(zip(tier1, tier2, strict=True)):
                short = str(lower or upper or "").split("(")[0].strip()
                if short in PROVINCES:
                    if short in columns:
                        raise ValueError(f"Duplicate province {short} in {sequence}")
                    columns[short] = index
            if len(columns) != 17:
                raise ValueError(f"Missing provinces in {sequence}")
            basis = title[0].split("(")[1].split("=")[0]
            for row in rows:
                if not isinstance(row[0], datetime):
                    continue
                month = row[0].strftime("%Y-%m")
                if not "2025-06" <= month <= last_final:
                    continue  # Later rows are provisional or blank.
                for short, index in columns.items():
                    value = row[index]
                    if isinstance(value, (int, float)) and value > 0:
                        url = f"{SOURCE}downloadAttachFile.do?bbsCd=RPT&seq={sequence}&fileSeq={file_id}"
                        yield (PROVINCES[short], release, month, value, basis, url, expected)
        finally:
            book.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbooks", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with args.output.open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["province", "published", "month", "value", "basis", "source", "sha256"])
        for sequence in RELEASES:
            writer.writerows(extract(args.workbooks / f"sale-benchmark-reb-{sequence}.xlsm", sequence))


if __name__ == "__main__":
    main()

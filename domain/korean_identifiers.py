"""Pure Korean identifier helpers. Candidate keys do not establish identity."""
from dataclasses import dataclass
import re
import unicodedata
from typing import Mapping


@dataclass(frozen=True)
class LotParts:
    locality: str
    mountain: bool
    main: int
    sub: int


@dataclass(frozen=True)
class NameSignal:
    key: str
    rule: str


def canonical_text(raw):
    if not isinstance(raw, str):
        return None
    return " ".join(unicodedata.normalize("NFC", raw).split()) or None


def jurisdiction_key(parts, *, aliases: Mapping[str, str]):
    """Preserve each hierarchy level, including missing levels."""
    result = tuple(aliases.get(value, value) if value else None
                   for value in (canonical_text(part) for part in parts))
    return result if any(result) else None


def legacy_address_normalize(value):
    if not isinstance(value, str):
        return ""
    parts = unicodedata.normalize("NFKC", value).split()
    if parts:
        parts[0] = {"서울": "서울특별시", "서울시": "서울특별시", "경기": "경기도"}.get(parts[0], parts[0])
    return " ".join(parts)


_LOT = re.compile(r"(.+(?:[동읍면리]|[0-9]+가)) (산\s*)?([0-9]{1,4})(?:\s*-\s*([0-9]{1,4}))?(?:번지)?")


def parse_lot(raw):
    match = _LOT.fullmatch(legacy_address_normalize(raw))
    if not match or int(match[3]) == 0:
        return None
    return LotParts(match[1], bool(match[2]), int(match[3]), int(match[4] or 0))


def legacy_lot_address(value):
    lot = parse_lot(value)
    if lot is None:
        return None
    return f"{lot.locality} {'산' if lot.mountain else ''}{lot.main}" + (f"-{lot.sub}" if lot.sub else "")


def validate_pnu(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{10}[12][0-9]{8}", raw) or raw[11:15] == "0000":
        return None
    return raw


def build_pnu(legal_dong, land_type, main, sub):
    if not isinstance(legal_dong, str) or not re.fullmatch(r"[0-9]{10}", legal_dong):
        raise ValueError("independent 10-digit legal dong required")
    if land_type not in ("1", "2") or any(type(n) is not int or not 0 <= n <= 9999 for n in (main, sub)) or main == 0:
        raise ValueError("explicit land type and lot numbers required")
    return legal_dong + land_type + f"{main:04d}{sub:04d}"


def project_type_key(raw, *, labels):
    return labels.get(canonical_text(raw))


def project_name_keys(raw, *, district=None):
    text = canonical_text(raw)
    if text is None:
        return ()
    result = []
    for value in (text, *re.findall(r"\(([^()]*)\)", text)):
        key = re.sub(r"\s+", "", unicodedata.normalize("NFKC", value)).casefold()
        key = re.sub(r"([가-힣])제(?=[0-9])", r"\1", key)
        if key:
            result.append(NameSignal(key, "name" if value == text else "parenthetical_alias"))
            zone = re.search(r"[가-힣]{2,16}[0-9]+[a-z]?구역(?:[0-9]+지구)?(?:[0-9]+단계)?", key)
            if zone:
                result.append(NameSignal(zone.group(), "numbered_zone"))
    return tuple(dict.fromkeys(result))

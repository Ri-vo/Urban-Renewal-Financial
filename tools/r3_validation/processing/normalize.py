"""Pure transforms. No inferred parcel identity or legal conclusions."""
import datetime as dt
import re
import math
from collections import defaultdict
from statistics import median

FIELDS = ['source_code', 'ordinal', 'district', 'site_name', 'lot_address', 'road_address',
          'public_private', 'project_area_type', 'project_type', 'stage', 'existing_households',
          'designation_first', 'designation_latest', 'committee_date', 'association_date',
          'architecture_review', 'implementation_first', 'implementation_latest',
          'disposal_first', 'disposal_latest', 'relocation_start', 'relocation_end',
          'construction_start', 'housing_total', 'housing_sale', 'housing_rental']


def clean(value):
    if value is None or (isinstance(value, str) and value.strip() in {'', '-', '미정'}):
        return None
    if isinstance(value, (dt.datetime, dt.date)):
        return value.date().isoformat() if isinstance(value, dt.datetime) else value.isoformat()
    return value.strip() if isinstance(value, str) else value


def pnu(value):
    """Validate syntax only, NOT existence in official registry."""
    if not isinstance(value, str) or not re.fullmatch(r'\d{19}', value):
        return None
    return value if value[10] in '12' and int(value[11:15]) > 0 else None


def make_pnu(legal_dong, land_type, main, sub):
    if not isinstance(legal_dong, str) or not re.fullmatch(r'\d{10}', legal_dong):
        raise ValueError('independent 10-digit legal dong required')
    if land_type not in ('1', '2') or not all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 9999 for n in (main, sub)) or main == 0:
        raise ValueError('explicit land type and lot numbers required')
    return legal_dong + land_type + f'{main:04d}{sub:04d}'


def parse_workbook(path, reference_date):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    records, audits = [], []
    for sheet in wb:
        if [sheet.cell(1,c).value for c in (1,3,4)] != ['CODE','자치구','구역명']:
            raise ValueError('source header drift; review mapping before parsing')
        rejected = []
        for row_number, values in enumerate(sheet.iter_rows(values_only=True), 1):
            if not any(v is not None for v in values):
                continue
            # March contains a second machine header at row 5; June starts data there.
            if not isinstance(values[0], (int, float)) or isinstance(values[0], bool):
                rejected.append({'row': row_number, 'reason': 'non_numeric_CODE_header_or_note'})
                continue
            if not float(values[0]).is_integer() or len(values) < 26 or not values[2] or not values[3]:
                raise ValueError(f'unexpected source row {row_number}')
            record = {k: clean(v) for k, v in zip(FIELDS, values[:26])}
            record['source_code'] = str(int(record['source_code']))
            record.update(source_id='OA-22856', sheet=sheet.title, source_row=row_number,
                          reference_date=reference_date, pnu=None, geometry=None,
                          raw_values=[v.isoformat() if isinstance(v, (dt.datetime, dt.date)) else v for v in values[:26]], transform_version='r3-v1')
            records.append(record)
        audits.append({'sheet': sheet.title, 'max_row': sheet.max_row, 'max_column': sheet.max_column,
                       'merged_cells': [str(x) for x in sheet.merged_cells.ranges],
                       'excluded_non_data_rows': rejected,
                       'nonempty_extra_columns': sum(v is not None for row in sheet.iter_rows(min_col=27, values_only=True) for v in row) if sheet.max_column > 26 else 0})
    if not records:
        raise ValueError('no project records')
    return records, audits


def left_join_buildings(parcels, buildings):
    """Preserve multiple buildings per PNU and audit duplicate provider PKs."""
    index, seen, duplicates = defaultdict(list), set(), []
    for b in buildings:
        key = (b['source_id'], b['building_pk'])
        if key in seen:
            duplicates.append(key)
            continue
        seen.add(key)
        for parcel_id in set(b.get('pnus', [])):
            if pnu(parcel_id):
                index[parcel_id].append(b)
    return [{'pnu': p['pnu'], 'buildings': index.get(p['pnu'], []),
             'status': 'matched' if index.get(p['pnu']) else 'unmatched'} for p in parcels], duplicates


def spatial_join(parcels, zones, crs):
    """All intersections; caller must provide common projected metre CRS."""
    from pyproj import CRS
    from shapely.geometry import shape
    from shapely.ops import unary_union
    coordinate_system = CRS.from_user_input(crs)
    if not coordinate_system.is_projected or any(a.unit_name != 'metre' for a in coordinate_system.axis_info):
        raise ValueError('projected metre CRS required; transform explicitly before join')
    results = []
    for parcel in parcels:
        if parcel.get('crs') != crs or any(z.get('crs') != crs for z in zones):
            raise ValueError('CRS mismatch')
        g = shape(parcel['geometry'])
        if not g.is_valid or g.is_empty or g.area <= 0 or g.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError('invalid parcel polygon')
        matches, pieces = [], []
        for zone in zones:
            z = shape(zone['geometry'])
            if not z.is_valid or z.is_empty or z.geom_type not in ('Polygon', 'MultiPolygon'):
                raise ValueError('invalid zone polygon')
            intersection = g.intersection(z)
            if intersection.area > 0:
                matches.append({'zone_id': zone['zone_id'], 'area_m2': intersection.area,
                                'parcel_fraction': intersection.area / g.area})
                pieces.append(intersection)
        covered = unary_union(pieces).area if pieces else 0
        results.append({'pnu': parcel['pnu'], 'zones': matches, 'area_m2': g.area,
                        'uncovered_fraction': 1 - covered / g.area,
                        'overlap_fraction': (sum(p.area for p in pieces) - covered) / g.area})
    return results


def aggregate_market(items, region, period):
    amounts, cancelled, invalid = [], 0, 0
    for item in items:
        if item.get('cdealType', '').strip() or item.get('cdealDay', '').strip():
            cancelled += 1
            continue
        try:
            date = dt.date(int(item['dealYear']), int(item['dealMonth']), int(item['dealDay']))
            amount = int(item['dealAmount'].replace(',', '').strip()) * 10000
            area = float(item['excluUseAr'])
            if date.strftime('%Y%m') != period or item.get('sggCd') != region or amount <= 0 or not math.isfinite(area) or area <= 0:
                raise ValueError('scope or units')
            amounts.append(amount)
        except (KeyError, ValueError, TypeError):
            invalid += 1
    return {'spatial_unit': 'district', 'region': region, 'period': period,
            'retrieved_count': len(items), 'valid_count': len(amounts), 'cancelled_count': cancelled,
            'invalid_count': invalid, 'median_amount_krw': median(amounts) if amounts else None,
            'population_coverage': None, 'note': 'retrieved records only; not site/new-sale price'}


def normalize_buildings(items, evidence):
    """Source-backed PNU derivation is distinct from independent PNU/site validation."""
    result=[]
    for item in items:
        values={k:clean(v) for k,v in item.items()}
        derived=None
        try:
            land_type={'0':'1','1':'2'}[values['platGbCd']]
            derived=make_pnu(values['sigunguCd']+values['bjdongCd'],land_type,int(values['bun']),int(values['ji']))
        except (ValueError,TypeError,KeyError):
            pass
        areas={}
        for source,canonical in [('platArea','site_area_m2'),('archArea','building_area_m2'),('totArea','gross_floor_area_m2')]:
            try:
                number=float(values[source])
                areas[canonical]=number if math.isfinite(number) and number>=0 else None
            except (ValueError,TypeError,KeyError):
                areas[canonical]=None
        result.append({'source_id':'15134735','building_pk':values.get('mgmBldrgstPk'),
                       'address':values.get('platPlc'),'road_address':values.get('newPlatPlc'),
                       'main_use':values.get('mainPurpsCdNm'),'building_name':values.get('bldNm'),
                       'register_type':values.get('regstrKindCd'),'main_attached_type':values.get('mainAtchGbCd'),
                       'additional_lot_count':values.get('bylotCnt'),
                       'pnu':derived,'pnu_status':'derived' if derived else 'unknown',
                       'independent_pnu_match':None,'site_membership':'not_verified',
                       'geometry':None,**areas,'source_record_created_date':values.get('crtnDay'),
                       'source_reference_date':None,'retrieved_at':evidence['retrieved_at'],
                       'source_url':evidence['endpoint'],'source_sha256':evidence['response_sha256'],
                       'transform':'r3-building-v1: trim/null; finite nonnegative m2; provider lot components to PNU',
                       'raw_values':item})
    return result

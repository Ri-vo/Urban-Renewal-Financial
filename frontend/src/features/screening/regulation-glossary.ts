// Plain-language explanations, not project-specific legal determinations.
const layers: Record<string, string> = {
  LT_C_UQ111: '토지의 이용 목적과 건축물의 용도·밀도 등을 정하는 지역 구분입니다.',
  LT_C_UQ121: '도시 경관을 보호하거나 개선하기 위해 건축물의 형태·높이 등을 관리하는 지구입니다.',
  LT_C_UQ123: '건축물의 높이 등을 관리하기 위해 지정하는 지구입니다.',
  LT_C_UPISUQ161: '특정 구역의 토지이용과 건축물 배치·규모 등을 구체적으로 정하는 계획입니다. 세부 기준은 해당 계획 원문을 확인해야 합니다.',
};
const zoning: Record<string, string> = {
  도시지역: '인구와 산업 활동이 집중되거나 집중될 것으로 예상되어 체계적인 개발과 관리가 필요한 지역입니다.',
  주거지역: '주거환경을 보호하고 주택을 공급하기 위한 지역입니다.',
  전용주거지역: '양호한 주거환경을 우선 보호하는 주거지역입니다.',
  일반주거지역: '일상적인 주거생활에 적합한 환경을 조성하는 지역입니다.',
  상업지역: '상업 및 업무 활동을 중심으로 이용하는 지역입니다.',
  공업지역: '공업 활동에 필요한 토지 이용을 관리하는 지역입니다.',
  녹지지역: '자연환경과 녹지 공간을 보전하고 도시의 확산을 관리하는 지역입니다.',
  관리지역: '도시지역에 준하는 관리가 필요하거나 농림·자연환경 보전을 위해 관리하는 지역입니다.',
  보전관리지역: '자연환경과 산림 등을 보호하기 위해 보전 중심으로 관리하는 지역입니다.',
  생산관리지역: '농업·임업·어업 생산을 유지하기 위해 관리하는 지역입니다.',
  계획관리지역: '계획적인 개발과 관리를 통해 제한적으로 도시적 이용을 수용하는 지역입니다.',
  농림지역: '농업과 임업의 진흥 및 산림 보전을 위한 지역입니다.',
  자연환경보전지역: '자연환경, 생태계, 수자원 및 경관 등을 보전하는 지역입니다.',
  제1종전용주거지역: '단독주택 중심의 양호한 주거환경을 보호하는 지역입니다.',
  제2종전용주거지역: '공동주택 중심의 양호한 주거환경을 보호하는 지역입니다.',
  제1종일반주거지역: '저층 주택을 중심으로 주거환경을 조성하는 지역입니다.',
  제2종일반주거지역: '중층 주택을 중심으로 주거환경을 조성하는 지역입니다.',
  제3종일반주거지역: '중고층 주택을 중심으로 주거환경을 조성하는 지역입니다.',
  준주거지역: '주거 기능을 중심으로 일부 상업·업무 기능을 함께 수용하는 지역입니다.',
  중심상업지역: '도심의 상업·업무 기능을 중심으로 이용하는 지역입니다.',
  일반상업지역: '일반적인 상업·업무 기능을 중심으로 이용하는 지역입니다.',
  근린상업지역: '주변 주민의 일상적인 상업·서비스 수요를 위한 지역입니다.',
  유통상업지역: '유통 기능을 중심으로 이용하는 지역입니다.',
  전용공업지역: '공업 기능을 중심으로 이용하는 지역입니다.',
  일반공업지역: '일반적인 공업 활동을 위한 지역입니다.',
  준공업지역: '공업 기능을 중심으로 주거·상업 등 다른 기능도 함께 수용하는 지역입니다.',
  보전녹지지역: '자연환경과 녹지를 보전하기 위한 지역입니다.',
  생산녹지지역: '농업 생산 등을 유지하면서 개발을 제한하는 지역입니다.',
  자연녹지지역: '녹지 공간을 보전하면서 제한적으로 개발을 허용하는 지역입니다.',
};
// National categories and legacy/local names seen in planning data.
// General definitions follow the National Land Planning and Utilization Act
// and Enforcement Decree arts. 30–31; no local numeric limits are inferred.
const landscape: Record<string, string> = {
  경관지구: layers.LT_C_UQ121,
  자연경관지구: '산지·구릉지 등 자연경관을 보호하거나 유지하기 위한 지구입니다.',
  시가지경관지구: '주거지와 중심지 등 시가지의 경관을 보호하거나 조성하기 위한 지구입니다.',
  특화경관지구: '수변이나 문화적 가치가 있는 장소 등 특별한 경관을 보호하거나 조성하기 위한 지구입니다.',
  수변경관지구: '하천·호수 등 수변 경관의 보호와 관리를 위한 지구 명칭입니다.',
  역사문화경관지구: '역사·문화 자원 주변의 경관을 보호하고 관리하기 위한 지구 명칭입니다.',
  조망권경관지구: '주요 경관의 조망을 보호하기 위한 지구 명칭입니다.',
  미관지구: '건축물과 가로의 미관을 관리하기 위해 사용된 종전 용도지구 명칭입니다.',
};
const height: Record<string, string> = {
  고도지구: layers.LT_C_UQ123,
  최고고도지구: '건축물 높이의 상한을 관리하기 위해 사용되는 지구 명칭입니다.',
  최저고도지구: '건축물 높이의 하한을 정하기 위해 사용된 종전 지구 명칭입니다.',
};
function ownDescription(entries: Record<string, string>, label: string): string | undefined {
  return Object.hasOwn(entries, label) ? entries[label] : undefined;
}
export function regulationLayerDescription(key: string) {
  return ownDescription(layers, key);
}
export function regulationMatchDescription(key: string, label: string) {
  const normalized = label.normalize('NFKC').replace(/\s+/g, '');
  const general = regulationLayerDescription(key);
  if (!general || !normalized) return undefined;
  if (key === 'LT_C_UQ111') {
    return ownDescription(zoning, normalized) ??
      '용도지역 조회 자료에 기록된 명칭입니다. 세부 지역 분류와 허용 용도는 지정 자료에서 확인해야 합니다.';
  }
  if (key === 'LT_C_UQ121') {
    return ownDescription(landscape, normalized) ??
      ownDescription(landscape, normalized.replace(/^제\d+종/, '')) ??
      '경관지구 조회 자료에 기록된 명칭입니다. 보호 대상 경관과 건축물 관리 기준은 해당 지정 자료에서 확인해야 합니다.';
  }
  if (key === 'LT_C_UQ123') {
    return ownDescription(height, normalized) ??
      '고도지구 조회 자료에 기록된 명칭입니다. 높이 기준과 적용 범위는 해당 지정 자료에서 확인해야 합니다.';
  }
  if (key === 'LT_C_UPISUQ161') return general;
  return undefined;
}

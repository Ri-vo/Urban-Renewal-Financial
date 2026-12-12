export const STAGE_GROUPS = [
  { id: 'before_designation', label: '예정·사전 단계' },
  { id: 'zone_designated', label: '정비구역 단계' },
  { id: 'committee', label: '추진위원회 단계' },
  { id: 'association', label: '조합설립 단계' },
  { id: 'trustee_or_public', label: '신탁·공공시행 단계' },
  { id: 'project_approval', label: '사업시행 단계' },
  { id: 'management_disposal', label: '관리처분·이주 단계' },
  { id: 'under_construction', label: '착공·시공 단계' },
  { id: 'completed', label: '준공·완료 단계' },
  { id: 'other', label: '기타·미확인' },
] as const;

export type StageGroupId = (typeof STAGE_GROUPS)[number]['id'];

const STAGE_GROUP_LABEL_BY_ID: Record<StageGroupId, string> = Object.fromEntries(
  STAGE_GROUPS.map(group => [group.id, group.label]),
) as Record<StageGroupId, string>;

const MISSING_TOKENS = new Set(['', '-', '미정', '미상', '해당없음', '없음', 'n/a', 'N/A', 'null']);

/**
 * 원천 추진단계 문자열을 시공사 수주 기회 관점의 생애주기 범주로 분류한다.
 * 필터링 그룹핑 전용이며, 개별 사업지의 법적 원천 단계 원문은 상세 화면에서 그대로 보존한다.
 */
export function compactStageLabel(value: string) {
  return value.trim().replace(/^\d+\s*[).:\-]?\s*/, '').replace(/\s+/g, '');
}

export function normalizeStageGroup(value: string | null | undefined): StageGroupId {
  const raw = (value ?? '').trim();
  if (MISSING_TOKENS.has(raw)) return 'other';
  const compact = compactStageLabel(raw);
  if (!compact || MISSING_TOKENS.has(compact)) return 'other';
  if (['해제', '취소', '중단', '실효'].some(token => compact.includes(token))) return 'other';
  if (['준공', '사용승인', '이전고시', '조합해산', '해산', '청산', '사업완료', '입주완료'].some(token => compact.includes(token))) {
    return 'completed';
  }
  if (['착공', '공사중', '시공중'].some(token => compact.includes(token))) return 'under_construction';
  if (['관리처분', '이주', '철거'].some(token => compact.includes(token))) return 'management_disposal';
  if (['사업시행자', '시행자지정', '신탁', '사업대행', '공공시행', '지정개발자'].some(token => compact.includes(token))) {
    return 'trustee_or_public';
  }
  if (['사업시행', '건축심의', '통합심의'].some(token => compact.includes(token))) return 'project_approval';
  if (['조합설립', '조합인가', '창립총회'].some(token => compact.includes(token))) return 'association';
  if (compact.includes('추진위')) return 'committee';
  if (['정비구역', '촉진구역', '촉진지구', '구역지정', '정비계획결정', '지구지정'].some(token => compact.includes(token))) {
    return 'zone_designated';
  }
  if (['예정구역', '후보지', '안전진단', '정비계획입안', '정비계획수립', '사전검토', '신속통합', '모아타운'].some(token => compact.includes(token))) {
    return 'before_designation';
  }
  return 'other';
}

export function stageGroupLabel(id: StageGroupId): string {
  return STAGE_GROUP_LABEL_BY_ID[id];
}

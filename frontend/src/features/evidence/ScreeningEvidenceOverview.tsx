import { groupedDecimal } from '../finance/money-format';
import { riskChange } from '../risk/risk-input';
import type { projectEvidence } from './evidence-reader';

export type NoticeEvidence = NonNullable<Extract<ReturnType<typeof projectEvidence>, { state: 'available' }>['notices']>;

export const publishedRows = [
  ['site_area_m2', '대지면적', '㎡'],
  ['building_footprint_m2', '건축면적', '㎡'],
  ['gross_floor_area_m2', '총연면적', '㎡'],
  ['building_coverage_ratio_pct', '건폐율', '%'],
  ['floor_area_ratio_pct', '용적률', '%'],
] as const;

const scaleRows = publishedRows.filter(([key]) =>
  key === 'site_area_m2' || key === 'gross_floor_area_m2' || key === 'floor_area_ratio_pct');
const financeChecks = [
  ['사업비', '건축면적·총연면적과 공사비 입력값 대조'],
  ['분양수익', '일반분양 물량과 분양면적 별도 확인'],
  ['PF·금융비용', '사업 일정·자금 집행 계획·금융 약정 확인'],
] as const;
const priorities = [
  ['변경 원문 및 효력일', '후속 고시 원문과 적용 시점 확인'],
  ['법정 대지·필지 범위', '사업에 적용되는 대지와 필지 연결 근거 확인'],
  ['법적 적용 근거', '법적 정의·판본·예외와 독립 검토 근거 확인'],
] as const;

function displayNumber(raw: string | null, unit: string, signed = false) {
  if (raw == null) return '미확인';
  const [whole, fraction = ''] = raw.replace(/^-/, '').split('.');
  const thousandths = BigInt(whole + fraction.padEnd(3, '0').slice(0, 3));
  const hundredths = (thousandths + 5n) / 10n;
  const sign = raw.startsWith('-') ? '−' : signed ? '+' : '';
  if (signed && hundredths === 0n) return `${sign === '−' ? '감소' : '증가'} 0.01${unit} 미만`;
  return `${sign}${groupedDecimal(String(hundredths / 100n))}.${String(hundredths % 100n).padStart(2, '0')}${unit}`;
}

export function ScreeningEvidenceOverview({ evidence }: { evidence: NoticeEvidence | null }) {
  const editions = evidence?.history?.notices.length ? evidence.history.notices : evidence?.notices ?? [];
  const [latest, previous] = editions.filter(notice => publishedRows.some(([key]) => notice.observations[key] !== null))
    .sort((a, b) => b.publication_date.localeCompare(a.publication_date));
  const changes = latest && previous ? publishedRows.flatMap(([key, label, unit]) => {
    const before = previous.observations[key];
    const after = latest.observations[key];
    if (before === null || after === null) return [];
    const delta = riskChange(before, after);
    return delta === null ? [] : [{ key, label, unit, before, after, delta }];
  }) : [];
  const changed = changes.filter(row => row.delta !== '0');
  const unchanged = changes.filter(row => row.delta === '0');
  const change = evidence?.change_record;

  return <div className="cv-evidence-finance-overview">
    <section className="cv-panel cv-evidence-finance-status" aria-label="현재 적용 판본">
      <div><strong>현재 적용 판본 미확정</strong>
        {latest && <span>최근 수치 공개 고시 <time dateTime={latest.publication_date}>{latest.publication_date}</time></span>}
      </div>
      {change ? <p><time dateTime={change.record_date}>{change.record_date}</time> 후속 변경 기록 확인
        <span> · 변경 내용, 효력일, 현재 공개 여부 미확인</span></p>
        : <p>연결된 공개 고시의 수치와 후속 변경 기록을 확인할 수 없습니다.</p>}
    </section>

    <section aria-label="공개 고시의 주요 사업 지표">
      <dl className="cv-evidence-finance-grid">
        {scaleRows.map(([key, label, unit]) => <div className="cv-panel" key={key}>
          <dt>{label}</dt><dd>{displayNumber(latest?.observations[key] ?? null, unit)}</dd>
        </div>)}
      </dl>
      {latest && <p className="cv-evidence-finance-note">{latest.number} 공개 수치 · 참고용, 현재 적용값 미확정</p>}
    </section>

    <div className="cv-evidence-finance-split">
      <section className="cv-panel cv-evidence-finance-section">
        <h3>주요 변경 사항</h3>
        {latest && previous && changes.length > 0 ? <>
          {changed.length > 0 && <table aria-label="공개 고시 주요 변경 사항">
            <thead><tr><th scope="col">항목</th><th scope="col">{previous.publication_date}</th>
              <th scope="col">{latest.publication_date}</th><th scope="col">변경량</th></tr></thead>
            <tbody>{changed.map(row => <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td>{displayNumber(row.before, row.unit)}</td><td>{displayNumber(row.after, row.unit)}</td>
              <td><strong>{displayNumber(row.delta, row.unit === '%' ? '%p' : row.unit, true)}</strong></td>
            </tr>)}</tbody>
          </table>}
          {unchanged.length > 0 && <p className="cv-evidence-finance-note">{unchanged.map(row => row.label).join('·')} 변동 없음</p>}
          {changes.length < publishedRows.length && <p className="cv-evidence-finance-note">일부 항목은 두 판본에서 대조할 수 있는 값이 없습니다.</p>}
        </> : <p>비교할 수 있는 공개 고시 수치가 없습니다.</p>}
      </section>
      <section className="cv-panel cv-evidence-finance-section">
        <h3>금융 분석 검토</h3>
        <dl className="cv-evidence-finance-checks">
          {financeChecks.map(([label, detail]) => <div key={label}><dt>{label}</dt><dd>{detail}</dd></div>)}
        </dl>
      </section>
    </div>

    <section className="cv-evidence-finance-priorities">
      <h3>우선 확인</h3>
      <ul className="cv-evidence-finance-grid">{priorities.map(([label, detail]) =>
        <li className="cv-panel" key={label}><strong>{label}</strong><span>{detail}</span></li>)}</ul>
    </section>
  </div>;
}

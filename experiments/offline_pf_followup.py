"""Recalculate selected PF follow-ups from the supplied source copy, without acquisition."""
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'r10-b1')]
from offline_source import DATA, read_csv, read_source  # noqa: E402
from doc_text import to_lines  # noqa: E402


class Evidence:
    def __init__(self, data):
        self.data = data
        self.used = {}
        self._sources = {}

    def line(self, folder, member, number):
        key = (folder, member)
        if key not in self._sources:
            body, path = read_source(self.data / folder, member)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self._sources[key] = (body.splitlines() if member.endswith('.txt') else to_lines(body), digest)
        rows, digest = self._sources[key]
        if not 0 < number <= len(rows):
            raise ValueError(f'No such line: {folder}/{member}#L{number}')
        self.used[f'{folder}/{member}#L{number}'] = digest
        return rows[number - 1]


def captures(line, pattern):
    match, *others = list(re.finditer(pattern, line)) or [None]
    if match is None or others:
        raise ValueError(f'Expected exactly one match: {pattern!r} in {line[:100]!r}')
    return match.groups()


def integer(text):
    return int(text.replace(',', ''))


def b1_followup(source):
    folder = 'r10b1_raw'
    conversion = {}
    for key, receipt, number, before, after in [
        ('부발', '20240814003883', 1904, ('20240516001454', 1594), ('20240814003883', 1889)),
        ('합정', '20241114002216', 1655, ('20240814003883', 1880), ('20241114002216', 1650)),
    ]:
        amount, year, month, day = captures(source.line(folder, receipt + '.xml', number),
            r'전기말 대출잔액 ([\d,]+)천원은 브릿지론 대출잔액으로 (\d{4})년 (\d{1,2})월 (\d{1,2})일 본PF로 전환')
        converted = integer(amount)
        prev, cur = [source.line(folder, doc + '.xml', line).split(' | ') for doc, line in (before, after)]
        if prev[3] != '브릿지론' or cur[3] != '본PF' or prev[9] != cur[9]:
            raise ValueError(f'Unexpected borrower or facility at {before} / {after}')
        conversion[key] = {'converted_krw_thousand': converted,
                           'conversion_date': f'{year}-{int(month):02}-{int(day):02}',
                           'latest_bridge_minus_converted_krw_thousand': integer(prev[10]) - converted,
                           'first_pf_minus_converted_krw_thousand': integer(cur[10]) - converted,
                           'drawdown': None, 'repayment_date': None, 'conservation': 'not_measured'}
    rollover = []
    for receipt, number in [('20251113000401', 2884), ('20251113000401', 2830), ('20260316001192', 4170)]:
        value, period = captures(source.line(folder, receipt + '.xml', number),
                                 r'중앙홀딩스 \| X \| SPC \| ([\d,]+) \| (\d\d\.\d\d~\d\d\.\d\d)')
        rollover.append({'reported_krw_million': integer(value), 'reported_period': period})
    return {'conversions': conversion, 'cheonan_rollover_snapshots': rollover,
            'cheonan_conversion': None, 'cheonan_repayment': None, 'cheonan_event_date': None}


def b2_followup(source):
    folder = 'r10b2_raw'
    notices = (
        ('20210528800398', 14, None, None, None),
        ('20220516800527', 14, None, None, None),
        ('20230522800223', 15, 25, r'일부\(([\d,]+)백만원\) 상환', 10**6),
        ('20240517800213', 15, 25, r'일부\(([\d,]+)백만원\) 상환', 10**6),
        ('20240604800238', 14, 24, r'([\d,]+)억원을 추가 상환', 10**8),
        ('20250514800354', 16, 26, r'일부\((\d+)\.(\d)억\) 상환', 10**7),
        ('20260507800246', 4, 14, r'일부\((\d+)\.(\d)억원\) 상환', 10**7),
    )
    chain = []
    for receipt, balance_line, repaid_line, pattern, scale in notices:
        member = receipt + '.xml'
        amount, = captures(source.line(folder, member, balance_line), r'차입금액\(원\) \| ([\d,]+)$')
        balance = integer(amount)
        repaid = residual = None
        if repaid_line is not None:
            parts = captures(source.line(folder, member, repaid_line), pattern)
            repaid = integer(''.join(parts)) * scale
            residual = chain[-1]['balance_krw'] - repaid - balance
        chain.append({'receipt': receipt, 'balance_krw': balance, 'repaid_krw': repaid, 'residual_krw': residual})
    return {'dongin_chain': chain, 'interest_and_fees_paid': None, 'cash_conservation': 'not_measured'}


def taeyoung_followup(source):
    folder, notice = 'r10c34_raw', '20250217001661.xml'
    year, month, day = captures(source.line(folder, notice, 22),
                               r'^3\. 관리기간 \| .+ ~ (\d{4})년 (\d{2})월 (\d{2})일$')
    member = '20261116001348.xml'
    for line in (7999, 8012):
        if (source.line(folder, member, line) != '(단위: 백만원)'
                or not source.line(folder, member, line + 1).endswith('대출잔액 | 대출기간 | 만기일 | 유형 | 책임준공약정금액')
                or source.line(folder, member, line + 2) != '명칭 | 특수관계자여부 | 당분기 | 전기'):
            raise ValueError(f'Unexpected Taeyoung PF table headers at {member}#L{line}')
    snapshots = []
    for line, borrower in ((8003, '송정역지역주택조합'), (8020, '지엠파크'),
                           (8021, '지엠파크'), (8022, '네오벨류')):
        cells = source.line(folder, member, line).split(' | ')
        if len(cells) != 16 or not cells[7].startswith(borrower):
            raise ValueError(f'Unexpected Taeyoung PF row at {member}#L{line}')
        snapshots.append({'line': line, 'borrower': cells[7], 'facility_type': cells[2],
                          'guarantee_limit_krw_million': integer(cells[4]),
                          'guarantee_krw_million': integer(cells[6]),
                          'current_balance_krw_million': integer(cells[10]),
                          'printed_maturity': cells[13], 'instrument': cells[14]})
    songjeong = snapshots[0]
    expected_limit, remainder = divmod(songjeong['guarantee_krw_million'] * 12, 10)
    if remainder:
        raise ValueError('Fractional million KRW: no rounding convention supplied')
    return {'management_period_end': f'{year}-{month}-{day}', 'facility_snapshots': snapshots,
            'songjeong_guarantee_limit_residual_krw_million':
                songjeong['guarantee_limit_krw_million'] - expected_limit,
            'gmpark_bridge_to_pf': None}


def c_followup(source):
    folder, do = 'r10c_raw', '20260408001333_00760.xml'
    current = []
    for line, label in ((305, 'A'), (306, 'B')):
        cells = source.line(folder, do, line).split(' | ')
        captures(cells[1], rf'\(Tranche ({label})\)$')
        current.append({'lender': cells[0], 'tranche': label, 'rate_text': cells[2],
                        'balance_krw': integer(cells[3])})
    case = '20261029000433.xml'
    commitments = [integer(captures(source.line('r10b2_raw', case, i).split(' | ')[2], r'^([\d,]+)백만원$')[0])
                   for i in (2600, 2601)]
    rate, = captures(source.line('r10b2_raw', case, 2609), r'A-1 대출금 - 이자율: 연 (\d+\.\d)%')
    first_year_interest = sum(commitments) * Fraction(rate) * 10_000  # millions × percent → KRW
    if first_year_interest.denominator != 1:
        raise ValueError('Fractional KRW: no rounding convention supplied')
    borrower_caveat = source.line(folder, '20260409002263_00760.xml', 262)
    amount, = captures(borrower_caveat, r'대우건설이 부담하는 구상금채무를 위하여 ([\d,]+)천원')
    rank_in_table, = captures(source.line(folder, '20260409002263_00760.xml', 271), r'^(\d)순위')
    rank_in_note, = captures(borrower_caveat, r'하는 제(\d)순위 근질권설정')
    captures(source.line(folder, do, 327), r'자금보충의무 및 조건부 채무인수')
    c4 = []
    for receipt in ('20230306800845', '20230320801125', '20230320801149', '20230330802013'):
        debtor = source.line('r10a_raw', receipt + '.lines.txt', 61).split('\t', 1)[1]
        c4.append({'receipt': receipt, 'debtor': debtor})
    header = source.line('r10b1_raw', '20250321001971.xml', 3779)
    for line, phase in [(3781, '1'), (3782, '3')]:
        captures(source.line('r10b1_raw', '20250321001971.xml', line), rf'양지7지구{phase}단지 지역주택조합')
    if '이자율' in header or '금리' in header:
        raise ValueError('Yangji 7 source row now has a rate header; reassess scope')
    return {
        'c1': {'hapjeong_lenders': current, 'borrower_waterfall': None, 'repayment_checks': 'not_measured'},
        'c2': {'esc_a1_one_year_interest_krw': int(first_year_interest),
               'esc_day_count': None, 'yangji7_rate_in_sample': None},
        'c3': {'jayang_daeu_claim_cap_krw_thousand': integer(amount), 'rank_note': int(rank_in_note),
               'rank_separate_table': int(rank_in_table), 'legal_effect': 'needs_expert'},
        'c4': {'dunchon_candidate_notice_debtors': c4, 'dunchon_long_term_refinancing': None,
               'seibro_rounds': 'not_measured', 'taeyoung': taeyoung_followup(source)},
    }


def r15_followup(source):
    h1 = '20260813001577.lines.txt'
    def h1_value(number):
        ordinal, value = source.line('r10a_raw', h1, number).split('\t', 1)
        if integer(ordinal) != number:
            raise ValueError(f'Numbered extract locator does not match {h1}#L{number}')
        return value

    if (h1_value(26454), h1_value(26459), h1_value(26460)) != ('대출잔액', '당반기말', '전기말'):
        raise ValueError('H1 period or balance header does not match')
    if '빌더스개발원' not in h1_value(26470) or '우정동' not in h1_value(26487):
        raise ValueError('H1 balance belongs to an unexpected borrower')
    for row, pattern in ((172, '평가기준 2개 이상'), (207, '60% 미만'), (212, '여신만기 3회 연장'),
                         (224, '50% 미만'), (228, '여신만기 4회 이상 연장')):
        captures(source.line('r15_raw', 'fsc_82272_att6_pf_eval_criteria.pdf.lines.txt', row),
                 r'^' + str(row) + r'\tp6\t.*' + pattern)
    return {'bubal_2026_h1_outstanding_krw_thousand': integer(h1_value(26471)),
            'ujeong_2026_h1_outstanding_krw_thousand': integer(h1_value(26488)),
            'bubal_2026_q3_borrower_outstanding': None, 'ujeong_old_loan_extinguished': None,
            'ltv': None, 'ltc': None, 'dscr': None, 'supervisory_example_only': True}


def report(data=DATA):
    source = Evidence(data)
    result = {'r10-b1': b1_followup(source), 'r10-b2': b2_followup(source),
              **c_followup(source), 'r15': r15_followup(source)}
    for module in ('r10-b', 'r10-b1', 'r10-b2', 'r10-c', 'r10-c1', 'r10-c2', 'r10-c3', 'r10-c4', 'r15'):
        result.setdefault('open_gaps', {})[module] = [
            row for row in read_csv(HERE / module / 'coverage_gap.csv')
            if row['status'] not in {'observed', 'observed_zero', 'derived', 'recorded', 'not_event'}
        ]
    return {**result, 'evidence_sha256': source.used}


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))

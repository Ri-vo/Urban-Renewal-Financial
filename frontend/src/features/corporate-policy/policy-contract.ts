import { z } from 'zod';
import { riskBaselineSchema } from '../risk/risk-contract';

const id = z.string().regex(/^[a-f0-9]{32}$/);
const bound = z.object({ value: z.string().max(34), inclusive: z.boolean() }).strict();
const integer = /^-?(0|[1-9][0-9]{0,15})$/;
const ratio = /^-?(0|[1-9][0-9]{0,15})\/[1-9][0-9]{0,15}$/;
function parts(value: string): [bigint, bigint] { const [n, d] = value.split('/'); return [BigInt(n), BigInt(d ?? '1')]; }
const ratioMetrics = new Set(['construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio']);
export const conditionSchema = z.object({ id, metric: z.enum(['revenue', 'cost_before_finance', 'scoped_margin_before_finance', 'scoped_margin_after_finance', 'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio', 'additional_funding_required', 'remaining_funds', 'finance_cost', 'pre_financing_max_cash_shortfall', 'closing_cash', 'maximum_cash_deficit', 'duration']),
  unit: z.enum(['KRW', 'month', 'ratio']), scope: z.literal('project'), required: z.boolean(), applicable: z.boolean().optional(), lower: bound.optional(), upper: bound.optional() }).strict()
  .refine(c => !!c.lower || !!c.upper, '조건이 필요합니다')
  .refine(c => [c.lower, c.upper].every(b => !b || (ratioMetrics.has(c.metric) ? ratio : integer).test(b.value)), '기준값을 확인하세요')
  .refine(c => { if (!c.lower || !c.upper) return true; const pattern = ratioMetrics.has(c.metric) ? ratio : integer;
    if (!pattern.test(c.lower.value) || !pattern.test(c.upper.value)) return true;
    const [a,b] = parts(c.lower.value), [x,y] = parts(c.upper.value); return a*y <= x*b; }, '범위를 확인하세요')
  .refine(c => c.unit === (c.metric === 'duration' ? 'month' : ratioMetrics.has(c.metric) ? 'ratio' : 'KRW'), '단위를 확인하세요');
const versionSchema = z.object({ version: z.number().int().min(1).max(10000), name: z.string().trim().min(1).max(100),
  perspective: z.enum(['contractor', 'developer', 'unspecified']).default('unspecified'), origin: z.enum(['user_defined', 'illustrative']).default('user_defined'),
  conditions: z.array(conditionSchema).min(1).max(100) }).strict();
export const profileSchema = z.object({ contract: z.literal('p35-profile-1'), id, versions: z.array(versionSchema).min(1).max(100) }).strict()
  .refine(p => p.versions.every((v, i) => v.version === i + 1 && new Set(v.conditions.map(c => c.id)).size === v.conditions.length), '판본 순서 또는 조건 식별자가 잘못되었습니다');
export type Profile = z.infer<typeof profileSchema>;
export type PolicyCondition = z.infer<typeof conditionSchema>;
export const disclosureSchema = z.object({ profile_id: id, version: z.number().int().min(1), name: z.string().min(1).max(100),
  perspective: z.enum(['contractor', 'developer', 'unspecified']), origin: z.enum(['user_defined', 'illustrative']),
  conditions: z.array(conditionSchema).min(1).max(100) }).strict();
export type PolicyDisclosure = z.infer<typeof disclosureSchema>;
const resultSchema = z.object({ id: z.string(), metric: z.string(), required: z.boolean(), scope: z.string(), applicable: z.boolean(), unit: z.string(),
  lower: bound.nullable(), upper: bound.nullable(), actual: z.string().nullable(),
  status: z.enum(['met', 'not_met', 'unknown', 'not_applicable']), reason: z.string().nullable(),
  gaps: z.record(z.string(), z.string()).nullable(), evidence: z.record(z.string(), z.unknown()).optional() }).passthrough();
export const evaluationSchema = z.object({ contract: z.literal('p35-evaluation-2'), baseline: riskBaselineSchema,
  profile_id: id, version: z.number().int(), conditions: z.array(resultSchema) });
export type Evaluation = z.infer<typeof evaluationSchema>;
export function evaluationMatches(result: Evaluation, sessionId: string, event: number, profileId: string | null, version: number) {
  return result.baseline.session_id === sessionId && result.baseline.event_version === event &&
    result.profile_id === profileId && result.version === version;
}
export const newId = () => crypto.randomUUID().replaceAll('-', '');
export function newProfile(origin: 'user_defined' | 'illustrative' = 'user_defined'): Profile {
  return { contract: 'p35-profile-1', id: newId(), versions: [{ version: 1, name: origin === 'illustrative' ? '가상 예시 기준' : '새 심사 기준', perspective: 'developer', origin, conditions: [
    { id: newId(), metric: 'closing_cash', unit: 'KRW', scope: 'project', required: true, lower: { value: '0', inclusive: true } },
  ] }] };
}
export function cloneProfile(profile: Profile): Profile {
  const last = profile.versions[profile.versions.length - 1];
  return { contract: 'p35-profile-1', id: newId(), versions: [{ ...structuredClone(last), version: 1,
    name: last.name.slice(0, 97) + ' 사본', conditions: last.conditions.map(c => ({ ...structuredClone(c), id: newId() })) }] };
}
export function importProfile(text: string): Profile {
  if (text.length > 200_000) throw new Error('파일 크기 제한을 초과했습니다.');
  return profileSchema.parse(JSON.parse(text));
}
export function restoreProfiles(storage: Pick<Storage, 'getItem'>, key: string): Profile[] {
  const value: unknown = JSON.parse(storage.getItem('p35:' + key) ?? '[]');
  if (!Array.isArray(value) || value.length > 30) throw new Error('invalid_profile_storage');
  const profiles = value.map(p => profileSchema.parse(p));
  if (new Set(profiles.map(p => p.id)).size !== profiles.length) throw new Error('duplicate_profile_id');
  return profiles;
}
export function readProfileVersion(storage: Pick<Storage, 'getItem'>, key: string, profile: Profile | undefined): number {
  if (!profile) return 1;
  let stored = 0;
  try { stored = Number(storage.getItem('p35:' + key + ':version:' + profile.id)); } catch { /* optional */ }
  return profile.versions.some(v => v.version === stored) ? stored : profile.versions[profile.versions.length - 1].version;
}
export function reverseTargets(condition: PolicyCondition, result: Evaluation['conditions'][number]) {
  if (result.status !== 'not_met' || !result.gaps || !['scoped_margin_before_finance', 'scoped_margin_after_finance', 'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio', 'additional_funding_required', 'remaining_funds', 'closing_cash', 'maximum_cash_deficit'].includes(condition.metric)) return [];
  return (['lower', 'upper'] as const).flatMap(side => {
    const bound = condition[side], gap = result.gaps?.[side];
    if (!bound?.inclusive || gap === undefined || !/^-?\d+(?:\/[1-9]\d*)?$/.test(gap)) return [];
    const violated = parts(gap)[0] < 0n;
    return violated ? [{ metric: condition.metric, op: side === 'lower' ? '>=' : '<=', value: bound.value }] : [];
  });
}

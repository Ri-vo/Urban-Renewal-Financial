import { z } from 'zod';
export const pfObservationSchema = z.looseObject({ observation_id:z.string(), facility_id:z.string().nullish(), receipt_no:z.string(),
 snapshot_id:z.string().optional(), disclosure_url:z.string().optional(), conflicting:z.boolean().optional(), potential_duplicate_count:z.number().optional(),
 project_relationship:z.looseObject({status:z.string()}).optional(),
 validation:z.looseObject({evidence_status:z.string(), reasons:z.array(z.string())}).optional(),
 metadata:z.looseObject({source_url:z.string().nullish(), publication_date:z.string().nullish()}),
 observation:z.looseObject({field:z.string(), value:z.unknown(), unit:z.string().nullish(), source_location:z.string().nullish(), as_of_date:z.string().nullish(), borrower:z.string().nullish(), filer:z.string().nullish(), source_site:z.string().nullish(), event_date:z.string().nullish(), event_classification:z.string().nullish()}), event_date:z.string().nullish(), classification:z.string().nullish(), relationships:z.array(z.looseObject({kind:z.string().nullish(),event_date:z.string().nullish()})).optional(), site_links:z.array(z.looseObject({status:z.string(),site_id:z.string().optional()})) });
export const pfResultsSchema=z.looseObject({status:z.string(),items:z.array(pfObservationSchema),next_offset:z.number().nullable(),
 // #305 · added field: no_evidence | no_match | page_exhausted, null when items exist; absent on older replies.
 empty_reason:z.string().nullish(),
 identification:z.looseObject({state:z.string()}).optional()});
export const pfScheduleRiskSchema=z.looseObject({status:z.enum(['undetermined','condition_not_met','review_required']),reason:z.string(),bridge_maturity:z.string().nullable(),first_pf_expected_draw:z.string().nullable()});
export const pfPreviewSchema = z.looseObject({
  state: z.string(), reasons: z.array(z.string()), confirmation_token: z.string().nullable(),
  candidate: z.object({ loan_binding: z.object({ facility_id: z.string(), borrower_id: z.string() }).optional() }).nullish(),
});
export type PfObservation=z.infer<typeof pfObservationSchema>;
export type PfSelection={observation_id:string;target:'opening_debt'|'loan_limit'|'interest_rate'|'maturity';revision:number;event_version:number;mode:'user_confirmed_reference'|'project_specific';carry_forward_confirmed:boolean;information_cutoff:string};
export const pfTargets:Record<string,PfSelection['target']>={outstanding_amount:'opening_debt',commitment_amount:'loan_limit',interest_rate:'interest_rate',loan_maturity:'maturity',maturity_date:'maturity'};
export const pfLabels:Record<string,string>={outstanding_amount:'차입잔액',commitment_amount:'대출 한도',interest_rate:'공시 금리',loan_maturity:'대출 만기',maturity_date:'공시 만기일',principal_repayment:'원금 상환',early_redemption_amount:'조기 상환',executed_amount:'대출 실행',interest_paid:'이자 지급',fees_paid:'수수료 지급',loan_maturity_month:'만기 월(자료 계산)',guarantee_limit:'보증 한도',guaranteed_amount:'보증 금액',contract_amount:'공시 도급액',contract_date:'공시 계약일',loan_period_text:'공시 대출 기간',borrowing_start_date:'공시 차입 시작일',rate_type:'금리 유형'};

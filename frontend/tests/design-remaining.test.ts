import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readerProjection,states as readerStates} from '../src/previews/evidence-reader/model';
import {initialProposals,registerProposal} from '../src/previews/workspace-pipeline/model';
import {areaCell,areaText} from '../src/previews/site-comparison/model';
test('P27 every document/access/version state keeps legal values unknown and rules inactive',()=>{for(const state of Object.keys(readerStates) as (keyof typeof readerStates)[]){const p=readerProjection(state);assert.equal(p.legalValue,null);assert.equal(p.ruleActive,false);assert.ok(p.reason);assert.ok(p.next)}assert.equal(readerProjection('zero').documentValue,'0%');for(const state of ['stale','retired'] as const)assert.equal(readerProjection(state).documentValue,'과거 수치 숨김');assert.equal(readerProjection('conflict').documentValue,'예시 v1: 50% / v2: 60%')});
test('P28 identical names and site references do not collapse independent proposals or memos',()=>{assert.equal(initialProposals[1].name,initialProposals[2].name);assert.equal(initialProposals[1].site,initialProposals[2].site);assert.notEqual(initialProposals[1].key,initialProposals[2].key);assert.notEqual(initialProposals[1].memo,initialProposals[2].memo);const next=registerProposal(initialProposals,initialProposals[1].name,'new-key');assert.equal(next.length,4);assert.equal(next[3].site,null);assert.equal(initialProposals.length,3)});
test('P29 failed cell gates do not disclose values, sources or URLs; unaffected facts stay usable',()=>{for(const state of ['normal','rights','date','coverage','definition','source_error'] as const){assert.equal(areaCell('b',state).value,null);assert.equal(areaCell('b',state).source,null);assert.equal(areaCell('b',state).asOf,null)}for(const state of ['rights','date','coverage','definition'] as const){assert.equal(areaCell('c',state).value,null);assert.equal(areaCell('c',state).source,null);assert.equal(areaCell('a',state).value,12000)}assert.equal(areaText(areaCell('a','zero')),'0 ㎡');assert.equal(areaText(areaCell('b','zero')),'비교불가')});
test('P29 detail mutation invalidates only its site and never restores prior numeric results',()=>{const changed=new Set<'a'|'b'|'c'>(['c']);assert.equal(areaCell('c','normal',changed).value,null);assert.equal(areaCell('a','normal',changed).value,12000);for(const id of ['a','b','c'] as const)assert.equal(areaCell(id,'all_blocked').value,null)});

import { displayWon, groupedDecimal, displayEok, exactWon } from '../src/features/finance/money-format';
test('UI-D1 summary formats retain zero, small signed values, missing and exact decimals', () => {
  assert.equal(displayWon(1234567890), '12.3억원');
  assert.equal(displayWon('-1'), '-1원');
  assert.equal(displayWon(0), '0원');
  assert.equal(displayWon(null), '미산정');
  assert.equal(groupedDecimal('123456789012345678.000100'), '123,456,789,012,345,678.0001');
  assert.equal(displayEok(1), '0.01 미만');
  assert.equal(displayEok(-1), '−0.01 초과(음수)');
  assert.equal(displayEok(0), '0');
});

test('equivalent decimal representations share compact monetary formatting', () => {
  for (const value of [12345, '12345', '12345.00']) assert.equal(displayWon(value), '1.2만원');
  for (const value of [-12345.5, '-12345.5', '-12345.50']) assert.equal(displayWon(value), '−1.2만원');
  assert.equal(displayWon('-0.000001'), '-0.000001원');
  assert.equal(displayWon('0.000001'), '0.000001원');
  assert.equal(exactWon('12345.5000'), '12,345.5000원');
  assert.equal(displayWon('-0.00'), displayWon(0));
  assert.equal(displayWon('0001.0'), displayWon(1));
  assert.equal(displayWon(0.0000001), displayWon('0.0000001'));
  assert.equal(displayWon(-0.0000001), displayWon('-0.0000001'));
});

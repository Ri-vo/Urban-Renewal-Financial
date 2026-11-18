import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {byView,fields,presentation} from '../src/features/redevelopment/model';

test('P22 F01–F16 appear once and only in their declared accounting view',()=>{
  assert.deepEqual(fields.map(f=>f.id),Array.from({length:16},(_,i)=>`F${String(i+1).padStart(2,'0')}`));
  assert.equal(byView('contractor').find(f=>f.id==='F14'),undefined);
  assert.equal(byView('project').find(f=>f.id==='F13'),undefined);
});
test('valid 0, unknown, stale, and source error cannot be conflated',()=>{
  const revenue=fields.find(f=>f.id==='F04')!;
  const zero=presentation(revenue,'zero'),unknown=presentation(revenue,'unknown'),stale=presentation(revenue,'stale');
  assert.equal(zero.text,'0 억 원');assert.equal(unknown.text,'값 미확인');assert.equal(stale.text,'표시 보류');
  assert.equal(presentation(fields.find(f=>f.id==='F09')!,'source_error').status,'원천 장애');
});
test('a positive project revenue cannot become a distribution or contractor margin',()=>{
  assert.match(presentation(fields.find(f=>f.id==='F04')!,'baseline').text,/312/);
  for(const id of ['F13','F14']){
    const f=fields.find(row=>row.id===id)!;
    for(const fixture of ['baseline','zero','stale','unknown'] as const){
      assert.equal(presentation(f,fixture).status,'미지원');
      assert.equal(presentation(f,fixture).text,'표시하지 않음');
    }
  }
});
test('member rights remain hidden regardless of fixture and stale plan hides bound run numbers',()=>{
  const rights=fields.find(f=>f.id==='F10')!;
  for(const fixture of ['baseline','zero','stale','unknown','restricted','source_error'] as const)
    assert.equal(presentation(rights,fixture).text,'열람 제한');
  for(const id of ['F03','F04','F05','F06']) assert.equal(presentation(fields.find(f=>f.id===id)!,'stale').text,'표시 보류');
});

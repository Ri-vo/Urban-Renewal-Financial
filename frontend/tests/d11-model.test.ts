import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { byView, fields, presentation, projectEvidenceFields } from '../src/features/redevelopment/model';

test('simplified D11 fields remove F13, F14, F15, and F17 while keeping 14 total items across 4 views', () => {
  const expectedIds = ['F01', 'F02', 'F03', 'F04', 'F05', 'F06', 'F07', 'F08', 'F09', 'F10', 'F11', 'F12', 'F16'];
  assert.deepEqual(fields.map(f => f.id), expectedIds);
  assert.deepEqual(projectEvidenceFields.map(f => f.id), ['F18']);
  assert.equal(fields.length + projectEvidenceFields.length, 14);
  for (const removed of ['F13', 'F14', 'F15', 'F17']) {
    assert.equal([...fields, ...projectEvidenceFields].find(f => f.id === removed), undefined);
  }
  assert.equal(byView('contractor').find(f => f.id === 'F14'), undefined);
  assert.equal(byView('project').find(f => f.id === 'F13'), undefined);
});

test('valid 0, unknown, stale, and source error cannot be conflated', () => {
  const revenue = fields.find(f => f.id === 'F04')!;
  const zero = presentation(revenue, 'zero');
  const unknown = presentation(revenue, 'unknown');
  const stale = presentation(revenue, 'stale');
  assert.equal(zero.text, '0 억 원');
  assert.equal(unknown.text, '값 미확인');
  assert.equal(stale.text, '표시 보류');
  assert.equal(presentation(fields.find(f => f.id === 'F09')!, 'source_error').status, '원천 장애');
});

test('F10 is an assumption-based simulation that suppresses stale numbers and unknown values', () => {
  const f10 = fields.find(f => f.id === 'F10')!;
  assert.equal(f10.view, 'association');
  assert.equal(presentation(f10, 'baseline').status, '범위 제한');
  assert.equal(presentation(f10, 'stale').text, '표시 보류');
  assert.equal(presentation(f10, 'unknown').text, '값 미확인');
  for (const id of ['F03', 'F04', 'F05', 'F06', 'F10']) {
    assert.equal(presentation(fields.find(f => f.id === id)!, 'stale').text, '표시 보류');
  }
});

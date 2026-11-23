import assert from 'node:assert/strict';
import test from 'node:test';
import { pageFromHash, pages } from '../src/shared/design/WorkspaceShell';

test('approved product screens and management deep links have stable refreshable locations', () => {
  assert.equal(pageFromHash(''), 'landing');
  assert.equal(pageFromHash('#/'), 'landing');
  for (const page of pages) assert.equal(pageFromHash(`#/${page}`), page);
  assert.equal(pageFromHash('#/management/record-1'), 'management');
  assert.equal(pageFromHash('#/management/'), null);
});

test('in-page evidence and landing anchors do not replace the active screen', () => {
  for (const anchor of ['#faq', '#flow', '#finance-inputs', '#decision-brief-heading', '#/unknown', '#/../finance']) {
    assert.equal(pageFromHash(anchor), null);
  }
});

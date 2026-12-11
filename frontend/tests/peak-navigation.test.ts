import assert from 'node:assert/strict';
import test from 'node:test';
import { pageFromHash, pages } from '../src/shared/design/WorkspaceShell';
import { proposalIdFromHash } from '../src/shared/design/management-model';

test('a management origin route resolves exactly one proposal without accepting path fragments', () => {
  assert.equal(pageFromHash('#/home/proposal/proposal-2'), 'proposals');
  assert.equal(pageFromHash('#/proposals'), 'proposals');
  assert.equal(proposalIdFromHash('#/home/proposal/proposal-2'), 'proposal-2');
  assert.equal(proposalIdFromHash('#/home/proposal/proposal-2/extra'), null);
  assert.equal(proposalIdFromHash('#/home/proposal/%2Fother'), null);
});

test('approved screens, including project management, have stable refreshable locations', () => {
  assert.equal(pageFromHash(''), 'landing');
  assert.equal(pageFromHash('#/'), 'landing');
  for (const page of pages) assert.equal(pageFromHash(`#/${page}`), page);
  assert.equal(pageFromHash('#/manage'), 'manage');
});

test('in-page evidence and landing anchors do not replace the active screen', () => {
  for (const anchor of ['#faq', '#flow', '#finance-inputs', '#decision-brief-heading', '#/unknown', '#/../finance']) {
    assert.equal(pageFromHash(anchor), null);
  }
});

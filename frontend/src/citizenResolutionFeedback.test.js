import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  validateResolutionFeedback,
  createResolutionFeedback,
} from './citizenResolutionFeedback.js';

describe('citizen resolution feedback', () => {
  const incident = { id: 'INC-1', status: 'resolved' };

  it('accepts valid feedback for resolved incidents', () => {
    assert.equal(validateResolutionFeedback(incident, { rating: 5 }, [], 'citizen-1').valid, true);
  });

  it('rejects feedback for unresolved incidents', () => {
    assert.equal(validateResolutionFeedback({ ...incident, status: 'new' }, { rating: 5 }, [], 'citizen-1').valid, false);
  });

  it('rejects ratings outside 1 to 5', () => {
    assert.equal(validateResolutionFeedback(incident, { rating: 6 }, [], 'citizen-1').valid, false);
  });

  it('rejects duplicate submissions by the same citizen', () => {
    const previous = [{ incidentId: 'INC-1', citizenId: 'citizen-1' }];
    assert.equal(validateResolutionFeedback(incident, { rating: 4 }, previous, 'citizen-1').valid, false);
  });

  it('allows optional comments and trims their whitespace', () => {
    assert.equal(validateResolutionFeedback(incident, { rating: 4, comment: '  Good work  ' }, [], 'citizen-1').valid, true);
    assert.equal(createResolutionFeedback('INC-1', 'citizen-1', { rating: 4, comment: '  Good work  ' }, 123).comment, 'Good work');
  });

  it('records the submission timestamp', () => {
    assert.equal(createResolutionFeedback('INC-1', 'citizen-1', { rating: 5 }, 123).submittedAt, 123);
  });
});

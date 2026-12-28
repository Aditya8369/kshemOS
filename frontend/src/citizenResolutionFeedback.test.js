import { describe, expect, it } from 'vitest';
import {
  validateResolutionFeedback,
  createResolutionFeedback,
} from './citizenResolutionFeedback.js';

describe('citizen resolution feedback', () => {
  const incident = { id: 'INC-1', status: 'resolved' };

  it('accepts valid feedback for resolved incidents', () => {
    expect(validateResolutionFeedback(incident, { rating: 5 }, [], 'citizen-1').valid).toBe(true);
  });

  it('rejects feedback for unresolved incidents', () => {
    expect(validateResolutionFeedback({ ...incident, status: 'new' }, { rating: 5 }, [], 'citizen-1').valid).toBe(false);
  });

  it('rejects ratings outside 1 to 5', () => {
    expect(validateResolutionFeedback(incident, { rating: 6 }, [], 'citizen-1').valid).toBe(false);
  });

  it('rejects duplicate submissions by the same citizen', () => {
    const previous = [{ incidentId: 'INC-1', citizenId: 'citizen-1' }];
    expect(validateResolutionFeedback(incident, { rating: 4 }, previous, 'citizen-1').valid).toBe(false);
  });

  it('allows optional comments and trims their whitespace', () => {
    expect(validateResolutionFeedback(incident, { rating: 4, comment: '  Good work  ' }, [], 'citizen-1').valid).toBe(true);
    expect(createResolutionFeedback('INC-1', 'citizen-1', { rating: 4, comment: '  Good work  ' }, 123).comment).toBe('Good work');
  });

  it('records the submission timestamp', () => {
    expect(createResolutionFeedback('INC-1', 'citizen-1', { rating: 5 }, 123).submittedAt).toBe(123);
  });
});

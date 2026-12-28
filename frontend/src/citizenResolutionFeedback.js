export function validateResolutionFeedback(incident, feedback, existingFeedback = [], citizenId) {
  if (!incident || incident.status !== 'resolved') {
    return { valid: false, error: 'Feedback can only be submitted for resolved incidents.' };
  }

  if (!citizenId || typeof citizenId !== 'string') {
    return { valid: false, error: 'A valid citizen identity is required.' };
  }

  const rating = Number(feedback?.rating);

  if (!Number.isInteger(rating) || rating < 1 || rating > 5) {
    return { valid: false, error: 'Rating must be a whole number between 1 and 5.' };
  }

  const comment = typeof feedback?.comment === 'string' ? feedback.comment.trim() : '';

  if (comment.length > 1000) {
    return { valid: false, error: 'Feedback comments cannot exceed 1000 characters.' };
  }

  const duplicate = existingFeedback.some(
    (entry) => entry.incidentId === incident.id && entry.citizenId === citizenId
  );

  if (duplicate) {
    return { valid: false, error: 'Feedback has already been submitted for this incident.' };
  }

  return { valid: true, error: null };
}

export function createResolutionFeedback(incidentId, citizenId, feedback, now = Date.now()) {
  return {
    incidentId,
    citizenId,
    rating: Number(feedback.rating),
    comment: typeof feedback.comment === 'string' ? feedback.comment.trim() : '',
    submittedAt: now,
  };
}

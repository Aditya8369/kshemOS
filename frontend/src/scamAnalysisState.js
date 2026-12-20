export function getScamAnalysisErrorMessage(error) {
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }

  return 'Scam analysis failed. Please try again.';
}

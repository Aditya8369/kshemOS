export const DEFAULT_API_REQUEST_TIMEOUT_MS = 30_000;

export class ApiRequestTimeoutError extends Error {
  constructor(url, timeoutMs) {
    super(`Request timed out after ${timeoutMs} ms`);
    this.name = 'TimeoutError';
    this.code = 'API_REQUEST_TIMEOUT';
    this.url = url;
    this.timeoutMs = timeoutMs;
  }
}

export class ApiRequestAbortedError extends Error {
  constructor(reason) {
    super('Request was cancelled');
    this.name = 'AbortError';
    this.code = 'API_REQUEST_ABORTED';
    this.cause = reason;
  }
}

export function isRequestInterruption(error) {
  return (
    error instanceof ApiRequestTimeoutError ||
    error instanceof ApiRequestAbortedError ||
    error?.name === 'AbortError' ||
    error?.name === 'TimeoutError'
  );
}

export async function fetchWithTimeout(url, options = {}) {
  const {
    timeoutMs = DEFAULT_API_REQUEST_TIMEOUT_MS,
    signal,
    ...fetchOptions
  } = options;

  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {
    throw new RangeError('timeoutMs must be a positive finite number');
  }
  if (signal?.aborted) {
    throw new ApiRequestAbortedError(signal.reason);
  }

  const controller = new AbortController();
  const pending = [];
  let timeoutId;
  let removeAbortListener;

  if (signal) {
    let rejectCallerAbort;
    pending.push(
      new Promise((_, reject) => {
        rejectCallerAbort = reject;
      })
    );

    const onCallerAbort = () => {
      const error = new ApiRequestAbortedError(signal.reason);
      rejectCallerAbort(error);
      controller.abort(error);
    };

    if (signal.aborted) {
      onCallerAbort();
    } else {
      signal.addEventListener('abort', onCallerAbort, { once: true });
      removeAbortListener = () =>
        signal.removeEventListener('abort', onCallerAbort);
    }
  }

  pending.push(
    new Promise((_, reject) => {
      timeoutId = setTimeout(() => {
        const error = new ApiRequestTimeoutError(url, timeoutMs);
        reject(error);
        controller.abort(error);
      }, timeoutMs);
    })
  );

  try {
    const request = Promise.resolve().then(() =>
      globalThis.fetch(url, {
        ...fetchOptions,
        signal: controller.signal,
      })
    );
    return await Promise.race([request, ...pending]);
  } finally {
    clearTimeout(timeoutId);
    removeAbortListener?.();
  }
}

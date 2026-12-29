export const DEFAULT_CONFIG = Object.freeze({
  timeoutMs: 8000,
  failureThreshold: 3,
  degradedThreshold: 1,
  cooldownMs: 30000,
  initialBackoffMs: 1000,
  maxBackoffMs: 30000,
  backoffMultiplier: 2,
});

function validateConfig(raw = {}) {
  const cfg = { ...DEFAULT_CONFIG, ...raw };
  if (typeof cfg.timeoutMs !== 'number' || cfg.timeoutMs <= 0) {
    throw new RangeError('timeoutMs must be a positive number');
  }
  if (typeof cfg.failureThreshold !== 'number' || cfg.failureThreshold < 1) {
    throw new RangeError('failureThreshold must be >= 1');
  }
  if (typeof cfg.degradedThreshold !== 'number' || cfg.degradedThreshold < 1) {
    throw new RangeError('degradedThreshold must be >= 1');
  }
  if (typeof cfg.cooldownMs !== 'number' || cfg.cooldownMs < 0) {
    throw new RangeError('cooldownMs must be >= 0');
  }
  if (typeof cfg.initialBackoffMs !== 'number' || cfg.initialBackoffMs < 0) {
    throw new RangeError('initialBackoffMs must be >= 0');
  }
  if (typeof cfg.maxBackoffMs !== 'number' || cfg.maxBackoffMs < cfg.initialBackoffMs) {
    throw new RangeError('maxBackoffMs must be >= initialBackoffMs');
  }
  if (typeof cfg.backoffMultiplier !== 'number' || cfg.backoffMultiplier < 1) {
    throw new RangeError('backoffMultiplier must be >= 1');
  }
  return Object.freeze(cfg);
}

export function computeJitteredBackoffMs(consecutiveFailures, config, randomFn = Math.random) {
  if (consecutiveFailures <= 0) return 0;
  const exp = Math.min(
    config.maxBackoffMs,
    config.initialBackoffMs * Math.pow(config.backoffMultiplier, consecutiveFailures - 1)
  );
  const rand = Number(randomFn());
  const clamped = Number.isFinite(rand) ? Math.max(0, Math.min(1, rand)) : 0;
  return Math.max(0, Math.floor(clamped * exp));
}

export function createApiHealthClient(options = {}) {
  const config = validateConfig(options.config);
  const defaultFetch = options.fetchImpl ?? globalThis.fetch;
  const nowFn = options.nowFn ?? (() => (typeof performance !== 'undefined' ? performance.now() : Date.now()));
  const dateNowFn = options.dateNowFn ?? (() => Date.now());
  const randomFn = options.randomFn ?? Math.random;

  let state = 'healthy';
  let consecutiveFailures = 0;
  let latencyMs = null;
  let lastSuccessAt = null;
  let lastFailureAt = null;
  let nextRetryDelayMs = 0;
  let openedAt = null;
  let inFlightPromise = null;
  let epoch = 0;

  function recordSuccess(measuredLatencyMs, callEpoch) {
    if (callEpoch !== epoch) return;
    state = 'healthy';
    consecutiveFailures = 0;
    latencyMs = measuredLatencyMs;
    lastSuccessAt = new Date(dateNowFn()).toISOString();
    nextRetryDelayMs = 0;
    openedAt = null;
  }

  function recordFailure(measuredLatencyMs, wasHalfOpen, callEpoch) {
    if (callEpoch !== epoch) return;
    consecutiveFailures += 1;
    latencyMs = measuredLatencyMs;
    lastFailureAt = new Date(dateNowFn()).toISOString();
    nextRetryDelayMs = computeJitteredBackoffMs(consecutiveFailures, config, randomFn);

    if (wasHalfOpen || consecutiveFailures >= config.failureThreshold) {
      state = 'open';
      openedAt = nowFn();
    } else if (consecutiveFailures >= config.degradedThreshold) {
      state = 'degraded';
    }
  }

  async function checkHealth(baseUrl, fetchImpl = defaultFetch) {
    if (inFlightPromise) {
      return inFlightPromise;
    }

    const now = nowFn();
    const isHalfOpen = state === 'open' && openedAt !== null && (now - openedAt) >= config.cooldownMs;

    if (state === 'open' && !isHalfOpen) {
      return false;
    }

    const callEpoch = epoch;
    const activeFetch = fetchImpl ?? globalThis.fetch;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), config.timeoutMs);
    const start = nowFn();

    const probe = (async () => {
      try {
        const response = await activeFetch(
          `${String(baseUrl).replace(/\/+$/, '')}/`,
          { signal: controller.signal }
        );
        const measured = Math.max(0, Math.round(nowFn() - start));
        if (!response || !response.ok) {
          recordFailure(measured, isHalfOpen, callEpoch);
          return false;
        }
        const payload = await response.json();
        if (payload && payload.status === 'ok') {
          recordSuccess(measured, callEpoch);
          return true;
        }
        recordFailure(measured, isHalfOpen, callEpoch);
        return false;
      } catch {
        const measured = Math.max(0, Math.round(nowFn() - start));
        recordFailure(measured, isHalfOpen, callEpoch);
        return false;
      } finally {
        clearTimeout(timeout);
        if (callEpoch === epoch) {
          inFlightPromise = null;
        }
      }
    })();

    inFlightPromise = probe;
    return probe;
  }

  function getStatus() {
    return Object.freeze({
      state,
      healthy: state === 'healthy',
      consecutiveFailures,
      latencyMs,
      lastSuccessAt,
      lastFailureAt,
      nextRetryDelayMs,
    });
  }

  function reset() {
    epoch += 1;
    state = 'healthy';
    consecutiveFailures = 0;
    latencyMs = null;
    lastSuccessAt = null;
    lastFailureAt = null;
    nextRetryDelayMs = 0;
    openedAt = null;
    inFlightPromise = null;
  }

  return {
    checkHealth,
    getStatus,
    reset,
    config,
  };
}

const defaultClient = createApiHealthClient();

export async function checkApiHealth(baseUrl, fetchImpl = globalThis.fetch) {
  return defaultClient.checkHealth(baseUrl, fetchImpl);
}

export function getApiHealthStatus() {
  return defaultClient.getStatus();
}

export function resetApiHealthCircuit() {
  defaultClient.reset();
}

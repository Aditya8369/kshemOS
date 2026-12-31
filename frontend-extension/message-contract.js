(function (root) {
  'use strict';

  const PROTOCOL_VERSION = 1;
  const MESSAGE_TYPES = Object.freeze({
    OPEN_KILLSWITCH: 'OPEN_KILLSWITCH',
    CLOSE_CURRENT_TAB: 'CLOSE_CURRENT_TAB',
    SYNC_RULES: 'SYNC_RULES',
    GET_STATUS: 'GET_STATUS',
    PHISHING_PORTAL_DETECTED: 'PHISHING_PORTAL_DETECTED',
    GET_TAB_THREAT_STATE: 'GET_TAB_THREAT_STATE',
    SPEAK_SECURITY_ALERT: 'SPEAK_SECURITY_ALERT',
    STOP_SECURITY_ALERT: 'STOP_SECURITY_ALERT',
    GET_PAGE_SECURITY_STATE: 'GET_PAGE_SECURITY_STATE',
  });

  const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
  const isRecord = (value) =>
    value !== null && typeof value === 'object' && !Array.isArray(value);
  const hasOnlyKeys = (value, keys) =>
    Object.keys(value).every((key) => keys.includes(key));
  const isString = (value, maxLength, allowEmpty = false) =>
    typeof value === 'string' &&
    value.length <= maxLength &&
    (allowEmpty || value.trim().length > 0);

  function emptyPayload(payload) {
    return isRecord(payload) && Object.keys(payload).length === 0;
  }

  function validOptionalString(payload, key, maxLength, allowEmpty = false) {
    return !own(payload, key) || isString(payload[key], maxLength, allowEmpty);
  }

  function validThreatData(data) {
    return (
      isRecord(data) &&
      hasOnlyKeys(data, ['hostname', 'url', 'detectedRisks', 'impersonatedBrand']) &&
      isString(data.hostname, 253) &&
      isString(data.url, 8192) &&
      /^https?:\/\/[^/?#\s]+(?:[/?#]\S*)?$/i.test(data.url) &&
      Array.isArray(data.detectedRisks) &&
      data.detectedRisks.length > 0 &&
      data.detectedRisks.length <= 20 &&
      data.detectedRisks.every((risk) => isString(risk, 120)) &&
      (!own(data, 'impersonatedBrand') ||
        data.impersonatedBrand === null ||
        isString(data.impersonatedBrand, 100))
    );
  }

  const payloadValidators = {
    OPEN_KILLSWITCH: (payload) =>
      isRecord(payload) &&
      hasOnlyKeys(payload, ['suspectDomain', 'brand']) &&
      validOptionalString(payload, 'suspectDomain', 253, true) &&
      validOptionalString(payload, 'brand', 100, true),
    CLOSE_CURRENT_TAB: emptyPayload,
    SYNC_RULES: emptyPayload,
    GET_STATUS: emptyPayload,
    PHISHING_PORTAL_DETECTED: (payload) =>
      isRecord(payload) &&
      hasOnlyKeys(payload, ['data']) &&
      validThreatData(payload.data),
    GET_TAB_THREAT_STATE: (payload) =>
      isRecord(payload) &&
      hasOnlyKeys(payload, ['tabId']) &&
      Number.isSafeInteger(payload.tabId) &&
      payload.tabId >= 0,
    SPEAK_SECURITY_ALERT: (payload) =>
      isRecord(payload) &&
      hasOnlyKeys(payload, ['text', 'data', 'force', 'dedupKey']) &&
      validOptionalString(payload, 'text', 5000) &&
      (!own(payload, 'data') || validThreatData(payload.data)) &&
      (isString(payload.text, 5000) || own(payload, 'data')) &&
      (!own(payload, 'force') || typeof payload.force === 'boolean') &&
      validOptionalString(payload, 'dedupKey', 300, true),
    STOP_SECURITY_ALERT: emptyPayload,
    GET_PAGE_SECURITY_STATE: emptyPayload,
  };

  function validationError(code, supportedVersion) {
    const result = { ok: false, code };
    if (supportedVersion !== undefined) result.supportedVersion = supportedVersion;
    return result;
  }

  function validateMessage(message) {
    if (
      !isRecord(message) ||
      !hasOnlyKeys(message, ['protocolVersion', 'type', 'payload']) ||
      !Number.isInteger(message.protocolVersion) ||
      typeof message.type !== 'string' ||
      !isRecord(message.payload)
    ) {
      return validationError('INVALID_ENVELOPE');
    }
    if (message.protocolVersion !== PROTOCOL_VERSION) {
      return validationError('UNSUPPORTED_VERSION', PROTOCOL_VERSION);
    }
    if (!own(payloadValidators, message.type)) {
      return validationError('UNKNOWN_TYPE');
    }
    if (!payloadValidators[message.type](message.payload)) {
      return validationError('INVALID_PAYLOAD');
    }
    return { ok: true, type: message.type, payload: message.payload };
  }

  function createMessage(type, payload = {}) {
    const message = { protocolVersion: PROTOCOL_VERSION, type, payload };
    const validation = validateMessage(message);
    if (!validation.ok) {
      throw new TypeError(`Invalid extension message: ${validation.code}`);
    }
    return message;
  }

  function createResponse(payload) {
    if (!isRecord(payload)) {
      throw new TypeError('Extension response payload must be an object');
    }
    return { protocolVersion: PROTOCOL_VERSION, type: 'RESPONSE', payload };
  }

  function createErrorResponse(error) {
    const payload = { code: error.code };
    if (error.supportedVersion !== undefined) {
      payload.supportedVersion = error.supportedVersion;
    }
    return { protocolVersion: PROTOCOL_VERSION, type: 'ERROR', payload };
  }

  function readResponse(response) {
    if (
      !isRecord(response) ||
      !hasOnlyKeys(response, ['protocolVersion', 'type', 'payload']) ||
      !Number.isInteger(response.protocolVersion) ||
      !isRecord(response.payload)
    ) {
      return validationError('INVALID_ENVELOPE');
    }
    if (response.protocolVersion !== PROTOCOL_VERSION) {
      return validationError('UNSUPPORTED_VERSION', PROTOCOL_VERSION);
    }
    if (response.type === 'ERROR' && isString(response.payload.code, 80)) {
      return { ok: false, code: response.payload.code, payload: response.payload };
    }
    if (response.type !== 'RESPONSE') {
      return validationError('INVALID_RESPONSE');
    }
    return { ok: true, payload: response.payload };
  }

  root.KSHEMOS_EXTENSION_MESSAGES = Object.freeze({
    PROTOCOL_VERSION,
    MESSAGE_TYPES,
    createMessage,
    createResponse,
    createErrorResponse,
    validateMessage,
    readResponse,
  });
})(globalThis);

/**
 * Unit tests for UIDAI Aadhaar Offline QR Verification & USSD Syntax Generator
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  bigIntStringToBytes,
  buildAadhaarLockSyntaxes,
  decodeAadhaarQrData,
  SAMPLE_AADHAAR_QR_PAYLOADS,
} from './aadhaarQrDecoder.js';

test('should generate valid USSD and SMS syntaxes from last 4 digits', () => {
  const syntaxes = buildAadhaarLockSyntaxes('9842');
  assert.equal(syntaxes.ussd_code, '*99*99*1#');
  assert.equal(syntaxes.ussd_action_url, 'tel:*99*99*1%23');
  assert.equal(syntaxes.sms_lock_target, '1947');
  assert.equal(syntaxes.sms_lock_code, 'LOCKUID 9842');
  assert.equal(syntaxes.sms_lock_url, 'sms:1947?body=LOCKUID%209842');
  assert.equal(syntaxes.sms_getotp_code, 'GETOTP 9842');
  assert.equal(syntaxes.sms_getotp_url, 'sms:1947?body=GETOTP%209842');
});

test('should parse big-integer decimal string into byte array', () => {
  const decimalStr = '12345678901234567890';
  const bytes = bigIntStringToBytes(decimalStr);
  assert.ok(bytes instanceof Uint8Array);
  assert.ok(bytes.length > 0);
});

test('should decode verified sample payload with zero server transmission', async () => {
  const result = await decodeAadhaarQrData(SAMPLE_AADHAAR_QR_PAYLOADS[0].data);
  assert.equal(result.success, true);
  assert.equal(result.citizen_name, 'Aarav Sharma');
  assert.equal(result.last_4_digits, '4821');
  assert.equal(result.is_uidai_verified, true);
  assert.equal(result.syntaxes.ussd_action_url, 'tel:*99*99*1%23');
  assert.equal(result.syntaxes.sms_lock_code, 'LOCKUID 4821');
});

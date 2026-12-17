import test from 'node:test';
import assert from 'node:assert/strict';

import { computeSha256Hex, uploadChunkedEvidenceFile } from './evidenceStore.js';

test('uploadChunkedEvidenceFile initializes, uploads missing chunks with SHA-256 headers, and resumes cleanly', async () => {
  const payload = new TextEncoder().encode('%PDF-1.7\n0123456789ABCDEF');
  const calls = [];

  const mockFetch = async (url, options = {}) => {
    calls.push({ url, method: options.method || 'GET', headers: options.headers || {} });
    if (url.endsWith('/init')) {
      return { ok: true, json: async () => ({ upload_id: 'UPL-1' }) };
    }
    if (url.includes('/missing')) {
      return { ok: true, json: async () => ({ upload_id: 'UPL-1', missing_chunks: [1] }) };
    }
    if (url.includes('/chunk/')) {
      return { ok: true, json: async () => ({ missing_chunks: [] }) };
    }
    if (url.endsWith('/finalize')) {
      return { ok: true, json: async () => ({ finalized: true, evidence_id: 'EVID-99' }) };
    }
    return { ok: false, status: 404 };
  };

  // Fresh upload splits into 2 chunks (chunkSizeBytes = 10 -> 3 chunks)
  const res = await uploadChunkedEvidenceFile({
    filename: 'notice.pdf',
    bytes: payload,
    caseId: 'CASE-504',
    chunkSizeBytes: 10,
    fetchImpl: mockFetch,
  });
  assert.equal(res.evidence_id, 'EVID-99');
  const chunkCalls = calls.filter((c) => c.url.includes('/chunk/'));
  assert.equal(chunkCalls.length, 3);
  assert.equal(chunkCalls[0].headers['X-Chunk-Sha256'], await computeSha256Hex(payload.subarray(0, 10)));

  // Resume upload queries /missing and uploads only missing chunk [1]
  calls.length = 0;
  const resResume = await uploadChunkedEvidenceFile({
    filename: 'notice.pdf',
    bytes: payload,
    chunkSizeBytes: 10,
    resumeUploadId: 'UPL-1',
    fetchImpl: mockFetch,
  });
  assert.equal(resResume.finalized, true);
  const resumedChunks = calls.filter((c) => c.url.includes('/chunk/'));
  assert.equal(resumedChunks.length, 1);
  assert.ok(resumedChunks[0].url.endsWith('/chunk/1'));
});

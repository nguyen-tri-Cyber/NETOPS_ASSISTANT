const { test } = require('node:test');
const assert = require('node:assert/strict');

test('missing session endpoint explains outdated backend instead of deleted devices', async () => {
  const { request } = await import('../services/frontend/portal/state.js');
  const originalFetch = global.fetch;
  global.fetch = async () => new Response('{}', { status: 404 });
  try {
    await assert.rejects(request('/session'), error => error.status === 404 && /phiên bản|cập nhật/.test(error.message) && !/đã bị xóa/.test(error.message));
    await assert.rejects(request('/devices/999'), /Thiết bị hoặc sự cố có thể đã bị xóa/);
  } finally {
    global.fetch = originalFetch;
  }
});

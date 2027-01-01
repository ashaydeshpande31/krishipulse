'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { digits, toChatId, parseAllowlist, shouldHandle, tokenOk, makeQueue, jitter } = require('../lib');

test('digits and chat ids', () => {
  assert.strictEqual(digits('+91 98765-43210'), '919876543210');
  assert.strictEqual(toChatId('+91 98765 43210'), '919876543210@c.us');
  assert.strictEqual(toChatId('abc'), null);
  assert.strictEqual(toChatId('123'), null);
});

test('allowlist filters senders; groups, status and own messages are ignored', () => {
  const allow = parseAllowlist('+91 90000 00001, 919000000002');
  assert.strictEqual(allow.size, 2);
  assert.ok(shouldHandle({ from: '919000000001@c.us' }, allow));
  assert.ok(!shouldHandle({ from: '919000000009@c.us' }, allow));
  assert.ok(shouldHandle({ from: '919000000009@c.us' }, new Set()));          // no allowlist: anyone who writes first
  assert.ok(!shouldHandle({ from: '1203630@g.us' }, new Set()));               // group
  assert.ok(!shouldHandle({ from: 'status@broadcast' }, new Set()));           // status updates
  assert.ok(!shouldHandle({ from: '919000000001@c.us', fromMe: true }, new Set()));
  assert.ok(!shouldHandle(null, new Set()));
});

test('token check', () => {
  assert.ok(tokenOk('abc-secret-123', 'abc-secret-123'));
  assert.ok(!tokenOk('abc-secret-124', 'abc-secret-123'));
  assert.ok(!tokenOk('', 'abc'));
  assert.ok(!tokenOk('abc', ''));
  assert.ok(!tokenOk('abc', 'abcd'));
});

test('queue sends one at a time, in order, with a pause, and survives a failure', async () => {
  const log = []; const waits = [];
  let active = 0, maxActive = 0;
  const enqueue = makeQueue(async (job) => {
    active++; maxActive = Math.max(maxActive, active);
    await new Promise((r) => setImmediate(r));
    log.push(job); active--;
    if (job === 'bad') throw new Error('boom');
    return job;
  }, () => 50, async (ms) => { waits.push(ms); });
  const results = await Promise.allSettled([enqueue('a'), enqueue('bad'), enqueue('c')]);
  assert.deepStrictEqual(log, ['a', 'bad', 'c']);
  assert.strictEqual(maxActive, 1);
  assert.strictEqual(results[1].status, 'rejected');
  assert.strictEqual(results[2].value, 'c');
  assert.ok(waits.length >= 1 && waits.every((w) => w > 0 && w <= 50));
});

test('jitter stays inside the range', () => {
  for (let i = 0; i < 100; i++) { const j = jitter(4000, 9000); assert.ok(j >= 4000 && j <= 9000); }
  assert.strictEqual(jitter(5, 5, () => 0.7), 5);
});

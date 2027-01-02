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

test('masking never shows a full number and the log keeps only the last messages', () => {
  const { maskPhone, contactKey, MessageLog } = require('../lib');
  assert.ok(!maskPhone('919876543210').includes('98765'));
  assert.ok(maskPhone('919876543210').endsWith('3210'));
  assert.strictEqual(contactKey('+91 98765 43210'), contactKey('919876543210'));
  let now = 1000;
  const log = new MessageLog(3, () => now);
  for (let i = 0; i < 5; i++) { now += 10; log.add(i % 2 ? 'out' : 'in', '919876543210', 'm' + i); }
  const items = log.list();
  assert.strictEqual(items.length, 3);
  assert.deepStrictEqual(items.map((i) => i.text), ['m2', 'm3', 'm4']);
  assert.ok(!JSON.stringify(items).includes('919876543210'));
  assert.strictEqual(log.sentSince(1000), 1);
  log.add('in', '919000000001', 'x'.repeat(900));
  assert.strictEqual(log.list().at(-1).text.length, 500);
  log.clear();
  assert.strictEqual(log.list().length, 0);
});

test('hidden (@lid) senders are accepted for lookup, then checked against the allowlist by real number', () => {
  const { isPersonalChat, isAllowed, shouldHandle, parseAllowlist } = require('../lib');
  const allow = parseAllowlist('919000000001');
  assert.ok(isPersonalChat({ from: '2345678901234@lid' }));
  assert.ok(shouldHandle({ from: '2345678901234@lid' }, allow));      // real number is looked up afterwards
  assert.ok(!isPersonalChat({ from: '2345678901234@lid', fromMe: true }));
  assert.ok(!isPersonalChat({ from: '120363@g.us' }));
  assert.ok(isAllowed('+91 90000 00001', allow));
  assert.ok(!isAllowed('919000000002', allow));
  assert.ok(isAllowed('919000000002', new Set()));
});

test('allow store saves approvals to a file and only approved numbers pass', () => {
  const fs = require('node:fs'); const os = require('node:os'); const nodePath = require('node:path');
  const { AllowStore, PendingSenders } = require('../lib');
  const file = nodePath.join(fs.mkdtempSync(nodePath.join(os.tmpdir(), 'kp-')), 'a', 'allowed.json');
  const a = new AllowStore(file, ['919000000001']);
  assert.ok(a.permits(['919000000001']) && a.permits(['x', '+91 90000 00001']));
  assert.ok(!a.permits(['919000000002']) && !a.permits(['']));
  assert.ok(a.add('2345678901234') && !a.add('12'));
  const b = new AllowStore(file);                                  // a restart: approvals are still there
  assert.ok(b.permits(['2345678901234']) && b.size === 2);
  a.setOpen(true); assert.ok(new AllowStore(file).permits(['919999999999']));
  const key = b.list()[0].key; assert.ok(b.removeByKey(key) && b.size === 1 && !b.removeByKey('nope'));
  const p = new PendingSenders(2);
  p.add('111111111111', { text: 'one' }); p.add('222222222222', { text: 'two' }); p.add('333333333333', { text: 'three' });
  assert.strictEqual(p.list().length, 2);                          // oldest dropped
  assert.strictEqual(p.list()[0].preview, 'three');
  assert.ok(!JSON.stringify(p.list()).includes('333333333333'));
});

test('junk numbers (like a placeholder "91") are never approved', () => {
  const { AllowStore } = require('../lib');
  const a = new AllowStore(null, ['91', 'abc', '', '919876543210']);
  assert.strictEqual(a.size, 1);
  assert.ok(!a.permits(['91']));
});

test('photos and PDFs: kept when supported and small, otherwise skipped with a reason', () => {
  const { classifyMedia } = require('../lib');
  const b64 = (n) => Buffer.alloc(n, 1).toString('base64');
  assert.deepEqual(classifyMedia(null, 1000), { skipped: 'download' });
  assert.deepEqual(classifyMedia({ mimetype: 'image/jpeg', data: '' }, 1000), { skipped: 'download' });
  assert.deepEqual(classifyMedia({ mimetype: 'video/mp4', data: b64(10) }, 1000), { skipped: 'unsupported' });
  assert.deepEqual(classifyMedia({ mimetype: 'image/png', data: b64(5000) }, 1000), { skipped: 'too_big' });
  const ok = classifyMedia({ mimetype: 'Application/PDF; charset=x', data: b64(100), filename: 'rates.pdf' }, 1000);
  assert.equal(ok.mime, 'application/pdf');
  assert.equal(ok.filename, 'rates.pdf');
  assert.equal(ok.data, b64(100));
});

test('outgoing pictures and PDFs: only PNG, JPEG or PDF, base64, small, with a safe file name', () => {
  const { checkOutMedia } = require('../lib');
  const b64 = (n) => Buffer.alloc(n, 1).toString('base64');
  assert.equal(checkOutMedia(null).ok, false);
  assert.match(checkOutMedia({ mime: 'text/html', data: b64(10) }).error, /PNG, JPEG or PDF/);
  assert.match(checkOutMedia({ mime: 'image/png', data: 'not base64!!' }).error, /base64/);
  assert.match(checkOutMedia({ mime: 'image/png', data: b64(5000) }, 1000).error, /too big/);
  const ok = checkOutMedia({ mime: 'application/pdf', data: b64(100), filename: '../../evil name.pdf' });
  assert.equal(ok.ok, true);
  assert.equal(ok.media.filename, '.._.._evil_name.pdf');
  assert.equal(checkOutMedia({ mime: 'image/png', data: b64(10), filename: 'chart' }).media.filename, 'krishipulse.png');
});

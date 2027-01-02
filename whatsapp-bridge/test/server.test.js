'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { createServer } = require('../server');
const { MessageLog, AllowStore, PendingSenders, SenderControl } = require('../lib');

const TOKEN = 'test-token-123456';
async function start(overrides = {}) {
  const log = new MessageLog(50);
  let state = { state: 'ready', linked: '•••• 3210', allowlist: 1, api: 'x', sent24h: 0, received: 0 };
  const sent = [];
  const deps = {
    token: TOKEN, log, senders: new SenderControl(new AllowStore(null), new PendingSenders(), async () => {}), getState: () => state, getQr: async () => 'data:image/png;base64,AAAA',
    send: async (job) => { sent.push(job); return 'id-' + sent.length; }, logout: async () => { state = { ...state, state: 'starting' }; },
    ...overrides,
  };
  const server = await new Promise((resolve) => { const sv = createServer(deps).listen(0, '127.0.0.1', () => resolve(sv)); });
  const base = () => `http://127.0.0.1:${server.address().port}`;
  return { server, base, log, sent, setState: (s) => { state = { ...state, ...s }; } };
}
const H = { 'X-Bridge-Token': TOKEN, 'Content-Type': 'application/json' };

test('page and health are open; the API needs the token', async () => {
  const s = await start();
  try {
    assert.strictEqual((await fetch(s.base() + '/')).status, 200);
    assert.deepStrictEqual(await (await fetch(s.base() + '/health')).json(), { ready: true });
    for (const p of ['/api/status', '/api/qr', '/api/messages']) {
      assert.strictEqual((await fetch(s.base() + p)).status, 401, p);
      assert.strictEqual((await fetch(s.base() + p, { headers: { 'X-Bridge-Token': 'wrong-token-1234' } })).status, 401, p);
    }
    assert.strictEqual((await fetch(s.base() + '/send', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })).status, 401);
    assert.strictEqual((await fetch(s.base() + '/api/logout', { method: 'POST' })).status, 401);
    const csp = (await fetch(s.base() + '/')).headers.get('content-security-policy');
    assert.ok(csp && csp.includes("default-src 'self'"));
  } finally { s.server.close(); }
});

test('status, QR only while scanning, and masked messages', async () => {
  const s = await start();
  try {
    assert.strictEqual((await (await fetch(s.base() + '/api/status', { headers: H })).json()).linked, '•••• 3210');
    assert.strictEqual((await (await fetch(s.base() + '/api/qr', { headers: H })).json()).qr, null);  // linked: no QR shown
    s.setState({ state: 'qr' });
    const q = await (await fetch(s.base() + '/api/qr', { headers: H })).json();
    assert.strictEqual(q.state, 'qr');
    assert.ok(q.qr.startsWith('data:image/png'));
    s.log.add('in', '919876543210', 'cotton price akola');
    const m = await (await fetch(s.base() + '/api/messages', { headers: H })).json();
    assert.strictEqual(m.messages.length, 1);
    assert.ok(!JSON.stringify(m).includes('919876543210'));
  } finally { s.server.close(); }
});

test('send needs a linked phone and valid input; logout works', async () => {
  const s = await start();
  try {
    assert.strictEqual((await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919876543210' }) })).status, 400);
    const ok = await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919876543210', text: 'hello' }) });
    assert.strictEqual(ok.status, 200);
    assert.deepStrictEqual(s.sent, [{ to: '919876543210', text: 'hello' }]);
    s.setState({ state: 'qr' });
    assert.strictEqual((await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919876543210', text: 'hi' }) })).status, 503);
    assert.strictEqual((await fetch(s.base() + '/api/logout', { method: 'POST', headers: H })).status, 200);
  } finally { s.server.close(); }
});

test('a failed send is reported with its status, not hidden', async () => {
  const s = await start({ send: async () => { throw Object.assign(new Error('number not in allowlist'), { status: 403 }); } });
  try {
    const r = await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919000000009', text: 'x' }) });
    assert.strictEqual(r.status, 403);
    assert.match((await r.json()).error, /allowlist/);
  } finally { s.server.close(); }
});

test('the page is served with the token filled in, and only to this laptop', async () => {
  const http = require('node:http');
  const s = await start();
  try {
    const page = await (await fetch(s.base() + '/')).text();
    assert.ok(page.includes(JSON.stringify(TOKEN)));
    assert.ok(!page.includes('__KP_TOKEN__'));
    assert.ok(!/id="token"/.test(page));                     // no token box to fill in
    const evil = await new Promise((resolve, reject) => {    // a request carrying another hostname
      const req = http.request({ host: '127.0.0.1', port: s.server.address().port, path: '/', headers: { Host: 'evil.example.com' } },
        (res) => { res.resume(); resolve(res.statusCode); });
      req.on('error', reject); req.end();
    });
    assert.strictEqual(evil, 403);
  } finally { s.server.close(); }
});

test('senders: add a number, approve a waiting sender, remove, open mode; all need the token', async () => {
  const forwarded = [];
  const allow = new AllowStore(null);
  const pending = new PendingSenders();
  const senders = new SenderControl(allow, pending, async (held) => { forwarded.push(held); });
  const s = await start({ senders });
  const post = (path, body, headers = H) => fetch(s.base() + path, { method: 'POST', headers, body: JSON.stringify(body) });
  try {
    assert.strictEqual((await fetch(s.base() + '/api/senders')).status, 401);
    assert.strictEqual((await post('/api/senders/add', { phone: '919876543210' }, { 'Content-Type': 'application/json' })).status, 401);
    assert.strictEqual((await post('/api/senders/add', { phone: 'abc' })).status, 400);
    assert.strictEqual((await post('/api/senders/add', { phone: '+91 98765 43210' })).status, 200);
    pending.add('2345678901234', { text: 'hi', body: { from: '2345678901234@c.us', text: 'hi' } });
    let snap = await (await fetch(s.base() + '/api/senders', { headers: H })).json();
    assert.strictEqual(snap.allowed.length, 1);
    assert.strictEqual(snap.pending.length, 1);
    assert.ok(!JSON.stringify(snap).includes('9876543210') && !JSON.stringify(snap).includes('2345678901234'));   // masked
    assert.strictEqual((await post('/api/senders/approve', { key: 'nope' })).status, 404);
    assert.strictEqual((await post('/api/senders/approve', { key: snap.pending[0].key })).status, 200);
    assert.strictEqual(forwarded.length, 1);                              // the held "hi" is answered after approval
    assert.ok(allow.permits(['2345678901234']) && allow.permits(['919876543210']) && !allow.permits(['919000000009']));
    assert.strictEqual((await post('/api/senders/open', { open: true })).status, 200);
    assert.ok(allow.permits(['919000000009']));
    snap = await (await fetch(s.base() + '/api/senders', { headers: H })).json();
    assert.strictEqual((await post('/api/senders/remove', { key: snap.allowed[0].key })).status, 200);
  } finally { s.server.close(); }
});

test('logout and connect answer at once and run in the background', async () => {
  let ran = [];
  const s = await start({ logout: async () => { await new Promise((r) => setTimeout(r, 300)); ran.push('logout'); }, connect: async () => { ran.push('connect'); } });
  try {
    const t0 = Date.now();
    const r = await fetch(s.base() + '/api/logout', { method: 'POST', headers: H });
    assert.strictEqual(r.status, 200);
    assert.ok(Date.now() - t0 < 200, 'the reply must not wait for the logout to finish');
    assert.strictEqual((await fetch(s.base() + '/api/connect', { method: 'POST', headers: H })).status, 200);
    assert.strictEqual((await fetch(s.base() + '/api/connect', { method: 'POST' })).status, 401);
    await new Promise((r) => setTimeout(r, 500));
    assert.deepStrictEqual(ran.sort(), ['connect', 'logout']);
  } finally { s.server.close(); }
});

test('send accepts a chart or PDF with a caption, and refuses anything else', async () => {
  const s = await start();
  const data = Buffer.from('%PDF-1.4 test').toString('base64');
  try {
    const ok = await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919876543210', text: 'your report', media: { mime: 'application/pdf', data, filename: 'r.pdf' } }) });
    assert.strictEqual(ok.status, 200);
    assert.deepStrictEqual(s.sent, [{ to: '919876543210', text: 'your report', media: { mime: 'application/pdf', data, filename: 'r.pdf' } }]);
    const bad = await fetch(s.base() + '/send', { method: 'POST', headers: H, body: JSON.stringify({ to: '919876543210', text: 'x', media: { mime: 'text/html', data } }) });
    assert.strictEqual(bad.status, 400);
    const noToken = await fetch(s.base() + '/send', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ to: '919876543210', media: { mime: 'image/png', data } }) });
    assert.strictEqual(noToken.status, 401);
  } finally { s.server.close(); }
});

'use strict';
/** The bridge's web page and its small JSON API. No WhatsApp code here, so it can be tested without a phone. */
const fs = require('node:fs');
const path = require('node:path');
const express = require('express');
const { tokenOk, checkOutMedia } = require('./lib');

const LOCAL_HOST = /^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$/i;

/**
 * deps: { token, getState(), getQr(), log (MessageLog), senders (SenderControl), send({to,text[,media]}), logout(), connect() }
 * The page is served with the token filled in (it is only reachable from this laptop), so nobody types it.
 * Everything under /api and /send still needs X-Bridge-Token, which is how the Python API calls /send.
 */
function createServer(deps) {
  const app = express();
  app.disable('x-powered-by');
  app.use('/send', express.json({ limit: '5mb' }));   // a chart or PDF travels here as base64; every other route stays small
  app.use(express.json({ limit: '64kb' }));
  // Only this laptop: blocks other websites that try to reach the bridge through a tricked hostname (DNS rebinding).
  app.use((req, res, next) => (LOCAL_HOST.test(req.headers.host || '') ? next() : res.status(403).send('local access only')));
  app.use((_req, res, next) => {
    res.set('Cache-Control', 'no-store');
    res.set('X-Content-Type-Options', 'nosniff');
    res.set('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'");
    next();
  });

  app.get('/health', (_req, res) => res.json({ ready: deps.getState().state === 'ready' }));
  app.get('/', (_req, res) => {
    const html = fs.readFileSync(path.join(__dirname, 'public', 'index.html'), 'utf8');
    const safe = JSON.stringify(String(deps.token)).replace(/</g, '\\u003c');
    res.type('html').send(html.replace('"__KP_TOKEN__"', () => safe));
  });

  const guard = (req, res, next) =>
    (tokenOk(req.get('X-Bridge-Token'), deps.token) ? next() : res.status(401).json({ error: 'token required' }));

  app.get('/api/status', guard, (_req, res) => res.json(deps.getState()));
  app.get('/api/qr', guard, async (_req, res) => {
    const st = deps.getState();
    res.json({ state: st.state, qr: st.state === 'qr' ? await deps.getQr() : null });
  });
  app.get('/api/messages', guard, (_req, res) => res.json({ messages: deps.log.list() }));
  app.get('/api/senders', guard, (_req, res) => res.json(deps.senders.snapshot()));
  const act = (name, fn, missing = 404) => app.post('/api/senders/' + name, guard, async (req, res) => {
    const ok = await fn(req.body || {});
    res.status(ok ? 200 : missing).json(ok ? { ok: true } : { error: name === 'add' ? 'enter the number with country code, digits only' : 'not found' });
  });
  act('add', (b) => deps.senders.addNumber(b.phone), 400);
  act('approve', (b) => deps.senders.approve(String(b.key || '')));
  act('dismiss', (b) => deps.senders.dismiss(String(b.key || '')));
  act('remove', (b) => deps.senders.remove(String(b.key || '')));
  act('open', (b) => deps.senders.setOpen(b.open === true), 400);
  // Answer at once and work in the background, so the page never waits; it polls the status and shows the QR as soon as it exists.
  const background = (name, fn) => app.post(name, guard, (_req, res) => {
    res.json({ ok: true });
    Promise.resolve().then(() => fn && fn()).catch((e) => console.error(`${name} failed:`, e.message));
  });
  background('/api/logout', () => deps.logout());
  background('/api/connect', () => deps.connect && deps.connect());

  app.post('/send', guard, async (req, res) => {
    if (deps.getState().state !== 'ready') return res.status(503).json({ error: 'WhatsApp is not linked yet (open the bridge page and scan the QR)' });
    const { to, text, media } = req.body || {};
    if (!to || (!text && !media)) return res.status(400).json({ error: 'to and text are required' });
    let file;
    if (media) {
      const chk = checkOutMedia(media);
      if (!chk.ok) return res.status(400).json({ error: chk.error });
      file = chk.media;
    }
    try {
      const id = await deps.send(file ? { to, text: String(text || '').slice(0, 1000), media: file } : { to, text: String(text).slice(0, 4096) });
      res.json({ id });
    } catch (e) {
      res.status(e.status || 502).json({ error: String(e.message || 'send failed').slice(0, 200) });
    }
  });
  return app;
}

module.exports = { createServer };

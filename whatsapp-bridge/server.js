'use strict';
/** The bridge's web page and its small JSON API. No WhatsApp code here, so it can be tested without a phone. */
const path = require('node:path');
const express = require('express');
const { tokenOk } = require('./lib');

/**
 * deps: { token, getState(), getQr(), log (MessageLog), send({to,text}), logout() }
 * Only /health and the static page are open. Everything under /api and /send needs X-Bridge-Token.
 */
function createServer(deps) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '64kb' }));
  app.use((_req, res, next) => {
    res.set('Cache-Control', 'no-store');
    res.set('X-Content-Type-Options', 'nosniff');
    res.set('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'");
    next();
  });

  app.get('/health', (_req, res) => res.json({ ready: deps.getState().state === 'ready' }));
  app.get('/', (_req, res) => res.sendFile(path.join(__dirname, 'public', 'index.html')));

  const guard = (req, res, next) =>
    (tokenOk(req.get('X-Bridge-Token'), deps.token) ? next() : res.status(401).json({ error: 'token required' }));

  app.get('/api/status', guard, (_req, res) => res.json(deps.getState()));
  app.get('/api/qr', guard, async (_req, res) => {
    const st = deps.getState();
    res.json({ state: st.state, qr: st.state === 'qr' ? await deps.getQr() : null });
  });
  app.get('/api/messages', guard, (_req, res) => res.json({ messages: deps.log.list() }));
  app.post('/api/logout', guard, async (_req, res) => {
    try { await deps.logout(); res.json({ ok: true }); } catch (e) { res.status(500).json({ error: String(e.message).slice(0, 200) }); }
  });

  app.post('/send', guard, async (req, res) => {
    if (deps.getState().state !== 'ready') return res.status(503).json({ error: 'WhatsApp is not linked yet (open the bridge page and scan the QR)' });
    const { to, text } = req.body || {};
    if (!to || !text) return res.status(400).json({ error: 'to and text are required' });
    try {
      const id = await deps.send({ to, text: String(text).slice(0, 4096) });
      res.json({ id });
    } catch (e) {
      res.status(e.status || 502).json({ error: String(e.message || 'send failed').slice(0, 200) });
    }
  });
  return app;
}

module.exports = { createServer };

'use strict';
/**
 * KrishiPulse WhatsApp bridge (QR / WhatsApp Web mode).
 *
 *   farmer --WhatsApp--> [this bridge] --POST /bridge/inbound--> KrishiPulse API (Python)
 *   farmer <--WhatsApp-- [this bridge] <--POST /send----------- KrishiPulse API (Python)
 *
 * All decisions (answers, consent, free allowance / daily cap, queue) stay in the Python API.
 * This file only links the phone, receives messages and sends replies slowly, one at a time.
 *
 * UNOFFICIAL: WhatsApp Web automation is not allowed by WhatsApp's terms and the number can be banned.
 * Use a spare number, keep the allowlist on for demos, and never message people who did not write first.
 */
const express = require('express');
const qrcode = require('qrcode-terminal');
const { Client, LocalAuth } = require('whatsapp-web.js');
const { toChatId, parseAllowlist, shouldHandle, tokenOk, makeQueue, jitter } = require('./lib');

const PORT = Number(process.env.BRIDGE_PORT || 3001);
const TOKEN = process.env.WA_BRIDGE_TOKEN || '';
const API = (process.env.KP_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const ALLOW = parseAllowlist(process.env.BRIDGE_ALLOWLIST);
const MIN_GAP = Number(process.env.BRIDGE_MIN_GAP_MS || 4000);
const MAX_GAP = Number(process.env.BRIDGE_MAX_GAP_MS || 9000);

if (!TOKEN || TOKEN.length < 12) {
  console.error('Set WA_BRIDGE_TOKEN to a long random word (same value in the API window). Not starting.');
  process.exit(1);
}

let ready = false;
const client = new Client({
  authStrategy: new LocalAuth({ dataPath: '.wwebjs_auth' }), // session stays on this laptop; it is git-ignored
  puppeteer: { headless: true, args: ['--no-sandbox', '--disable-setuid-sandbox'] },
});

client.on('qr', (qr) => {
  ready = false;
  console.log('\nScan this QR with the SPARE phone: WhatsApp > Linked devices > Link a device\n');
  qrcode.generate(qr, { small: true });
});
client.on('authenticated', () => console.log('Linked.'));
client.on('auth_failure', (m) => console.error('Auth failed:', m));
client.on('ready', () => { ready = true; console.log('WhatsApp is ready. Allowlist:', ALLOW.size ? [...ALLOW].length + ' number(s)' : 'OFF (anyone who writes first)'); });
client.on('disconnected', (why) => { ready = false; console.error('Disconnected:', why); });

client.on('message', async (msg) => {
  if (!shouldHandle(msg, ALLOW)) return;
  const body = {
    id: msg.id && msg.id._serialized ? msg.id._serialized : String(msg.id),
    from: msg.from,
    text: msg.type === 'chat' ? msg.body : '',
    type: msg.type === 'chat' ? 'text' : 'other',
    timestamp: msg.timestamp,
  };
  try {
    const r = await fetch(`${API}/bridge/inbound`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Bridge-Token': TOKEN },
      body: JSON.stringify(body),
    });
    if (!r.ok) console.error('API refused the message:', r.status);
  } catch (e) {
    console.error('Could not reach the KrishiPulse API:', e.message);
  }
});

// One reply at a time, with a random pause, and a short "typing..." like a person.
const enqueue = makeQueue(async ({ to, text }) => {
  const chatId = toChatId(to);
  if (!chatId) throw Object.assign(new Error('bad number'), { status: 400 });
  if (ALLOW.size && !ALLOW.has(chatId.replace('@c.us', ''))) {
    throw Object.assign(new Error('number not in allowlist'), { status: 403 });
  }
  const chat = await client.getChatById(chatId);
  try { await chat.sendStateTyping(); } catch (_) { /* cosmetic */ }
  await new Promise((r) => setTimeout(r, jitter(800, 2200)));
  const sent = await client.sendMessage(chatId, text);
  try { await chat.clearState(); } catch (_) { /* cosmetic */ }
  return sent.id._serialized;
}, () => jitter(MIN_GAP, MAX_GAP));

const app = express();
app.use(express.json({ limit: '64kb' }));
app.use((req, res, next) => (tokenOk(req.get('X-Bridge-Token'), TOKEN) || req.path === '/health'
  ? next() : res.status(401).json({ error: 'token required' })));

app.get('/health', (_req, res) => res.json({ ready }));
app.post('/send', async (req, res) => {
  if (!ready) return res.status(503).json({ error: 'WhatsApp is not linked yet (scan the QR)' });
  const { to, text } = req.body || {};
  if (!to || !text) return res.status(400).json({ error: 'to and text are required' });
  try {
    const id = await enqueue({ to, text: String(text).slice(0, 4096) });
    res.json({ id });
  } catch (e) {
    res.status(e.status || 502).json({ error: String(e.message || 'send failed').slice(0, 200) });
  }
});

app.listen(PORT, '127.0.0.1', () => console.log(`Bridge listening on http://127.0.0.1:${PORT} (this laptop only)`));
client.initialize();

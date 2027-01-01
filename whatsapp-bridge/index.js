'use strict';
/**
 * KrishiPulse WhatsApp bridge (QR / WhatsApp Web mode).
 *
 *   farmer --WhatsApp--> [this bridge] --POST /bridge/inbound--> KrishiPulse API (Python)
 *   farmer <--WhatsApp-- [this bridge] <--POST /send----------- KrishiPulse API (Python)
 *
 * Open http://127.0.0.1:3001 in a browser: scan the QR there, see the link status and the live chat.
 * All decisions (answers, consent, free allowance / daily cap, queue) stay in the Python API.
 *
 * UNOFFICIAL: WhatsApp Web automation is not allowed by WhatsApp's terms and the number can be banned.
 * Use a spare number, keep the allowlist on for demos, and never message people who did not write first.
 */
const QRCode = require('qrcode');
const { Client, LocalAuth } = require('whatsapp-web.js');
const { toChatId, parseAllowlist, isPersonalChat, isAllowed, makeQueue, jitter, maskPhone, MessageLog, digits } = require('./lib');
const { createServer } = require('./server');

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

const log = new MessageLog(200);
let state = 'starting';   // starting | qr | authenticated | ready | disconnected
let qrRaw = null;
let me = null;
let client = null;
let restarting = false;
let ignored = 0;
let lastIgnored = '';

function noteIgnored(reason) {
  ignored += 1;
  lastIgnored = reason;
  console.log('Ignored a message: ' + reason);
}

function build() {
  client = new Client({
    authStrategy: new LocalAuth({ dataPath: '.wwebjs_auth' }), // the session stays on this laptop; it is git-ignored
    puppeteer: { headless: true, args: ['--no-sandbox', '--disable-setuid-sandbox'] },
  });
  client.on('qr', (qr) => { state = 'qr'; qrRaw = qr; me = null; });
  client.on('authenticated', () => { state = 'authenticated'; qrRaw = null; });
  client.on('auth_failure', (m) => { console.error('Auth failed:', m); state = 'disconnected'; });
  client.on('ready', () => {
    state = 'ready'; qrRaw = null;
    me = client.info && client.info.wid ? client.info.wid.user : null;
    console.log('WhatsApp is linked and ready.');
  });
  client.on('disconnected', (why) => {
    console.error('Disconnected:', why);
    state = 'disconnected'; me = null;
    setTimeout(() => restart(false).catch((e) => console.error('restart failed:', e.message)), 2000);
  });
  client.on('message', onMessage);
}

async function restart(doLogout) {
  if (restarting) return;
  restarting = true;
  try {
    if (doLogout) { try { await client.logout(); } catch (e) { console.error('logout:', e.message); } }
    try { await client.destroy(); } catch (_) { /* already closed */ }
    state = 'starting'; qrRaw = null; me = null;
    if (doLogout) log.clear();
    build();
    await client.initialize();
  } finally { restarting = false; }
}

async function onMessage(msg) {
  if (!isPersonalChat(msg)) return;   // groups, status updates and our own messages are never handled
  let phone = digits(msg.from);
  if (String(msg.from).endsWith('@lid')) {
    // Newer WhatsApp hides the number behind an internal id: ask WhatsApp for the real number.
    try {
      const c = await msg.getContact();
      phone = digits(c.number || (c.id && c.id.user) || '');
    } catch (e) { phone = ''; }
    if (!phone || phone === digits(msg.from)) {
      return noteIgnored('could not find the phone number of the sender (hidden by WhatsApp)');
    }
  }
  console.log(`Message received from ${maskPhone(phone)}`);
  if (!isAllowed(phone, ALLOW)) {
    return noteIgnored(`${maskPhone(phone)} is not in BRIDGE_ALLOWLIST`);
  }
  const from = `${phone}@c.us`;
  const body = {
    id: msg.id && msg.id._serialized ? msg.id._serialized : String(msg.id),
    from,
    text: msg.type === 'chat' ? msg.body : '',
    type: msg.type === 'chat' ? 'text' : 'other',
    timestamp: msg.timestamp,
  };
  log.add('in', from, msg.type === 'chat' ? msg.body : `[${msg.type}]`);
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
}

// One reply at a time, with a random pause, and a short "typing..." like a person.
const enqueue = makeQueue(async ({ to, text }) => {
  const chatId = toChatId(to);
  if (!chatId) throw Object.assign(new Error('bad number'), { status: 400 });
  if (ALLOW.size && !ALLOW.has(digits(chatId))) {
    throw Object.assign(new Error('number not in allowlist'), { status: 403 });
  }
  const chat = await client.getChatById(chatId);
  try { await chat.sendStateTyping(); } catch (_) { /* cosmetic */ }
  await new Promise((r) => setTimeout(r, jitter(800, 2200)));
  const sent = await client.sendMessage(chatId, text);
  try { await chat.clearState(); } catch (_) { /* cosmetic */ }
  log.add('out', chatId, text);
  return sent.id._serialized;
}, () => jitter(MIN_GAP, MAX_GAP));

const app = createServer({
  token: TOKEN,
  log,
  getState: () => ({
    state, linked: me ? maskPhone(me) : null, allowlist: ALLOW.size, api: API,
    sent24h: log.sentSince(24 * 3600 * 1000), ignored, lastIgnored, received: log.list().filter((m) => m.dir === 'in').length,
  }),
  getQr: async () => (qrRaw ? QRCode.toDataURL(qrRaw, { margin: 1, width: 320 }) : null),
  send: enqueue,
  logout: () => restart(true),
});

app.listen(PORT, '127.0.0.1', () => {
  console.log(`\nBridge page:  http://127.0.0.1:${PORT}   (open it in your browser, scan the QR there)\n`);
});
build();
client.initialize().catch((e) => console.error('WhatsApp failed to start:', e.message));

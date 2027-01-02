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
const fs = require('node:fs');
const path = require('node:path');
const QRCode = require('qrcode');
const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');
const {
  toChatId, parseAllowlist, isPersonalChat, makeQueue, jitter, maskPhone, MessageLog, digits,
  AllowStore, PendingSenders, SenderControl, classifyMedia,
} = require('./lib');
const { createServer } = require('./server');

const PORT = Number(process.env.BRIDGE_PORT || 3001);
const TOKEN = process.env.WA_BRIDGE_TOKEN || '';
const API = (process.env.KP_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
// Who may talk to the bot is managed on the bridge page (approve / add number). BRIDGE_ALLOWLIST only seeds it.
const allowed = new AllowStore(path.join('.wwebjs_auth', 'kp-allowed.json'), [...parseAllowlist(process.env.BRIDGE_ALLOWLIST)]);
const pending = new PendingSenders(20);
const chatIds = new Map();   // digits -> the chat id WhatsApp used (may be a hidden "@lid" id), so replies go to the same chat
const MIN_GAP = Number(process.env.BRIDGE_MIN_GAP_MS || 4000);
const MAX_GAP = Number(process.env.BRIDGE_MAX_GAP_MS || 9000);
const MAX_MEDIA = Number(process.env.BRIDGE_MAX_MEDIA_MB || 6) * 1000 * 1000;   // photos and PDFs bigger than this are skipped

if (!TOKEN || TOKEN.length < 12) {
  console.error('Set WA_BRIDGE_TOKEN to a long random word (same value in the API window). Not starting.');
  process.exit(1);
}

const log = new MessageLog(200);
let state = 'starting';   // starting | qr | authenticated | ready | disconnected
let stateSince = Date.now();
let loading = '';
let stuckRetries = 0;

function setState(next) {
  if (next !== state) { state = next; stateSince = Date.now(); }
  if (next === 'ready' || next === 'qr') { stuckRetries = 0; loading = ''; }
}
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
  const c = client = new Client({
    authStrategy: new LocalAuth({ dataPath: '.wwebjs_auth' }), // the session stays on this laptop; it is git-ignored
    puppeteer: { headless: true, args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--no-first-run', '--disable-extensions', '--disable-background-networking'] },
  });
  const mine = () => c === client;   // events from an old, replaced client are ignored
  client.on('loading_screen', (percent, message) => {
    if (!mine()) return;
    loading = `${percent}% ${message || ''}`.trim();
    console.log('Loading WhatsApp Web: ' + loading);
  });
  client.on('qr', (qr) => { if (mine()) { setState('qr'); qrRaw = qr; me = null; } });
  client.on('authenticated', () => { if (mine()) { setState('authenticated'); qrRaw = null; } });
  client.on('auth_failure', (m) => { if (!mine()) return; console.error('Auth failed:', m); setState('disconnected'); });
  client.on('ready', () => {
    if (!mine()) return;
    setState('ready'); qrRaw = null;
    me = client.info && client.info.wid ? client.info.wid.user : null;
    console.log('WhatsApp is linked and ready. Open the bridge page to approve who can talk to it.');
  });
  client.on('disconnected', (why) => {
    if (!mine() || restarting) return;   // we are already starting a new link on purpose
    console.error('Disconnected:', why);
    setState('disconnected'); me = null;
    setTimeout(() => restart(false).catch((e) => console.error('restart failed:', e.message)), 2000);
  });
  client.on('message', onMessage);
}

const within = (ms, p) => Promise.race([p, new Promise((r) => setTimeout(r, ms))]);   // never wait long for WhatsApp to answer

async function restart(doLogout) {
  if (restarting) return;
  restarting = true;
  try {
    setState('starting'); qrRaw = null; me = null;   // the page shows "getting a new QR" at once
    if (doLogout) { try { await within(4000, client.logout()); } catch (e) { console.error('logout:', e.message); } }
    try { await within(4000, client.destroy()); } catch (_) { /* already closed */ }
    if (doLogout) {
      log.clear();
      // forget the saved WhatsApp login only (not the approved-numbers file), so a fresh QR appears
      try { fs.rmSync(path.join('.wwebjs_auth', 'session'), { recursive: true, force: true, maxRetries: 6, retryDelay: 300 }); } catch (e) { console.error('could not clear the session:', e.message); }
    }
    build();
    await client.initialize();
  } finally { restarting = false; }
}

async function forwardToApi(body) {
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

async function deliverInbound(held) {
  log.add('in', held.body.from, held.body.type === 'text' ? held.body.text : `${held.label || '[not text]'}${held.body.text ? ' ' + held.body.text : ''}`);
  await forwardToApi(held.body);
}

/** The real phone number behind a hidden "@lid" id, or '' when WhatsApp will not say. */
async function resolvePhone(msg) {
  const lidDigits = digits(msg.from);
  try {
    const c = await msg.getContact();
    const viaServer = c && c.id && c.id.server === 'c.us' ? c.id.user : '';
    const d = digits((c && c.number) || viaServer);
    if (d && d !== lidDigits) return d;
  } catch (_) { /* try the next way */ }
  try {
    if (typeof client.getContactLidAndPhone === 'function') {
      const r = await client.getContactLidAndPhone([msg.from]);
      const d = digits(r && r[0] && (r[0].pn || r[0].phone));
      if (d && d !== lidDigits) return d;
    }
  } catch (_) { /* give up: the sender can still be approved on the page */ }
  return '';
}

/** Download a photo or PDF (only for approved senders) and add it to the message for the API. Nothing is saved to disk. */
async function attachMedia(msg, body) {
  try {
    body.media = classifyMedia(await msg.downloadMedia(), MAX_MEDIA);
  } catch (e) {
    console.error('Could not download the photo or file:', e.message);
    body.media = { skipped: 'download' };
  }
}

async function onMessage(msg) {
  if (!isPersonalChat(msg)) return;   // groups, status updates and our own messages are never handled
  const idDigits = digits(msg.from);
  const phone = String(msg.from).endsWith('@lid') ? await resolvePhone(msg) : idDigits;
  chatIds.set(idDigits, msg.from);
  if (phone) chatIds.set(phone, msg.from);
  const who = phone || idDigits;
  console.log(`Message received from ${maskPhone(who)}`);
  const isMedia = Boolean(msg.hasMedia) && (msg.type === 'image' || msg.type === 'document');
  const held = {
    text: msg.type === 'chat' ? msg.body : '',
    label: isMedia ? (msg.type === 'image' ? '[photo]' : '[file]') : '',
    body: {
      id: msg.id && msg.id._serialized ? msg.id._serialized : String(msg.id),
      from: `${who}@c.us`,
      text: msg.type === 'chat' || isMedia ? String(msg.body || '').slice(0, 500) : '',   // for a photo / file this is the caption
      type: msg.type === 'chat' ? 'text' : 'other',
      timestamp: msg.timestamp,
    },
  };
  if (!allowed.permits([phone, idDigits])) {
    pending.add(idDigits, held);       // waits on the page: click Approve and it is answered
    return noteIgnored(`${maskPhone(who)} is waiting for your approval on the bridge page`);
  }
  if (isMedia) await attachMedia(msg, held.body);
  await deliverInbound(held);
}

const senders = new SenderControl(allowed, pending, deliverInbound);

// One reply at a time, with a random pause, and a short "typing..." like a person.
const enqueue = makeQueue(async ({ to, text, media }) => {
  const d = digits(to);
  const chatId = chatIds.get(d) || toChatId(to);
  if (!chatId) throw Object.assign(new Error('bad number'), { status: 400 });
  if (!allowed.permits([d])) {
    throw Object.assign(new Error('number not approved on the bridge page'), { status: 403 });
  }
  const chat = await client.getChatById(chatId);
  try { await chat.sendStateTyping(); } catch (_) { /* cosmetic */ }
  await new Promise((r) => setTimeout(r, jitter(800, 2200)));
  const pdf = media && media.mime === 'application/pdf';
  const sent = media
    ? await client.sendMessage(chatId, new MessageMedia(media.mime, media.data, media.filename),
      { caption: text || undefined, sendMediaAsDocument: pdf })
    : await client.sendMessage(chatId, text);
  try { await chat.clearState(); } catch (_) { /* cosmetic */ }
  log.add('out', d, media ? `${pdf ? '[file]' : '[photo]'} ${text || ''}`.trim() : text);   // same key as the incoming message, so both sit in one conversation
  return sent.id._serialized;
}, () => jitter(MIN_GAP, MAX_GAP));

const app = createServer({
  token: TOKEN,
  log,
  senders,
  getState: () => ({
    state, linked: me ? maskPhone(me) : null, allowlist: allowed.size, open: allowed.open, api: API,
    sent24h: log.sentSince(24 * 3600 * 1000), ignored, lastIgnored,
    loading, waitedSec: Math.round((Date.now() - stateSince) / 1000), received: log.list().filter((m) => m.dir === 'in').length,
  }),
  getQr: async () => (qrRaw ? QRCode.toDataURL(qrRaw, { margin: 1, width: 320 }) : null),
  send: enqueue,
  logout: () => restart(true),
  connect: () => (state === 'ready' ? undefined : restart(false)),
});

app.listen(PORT, '127.0.0.1', () => {
  console.log(`\nBridge page:  http://127.0.0.1:${PORT}   (open it in your browser, scan the QR there)\n`);
});
// If WhatsApp Web never finishes loading, try again by itself, then suggest "Start over" on the page.
setInterval(() => {
  const waiting = state === 'authenticated' || state === 'starting';
  if (!waiting || restarting || Date.now() - stateSince < 120000) return;
  if (stuckRetries >= 3) return;
  stuckRetries += 1;
  console.log(`Still loading after 2 minutes. Trying again (${stuckRetries} of 3)...`);
  restart(false).catch((e) => console.error('retry failed:', e.message));
}, 15000).unref();

build();
client.initialize().catch((e) => console.error('WhatsApp failed to start:', e.message));

'use strict';
// Pure helpers (no WhatsApp, no network) so they can be tested without a phone.
const crypto = require('node:crypto');
const fs = require('node:fs');
const nodePath = require('node:path');

/** Digits only: "+91 98765-43210" -> "919876543210". */
function digits(value) {
  return String(value || '').replace(/\D/g, '');
}

/** "919876543210" -> "919876543210@c.us". Returns null if it does not look like a phone number. */
function toChatId(phone) {
  const d = digits(phone);
  return /^\d{7,15}$/.test(d) ? `${d}@c.us` : null;
}

/** Comma separated list of allowed numbers -> Set of digit strings. Empty set = nobody is filtered. */
function parseAllowlist(text) {
  return new Set(String(text || '').split(',').map(digits).filter(Boolean));
}

/** One-to-one chat from another person. Newer WhatsApp may hide the number behind an "@lid" id. */
function isPersonalChat(msg) {
  if (!msg || msg.fromMe) return false;
  const from = String(msg.from || '');
  return from.endsWith('@c.us') || from.endsWith('@lid');
}

/** Empty allowlist = anyone who writes first. Otherwise only the listed numbers. */
function isAllowed(phone, allow) {
  return !allow || allow.size === 0 || allow.has(digits(phone));
}

/**
 * Should the bridge forward this incoming message to the API? (Used when the number is already known.)
 * Only one-to-one chats from other people. Never groups, status updates, broadcast lists or our own messages.
 * For an "@lid" sender the real number must be looked up first, so the allowlist is checked after that.
 */
function shouldHandle(msg, allow) {
  if (!isPersonalChat(msg)) return false;
  if (String(msg.from).endsWith('@lid')) return true;
  return isAllowed(msg.from, allow);
}

/** Constant-time token comparison. */
function tokenOk(given, expected) {
  if (!expected || !given) return false;
  const a = Buffer.from(String(given));
  const b = Buffer.from(String(expected));
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

/**
 * One-at-a-time send queue with a pause between sends. The pause is the safety feature: a number that
 * replies instantly and constantly looks like a bot. `gap()` gives the pause in ms, `sleep` is injectable.
 */
function makeQueue(send, gap, sleep) {
  const wait = sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
  let tail = Promise.resolve();
  let lastAt = 0;
  return function enqueue(job) {
    const run = tail.then(async () => {
      const since = Date.now() - lastAt;
      const need = gap() - since;
      if (lastAt && need > 0) await wait(need);
      try {
        return await send(job);
      } finally {
        lastAt = Date.now();
      }
    });
    tail = run.catch(() => {});  // one failed send must not block the next ones
    return run;
  };
}

/** Random pause between minMs and maxMs. */
function jitter(minMs, maxMs, rnd = Math.random) {
  const lo = Math.max(0, Math.min(minMs, maxMs));
  const hi = Math.max(minMs, maxMs);
  return Math.round(lo + rnd() * (hi - lo));
}

/** "919876543210" -> "•••• 3210": the screen never shows a full number. */
function maskPhone(phone) {
  const d = digits(phone);
  return d.length >= 4 ? `\u2022\u2022\u2022\u2022 ${d.slice(-4)}` : '\u2022\u2022\u2022\u2022';
}

/** Short stable id for grouping a conversation without keeping the number. */
function contactKey(phone) {
  return crypto.createHash('sha256').update('kp-bridge:' + digits(phone)).digest('hex').slice(0, 10);
}

/** The last N messages, kept in memory only (gone when the bridge stops). Numbers are stored masked. */
class MessageLog {
  constructor(max = 200, clock = () => Date.now()) {
    this.max = max;
    this.clock = clock;
    this.items = [];
  }
  add(dir, phone, text, extra = {}) {
    const item = {
      t: this.clock(), dir: dir === 'out' ? 'out' : 'in', key: contactKey(phone), who: maskPhone(phone),
      text: String(text || '').slice(0, 500), ...extra,
    };
    this.items.push(item);
    if (this.items.length > this.max) this.items.splice(0, this.items.length - this.max);
    return item;
  }
  list() { return this.items.slice(); }
  sentSince(ms) { return this.items.filter((i) => i.dir === 'out' && i.ok !== false && i.t >= this.clock() - ms).length; }
  clear() { this.items = []; }
}

/** Who may talk to the bot. Saved in a git-ignored file so approvals survive a restart. */
class AllowStore {
  constructor(file = null, seed = []) {
    this.file = file;
    this.ids = new Set();
    this.open = false;
    if (file) {
      try {
        const j = JSON.parse(fs.readFileSync(file, 'utf8'));
        (j.ids || []).forEach((i) => { const d = digits(i); if (/^\d{7,20}$/.test(d)) this.ids.add(d); });
        this.open = !!j.open;
      } catch (_) { /* first run */ }
    }
    seed.forEach((i) => { const d = digits(i); if (/^\d{7,20}$/.test(d)) this.ids.add(d); });  // junk like "91" is dropped
    this._save();
  }
  _save() {
    if (!this.file) return;
    try {
      fs.mkdirSync(nodePath.dirname(this.file), { recursive: true });
      fs.writeFileSync(this.file, JSON.stringify({ ids: [...this.ids], open: this.open }));
    } catch (_) { /* cosmetic: approvals just will not survive a restart */ }
  }
  permits(ids) { return this.open || ids.some((i) => this.ids.has(digits(i))); }
  add(id) {
    const d = digits(id);
    if (!/^\d{7,20}$/.test(d)) return false;
    this.ids.add(d); this._save(); return true;
  }
  removeByKey(key) {
    for (const i of this.ids) {
      if (contactKey(i) === key) { this.ids.delete(i); this._save(); return true; }
    }
    return false;
  }
  setOpen(b) { this.open = !!b; this._save(); }
  list() { return [...this.ids].map((i) => ({ key: contactKey(i), who: maskPhone(i) })); }
  get size() { return this.ids.size; }
}

/** Senders who wrote in but are not approved yet. Keeps their latest message so it is answered on approval. */
class PendingSenders {
  constructor(max = 20, clock = () => Date.now()) { this.max = max; this.clock = clock; this.map = new Map(); }
  add(id, held) {
    const d = digits(id);
    this.map.delete(d);
    this.map.set(d, { id: d, at: this.clock(), held });
    while (this.map.size > this.max) this.map.delete(this.map.keys().next().value);
  }
  list() {
    return [...this.map.values()].reverse().map((p) => ({
      key: contactKey(p.id), who: maskPhone(p.id), preview: String((p.held && p.held.text) || '').slice(0, 80), at: p.at,
    }));
  }
  takeByKey(key) {
    for (const [d, p] of this.map) {
      if (contactKey(d) === key) { this.map.delete(d); return p; }
    }
    return null;
  }
  remove(id) { this.map.delete(digits(id)); }
}

/** What the page's buttons do. `forward(held)` sends a held message on to the API once its sender is approved. */
class SenderControl {
  constructor(allow, pending, forward = null) { this.allow = allow; this.pending = pending; this.forward = forward; }
  snapshot() { return { allowed: this.allow.list(), pending: this.pending.list(), open: this.allow.open }; }
  addNumber(phone) {
    const d = digits(phone);
    if (!/^\d{7,15}$/.test(d)) return false;
    this.allow.add(d); this.pending.remove(d); return true;
  }
  async approve(key) {
    const p = this.pending.takeByKey(key);
    if (!p) return false;
    this.allow.add(p.id);
    if (p.held && this.forward) await this.forward(p.held);
    return true;
  }
  dismiss(key) { return !!this.pending.takeByKey(key); }
  remove(key) { return this.allow.removeByKey(key); }
  setOpen(b) { this.allow.setOpen(b); return true; }
}

const MEDIA_OK = new Set(['image/jpeg', 'image/png', 'image/webp', 'application/pdf']);

/** What to forward for a downloaded photo / file: the file itself, or a note saying why it is skipped. */
function classifyMedia(m, maxBytes) {
  if (!m || !m.data) return { skipped: 'download' };
  const mime = String(m.mimetype || '').split(';')[0].trim().toLowerCase();
  if (!MEDIA_OK.has(mime)) return { skipped: 'unsupported' };
  if (Math.floor(String(m.data).length * 3 / 4) > maxBytes) return { skipped: 'too_big' };
  return { mime, data: m.data, filename: String(m.filename || '').slice(0, 120) };
}

const OUT_MIME = { 'image/png': 'png', 'image/jpeg': 'jpg', 'application/pdf': 'pdf' };
const MAX_OUT_BYTES = 3 * 1024 * 1024;
/** Check a picture or PDF that the API wants to send out. Returns { ok, media } or { ok: false, error }. */
function checkOutMedia(m, maxBytes = MAX_OUT_BYTES) {
  if (!m || typeof m !== 'object') return { ok: false, error: 'media must be an object' };
  const ext = OUT_MIME[m.mime];
  if (!ext) return { ok: false, error: 'only PNG, JPEG or PDF files can be sent' };
  const data = typeof m.data === 'string' ? m.data.replace(/\s+/g, '') : '';
  if (!data || !/^[A-Za-z0-9+/]+={0,2}$/.test(data)) return { ok: false, error: 'media data must be base64' };
  if (Math.floor((data.length * 3) / 4) > maxBytes) return { ok: false, error: 'file is too big to send' };
  const base = String(m.filename || '').replace(/[^A-Za-z0-9._-]/g, '_').slice(0, 80);
  const filename = base && /\.[A-Za-z0-9]{2,4}$/.test(base) ? base : `krishipulse.${ext}`;
  return { ok: true, media: { mime: m.mime, data, filename } };
}

module.exports = { checkOutMedia, classifyMedia, AllowStore, PendingSenders, SenderControl, digits, toChatId, parseAllowlist, isPersonalChat, isAllowed, shouldHandle, tokenOk, makeQueue, jitter, maskPhone, contactKey, MessageLog };

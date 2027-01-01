'use strict';
// Pure helpers (no WhatsApp, no network) so they can be tested without a phone.
const crypto = require('node:crypto');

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

/**
 * Should the bridge forward this incoming message to the API?
 * Only one-to-one chats from other people. Never groups, status updates, broadcast lists or our own messages.
 */
function shouldHandle(msg, allow) {
  if (!msg || msg.fromMe) return false;
  const from = String(msg.from || '');
  if (!from.endsWith('@c.us')) return false;
  if (allow && allow.size > 0 && !allow.has(digits(from))) return false;
  return true;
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

module.exports = { digits, toChatId, parseAllowlist, shouldHandle, tokenOk, makeQueue, jitter };

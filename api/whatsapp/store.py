"""SQLite persistence (stdlib only): farmers, messages, alert rules, settings, usage events.

One connection per call (WAL mode) keeps it safe across FastAPI worker threads. Timestamps are
ISO-8601 UTC strings. Migrations are an ordered list; `schema_version` records what has run.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# Inbound statuses
RECEIVED, ANSWERED, DUPLICATE = "RECEIVED", "ANSWERED", "DUPLICATE"
QUEUED_LIMIT, QUEUED_WINDOW = "QUEUED_DUE_TO_LIMIT", "QUEUED_OUTSIDE_WINDOW"
SEND_FAILED, RATE_LIMITED, OPTED_OUT = "SEND_FAILED", "RATE_LIMITED", "OPTED_OUT"
CANCELLED, EXPIRED, SUPERSEDED, NO_REPLY = "CANCELLED", "EXPIRED", "SUPERSEDED", "NO_REPLY_NEEDED"
QUEUED_STATUSES = (QUEUED_LIMIT, QUEUED_WINDOW)
# Outbound statuses
PENDING, SENT, DELIVERED, READ, FAILED, DRY_RUN = "PENDING", "SENT", "DELIVERED", "READ", "FAILED", "DRY_RUN"
COUNTED_STATUSES = (SENT, DELIVERED, READ)  # accepted by Meta and not failed

MIGRATIONS = [
    """
    CREATE TABLE farmers (
      id TEXT PRIMARY KEY, phone TEXT NOT NULL UNIQUE, language TEXT NOT NULL DEFAULT 'en',
      district TEXT DEFAULT '', village TEXT DEFAULT '', crops TEXT DEFAULT '[]', mandis TEXT DEFAULT '[]',
      quantity REAL, consent_at TEXT, opted_out INTEGER NOT NULL DEFAULT 0, opted_out_at TEXT,
      flow TEXT DEFAULT '', daily_summary INTEGER NOT NULL DEFAULT 0, last_inbound_at TEXT,
      limit_notice_period TEXT DEFAULT '', created_at TEXT NOT NULL);
    CREATE TABLE inbound (
      wamid TEXT PRIMARY KEY, farmer_id TEXT NOT NULL, msg_type TEXT NOT NULL, text TEXT DEFAULT '',
      language TEXT DEFAULT 'en', intent TEXT DEFAULT '', via_voice INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL, received_at TEXT NOT NULL, processed_at TEXT, retries INTEGER NOT NULL DEFAULT 0,
      error TEXT DEFAULT '', fingerprint TEXT DEFAULT '');
    CREATE INDEX inbound_status ON inbound(status, received_at);
    CREATE INDEX inbound_farmer ON inbound(farmer_id, received_at);
    CREATE TABLE outbound (
      id INTEGER PRIMARY KEY AUTOINCREMENT, wamid TEXT UNIQUE, farmer_id TEXT NOT NULL,
      in_reply_to TEXT UNIQUE, kind TEXT NOT NULL, text TEXT DEFAULT '', payload TEXT DEFAULT '',
      category TEXT NOT NULL DEFAULT 'service', status TEXT NOT NULL, error TEXT DEFAULT '',
      attempts INTEGER NOT NULL DEFAULT 0, billable INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL, sent_at TEXT, delivered_at TEXT, read_at TEXT, failed_at TEXT);
    CREATE INDEX outbound_status ON outbound(status, created_at);
    CREATE INDEX outbound_farmer ON outbound(farmer_id, created_at);
    CREATE TABLE alert_rules (
      id INTEGER PRIMARY KEY AUTOINCREMENT, farmer_id TEXT NOT NULL, kind TEXT NOT NULL, crop TEXT NOT NULL,
      market TEXT NOT NULL, threshold REAL NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL);
    CREATE TABLE alert_deliveries (farmer_id TEXT NOT NULL, key TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY (farmer_id, key));
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE usage_events (period TEXT NOT NULL, threshold INTEGER NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY (period, threshold));
    """,
]

FARMER_FIELDS = {"language", "district", "village", "crops", "mandis", "quantity", "consent_at", "opted_out",
                 "opted_out_at", "flow", "daily_summary", "last_inbound_at", "limit_notice_period"}
INBOUND_FIELDS = {"status", "processed_at", "retries", "error", "intent", "language", "text"}
OUTBOUND_FIELDS = {"wamid", "status", "error", "attempts", "billable", "sent_at", "delivered_at", "read_at",
                   "failed_at", "text", "payload", "category"}


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def parse_iso(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def farmer_id(phone: str, salt: str) -> str:
    """Stable pseudonymous id; the dashboard and logs show this, not the phone number."""
    return hashlib.sha256(f"{salt}:{phone}".encode()).hexdigest()[:16]


def mask_phone(phone: str) -> str:
    p = str(phone or "")
    return p if len(p) <= 6 else p[:3] + "*" * (len(p) - 7) + p[-4:]


class Store:
    def __init__(self, path: str | Path, salt: str = "change-me"):
        self.path, self.salt = str(path), salt
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def migrate(self) -> int:
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
            row = c.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
            current = row["v"] or 0
            for i, script in enumerate(MIGRATIONS[current:], start=current + 1):
                c.executescript(script)
                c.execute("INSERT INTO schema_version(version) VALUES (?)", (i,))
            return len(MIGRATIONS)

    def _q(self, sql, args=()):
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def _x(self, sql, args=()):
        with self._conn() as c:
            return c.execute(sql, args).rowcount

    # ---- farmers ------------------------------------------------------
    @staticmethod
    def _farmer(row: dict | None):
        if row:
            row["crops"], row["mandis"] = json.loads(row["crops"] or "[]"), json.loads(row["mandis"] or "[]")
        return row

    def get_farmer(self, fid: str):
        rows = self._q("SELECT * FROM farmers WHERE id=?", (fid,))
        return self._farmer(rows[0]) if rows else None

    def get_or_create_farmer(self, phone: str, language: str, now: datetime):
        """Return (farmer, created). The phone number comes only from the verified webhook."""
        fid = farmer_id(phone, self.salt)
        with self._conn() as c:
            cur = c.execute("INSERT OR IGNORE INTO farmers(id, phone, language, created_at) VALUES (?,?,?,?)",
                            (fid, phone, language, iso(now)))
            created = cur.rowcount == 1
        return self.get_farmer(fid), created

    def update_farmer(self, fid: str, **fields):
        bad = set(fields) - FARMER_FIELDS
        if bad:
            raise ValueError(f"unknown farmer fields: {sorted(bad)}")
        if not fields:
            return
        for k in ("crops", "mandis"):
            if k in fields:
                fields[k] = json.dumps(list(fields[k]), ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._x(f"UPDATE farmers SET {sets} WHERE id=?", (*fields.values(), fid))

    def farmer_phone(self, fid: str) -> str | None:
        rows = self._q("SELECT phone FROM farmers WHERE id=?", (fid,))
        return rows[0]["phone"] if rows else None

    def list_farmers(self, only_active=False):
        sql = "SELECT * FROM farmers" + (" WHERE opted_out=0" if only_active else "") + " ORDER BY created_at"
        return [self._farmer(r) for r in self._q(sql)]

    def delete_farmer(self, fid: str):
        """Erase a farmer's personal data (right to erasure). Message rows keep only the pseudonymous id."""
        self._x("DELETE FROM alert_rules WHERE farmer_id=?", (fid,))
        self._x("UPDATE inbound SET text='' WHERE farmer_id=?", (fid,))
        self._x("UPDATE outbound SET text='', payload='' WHERE farmer_id=?", (fid,))
        self._x("DELETE FROM farmers WHERE id=?", (fid,))

    # ---- inbound ------------------------------------------------------
    def insert_inbound(self, wamid, fid, msg_type, text, language, via_voice, received_at: datetime) -> bool:
        """True if newly stored, False if this wamid was already seen (duplicate webhook)."""
        return self._x("INSERT OR IGNORE INTO inbound(wamid, farmer_id, msg_type, text, language, via_voice, status,"
                       " received_at) VALUES (?,?,?,?,?,?,?,?)",
                       (wamid, fid, msg_type, text, language, int(via_voice), RECEIVED, iso(received_at))) == 1

    def get_inbound(self, wamid: str):
        rows = self._q("SELECT * FROM inbound WHERE wamid=?", (wamid,))
        return rows[0] if rows else None

    def set_inbound(self, wamid: str, **fields):
        bad = set(fields) - INBOUND_FIELDS
        if bad:
            raise ValueError(f"unknown inbound fields: {sorted(bad)}")
        sets = ", ".join(f"{k}=?" for k in fields)
        self._x(f"UPDATE inbound SET {sets} WHERE wamid=?", (*fields.values(), wamid))

    def list_inbound(self, statuses=None, limit=200, newest_first=False, farmer=None):
        where, args = [], []
        if statuses:
            where.append(f"status IN ({','.join('?' * len(statuses))})")
            args += list(statuses)
        if farmer:
            where.append("farmer_id=?")
            args.append(farmer)
        sql = "SELECT * FROM inbound" + (" WHERE " + " AND ".join(where) if where else "")
        sql += f" ORDER BY received_at {'DESC' if newest_first else 'ASC'} LIMIT ?"
        return self._q(sql, (*args, limit))

    def count_recent_inbound(self, fid: str, since: datetime) -> int:
        return self._q("SELECT COUNT(*) AS n FROM inbound WHERE farmer_id=? AND received_at>=?",
                       (fid, iso(since)))[0]["n"]

    # ---- outbound -----------------------------------------------------
    def create_outbound(self, fid, kind, text, payload, category, status, created: datetime, in_reply_to=None):
        """Insert an outbound row. Returns its id, or None if a reply to `in_reply_to` already exists."""
        with self._conn() as c:
            cur = c.execute("INSERT OR IGNORE INTO outbound(farmer_id, in_reply_to, kind, text, payload, category,"
                            " status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                            (fid, in_reply_to, kind, text, json.dumps(payload, ensure_ascii=False), category,
                             status, iso(created)))
            return cur.lastrowid if cur.rowcount == 1 else None

    def get_outbound(self, oid: int):
        rows = self._q("SELECT * FROM outbound WHERE id=?", (oid,))
        return rows[0] if rows else None

    def outbound_for_reply(self, wamid: str):
        rows = self._q("SELECT * FROM outbound WHERE in_reply_to=?", (wamid,))
        return rows[0] if rows else None

    def update_outbound(self, oid: int, **fields):
        bad = set(fields) - OUTBOUND_FIELDS
        if bad:
            raise ValueError(f"unknown outbound fields: {sorted(bad)}")
        if "payload" in fields and not isinstance(fields["payload"], str):
            fields["payload"] = json.dumps(fields["payload"], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._x(f"UPDATE outbound SET {sets} WHERE id=?", (*fields.values(), oid))

    def delete_outbound(self, oid: int):
        self._x("DELETE FROM outbound WHERE id=?", (oid,))

    def list_outbound(self, statuses=None, limit=200, newest_first=False, farmer=None, kind=None):
        where, args = [], []
        if statuses:
            where.append(f"status IN ({','.join('?' * len(statuses))})")
            args += list(statuses)
        if farmer:
            where.append("farmer_id=?")
            args.append(farmer)
        if kind:
            where.append("kind=?")
            args.append(kind)
        sql = "SELECT * FROM outbound" + (" WHERE " + " AND ".join(where) if where else "")
        sql += f" ORDER BY created_at {'DESC' if newest_first else 'ASC'} LIMIT ?"
        return self._q(sql, (*args, limit))

    def apply_delivery_status(self, wamid: str, status: str, ts: datetime, error: str = "") -> bool:
        """Apply a Meta status webhook. Statuses only move forward: SENT < DELIVERED < READ; FAILED is final."""
        rows = self._q("SELECT id, status FROM outbound WHERE wamid=?", (wamid,))
        if not rows:
            return False
        oid, cur = rows[0]["id"], rows[0]["status"]
        order = {SENT: 1, DELIVERED: 2, READ: 3}
        if status == FAILED:
            if cur in (DELIVERED, READ):
                return False
            self.update_outbound(oid, status=FAILED, failed_at=iso(ts), error=error[:300])
            return True
        if status in order and (cur not in order or order[status] > order[cur]) and cur != FAILED:
            col = {SENT: "sent_at", DELIVERED: "delivered_at", READ: "read_at"}[status]
            self.update_outbound(oid, status=status, **{col: iso(ts)})
            return True
        return False

    def proactive_count(self, fid: str, since: datetime) -> int:
        return self._q("SELECT COUNT(*) AS n FROM outbound WHERE farmer_id=? AND created_at>=? AND kind IN "
                       "('alert','summary') AND status NOT IN ('CANCELLED','EXPIRED','FAILED')",
                       (fid, iso(since)))[0]["n"]

    # ---- usage --------------------------------------------------------
    def period_stats(self, start: datetime, end: datetime) -> dict:
        """Verified usage in [start, end): computed from stored rows, not from a counter."""
        a, b = iso(start), iso(end)
        out = self._q(
            "SELECT "
            "SUM(CASE WHEN wamid IS NOT NULL AND status IN ('SENT','DELIVERED','READ') THEN 1 ELSE 0 END) AS counted,"
            "SUM(CASE WHEN status IN ('DELIVERED','READ') THEN 1 ELSE 0 END) AS delivered,"
            "SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed,"
            "SUM(CASE WHEN status='DRY_RUN' THEN 1 ELSE 0 END) AS dry_run,"
            "SUM(CASE WHEN billable=1 AND status IN ('SENT','DELIVERED','READ') THEN 1 ELSE 0 END) AS billable "
            "FROM outbound WHERE COALESCE(sent_at, created_at)>=? AND COALESCE(sent_at, created_at)<?", (a, b))[0]
        inbound = self._q("SELECT COUNT(*) AS n FROM inbound WHERE received_at>=? AND received_at<?", (a, b))[0]["n"]
        return {"counted": out["counted"] or 0, "delivered": out["delivered"] or 0, "failed": out["failed"] or 0,
                "dry_run": out["dry_run"] or 0, "billable": out["billable"] or 0, "incoming": inbound}

    def status_counts(self) -> dict:
        inb = {r["status"]: r["n"] for r in self._q("SELECT status, COUNT(*) AS n FROM inbound GROUP BY status")}
        out = {r["status"]: r["n"] for r in self._q("SELECT status, COUNT(*) AS n FROM outbound GROUP BY status")}
        return {"inbound": inb, "outbound": out}

    def daily_counts(self) -> list[dict]:
        """Aggregate, non-personal daily numbers (for the Databricks usage export)."""
        return self._q(
            "SELECT d AS date, SUM(inb) AS incoming, SUM(outb) AS outgoing, SUM(deliv) AS delivered, "
            "SUM(fail) AS failed, SUM(bill) AS billable_estimate FROM ("
            "SELECT substr(received_at,1,10) AS d, 1 AS inb, 0 AS outb, 0 AS deliv, 0 AS fail, 0 AS bill FROM inbound "
            "UNION ALL SELECT substr(created_at,1,10), 0, 1, CASE WHEN status IN ('DELIVERED','READ') THEN 1 ELSE 0 END, "
            "CASE WHEN status='FAILED' THEN 1 ELSE 0 END, billable FROM outbound WHERE status!='DRY_RUN') "
            "GROUP BY d ORDER BY d")

    def record_threshold(self, period: str, pct: int, now: datetime) -> bool:
        """True the first time a threshold is reached in a period."""
        return self._x("INSERT OR IGNORE INTO usage_events(period, threshold, created_at) VALUES (?,?,?)",
                       (period, pct, iso(now))) == 1

    def threshold_events(self, period: str) -> list[int]:
        return [r["threshold"] for r in self._q("SELECT threshold FROM usage_events WHERE period=? ORDER BY threshold",
                                                (period,))]

    # ---- alerts -------------------------------------------------------
    def add_rule(self, fid, kind, crop, market, threshold, now: datetime) -> int:
        with self._conn() as c:
            dup = c.execute("SELECT id FROM alert_rules WHERE farmer_id=? AND kind=? AND crop=? AND market=? AND "
                            "threshold=? AND active=1", (fid, kind, crop, market, threshold)).fetchone()
            if dup:
                return dup["id"]
            return c.execute("INSERT INTO alert_rules(farmer_id, kind, crop, market, threshold, created_at) "
                             "VALUES (?,?,?,?,?,?)", (fid, kind, crop, market, threshold, iso(now))).lastrowid

    def list_rules(self, fid=None, active_only=True):
        where, args = [], []
        if fid:
            where.append("farmer_id=?")
            args.append(fid)
        if active_only:
            where.append("active=1")
        return self._q("SELECT * FROM alert_rules" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id",
                       args)

    def deactivate_rules(self, fid: str, rule_id: int | None = None) -> int:
        if rule_id is None:
            return self._x("UPDATE alert_rules SET active=0 WHERE farmer_id=? AND active=1", (fid,))
        return self._x("UPDATE alert_rules SET active=0 WHERE farmer_id=? AND id=?", (fid, rule_id))

    def claim_alert(self, fid: str, key: str, now: datetime) -> bool:
        """True if this alert key has not been created for this farmer before (de-duplication)."""
        return self._x("INSERT OR IGNORE INTO alert_deliveries(farmer_id, key, created_at) VALUES (?,?,?)",
                       (fid, key, iso(now))) == 1

    def release_alert(self, fid: str, key: str):
        self._x("DELETE FROM alert_deliveries WHERE farmer_id=? AND key=?", (fid, key))

    # ---- settings -----------------------------------------------------
    def get_setting(self, key: str):
        rows = self._q("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else None

    def set_setting(self, key: str, value):
        self._x("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))

    def all_settings(self) -> dict:
        return {r["key"]: json.loads(r["value"]) for r in self._q("SELECT key, value FROM settings")}

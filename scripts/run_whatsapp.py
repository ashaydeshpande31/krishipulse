#!/usr/bin/env python
"""Run the KrishiPulse WhatsApp assistant on this computer with ONE command.

    python scripts/run_whatsapp.py            # API + WhatsApp QR bridge, opens the bridge page
    python scripts/run_whatsapp.py --app      # ... and the Streamlit app too (http://localhost:8501)

What it does, so nothing is hidden:
  1. checks Python packages and Node.js (and installs what is missing: pip, then `npm install` once),
  2. makes random secrets for this run (nothing is stored in the repository),
  3. starts the KrishiPulse API on 127.0.0.1:8010 and the QR bridge on 127.0.0.1:3001 (both only reachable from this computer),
  4. opens http://127.0.0.1:3001 where you scan the QR with a SPARE WhatsApp number.
Press Ctrl+C to stop everything.

Unofficial: the QR link uses WhatsApp Web automation, which WhatsApp's terms do not allow, so the number can be banned.
Use a spare number, keep the approvals on, and never message people who did not write to you first.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "whatsapp-bridge"
API_PORT, BRIDGE_PORT, APP_PORT = 8010, 3001, 8501
REQUIRED = {"fastapi": "fastapi", "uvicorn": "uvicorn", "requests": "requests", "pandas": "pandas", "numpy": "numpy",
            "matplotlib": "matplotlib"}


def say(msg: str = ""):
    print(msg, flush=True)


def port_busy(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def local_salt(root: Path = ROOT) -> str:
    """A random salt for hashing phone numbers, made once and kept in .krishipulse/ (which git ignores)."""
    path = root / ".krishipulse" / "phone_salt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(16), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def build_env(base: dict | None = None, root: Path = ROOT) -> dict:
    """Environment for the API and the bridge. Secrets are random for each run unless you already set them."""
    env = dict(os.environ if base is None else base)
    env.setdefault("WA_BRIDGE_TOKEN", secrets.token_urlsafe(24))
    env.setdefault("KP_ADMIN_TOKEN", secrets.token_urlsafe(24))
    env.setdefault("WA_PHONE_SALT", local_salt(root))
    env.update({"WA_TRANSPORT": "bridge", "WA_BRIDGE_URL": f"http://127.0.0.1:{BRIDGE_PORT}",
                "KP_API_URL": f"http://127.0.0.1:{API_PORT}", "WA_LIVE_SEND": "true"})
    env.setdefault("WA_DAILY_CAP", "20")
    env["PYTHONPATH"] = os.pathsep.join([str(root / "app"), str(root / "src"), env.get("PYTHONPATH", "")]).strip(os.pathsep)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def missing_packages() -> list[str]:
    return [pip for mod, pip in REQUIRED.items() if importlib.util.find_spec(mod) is None]


def ensure_python_packages():
    missing = missing_packages()
    if not missing:
        return
    say(f"Installing Python packages: {', '.join(missing)} ...")
    r = subprocess.run([sys.executable, "-m", "pip", "install", *missing])
    if r.returncode != 0 or missing_packages():
        sys.exit(f"Could not install {', '.join(missing_packages() or missing)}. Try: python -m pip install -r requirements-whatsapp.txt")


def ensure_node() -> tuple[str, str]:
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        sys.exit("Node.js 18 or newer is needed for the WhatsApp QR bridge. Install it from https://nodejs.org (LTS), "
                 "then open a NEW terminal and run this again.")
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    try:
        major = int(out.split(".")[0])
    except ValueError:
        major = 0
    if major < 18:
        sys.exit(f"Node.js {out or '?'} is too old. Install Node.js 18 or newer from https://nodejs.org")
    if not (BRIDGE / "node_modules" / "whatsapp-web.js").exists():
        say("First run: installing the bridge (npm install). This downloads a small browser for WhatsApp Web, "
            "about 150 MB, and can take a few minutes ...")
        r = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=BRIDGE)
        if r.returncode != 0:
            sys.exit("npm install failed. Check your internet connection and try again.")
    return node, npm


def pump(proc: subprocess.Popen, tag: str):
    for line in proc.stdout:
        say(f"[{tag}] {line.rstrip()}")


def start(cmd: list[str], tag: str, cwd: Path, env: dict) -> subprocess.Popen:
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", bufsize=1)
    threading.Thread(target=pump, args=(p, tag), daemon=True).start()
    return p


def stop(p: subprocess.Popen):
    if p.poll() is not None:
        return
    if os.name == "nt":   # also ends the browser the bridge started
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.terminate()
    try:
        p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()


def wait_http(url: str, proc: subprocess.Popen, seconds: int = 90) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except Exception:
            time.sleep(0.6)
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the KrishiPulse WhatsApp assistant locally (API + QR bridge).")
    ap.add_argument("--app", action="store_true", help="also start the Streamlit app on http://localhost:8501")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    say("KrishiPulse WhatsApp assistant - local run")
    ensure_python_packages()
    node, _ = ensure_node()
    busy = [f"{n} (port {p})" for n, p in (("API", API_PORT), ("bridge", BRIDGE_PORT)) + ((("app", APP_PORT),) if args.app else ())
            if port_busy(p)]
    if busy:
        sys.exit(f"Already running or in use: {', '.join(busy)}. Close the other window (or the old run) and try again.")

    env = build_env()
    procs = []
    try:
        api = start([sys.executable, "-m", "uvicorn", "api.main:create_app", "--factory", "--host", "127.0.0.1",
                     "--port", str(API_PORT)], "api", ROOT, env)
        procs.append(api)
        if not wait_http(f"http://127.0.0.1:{API_PORT}/health", api):
            say("The API did not start. Read the [api] lines above for the reason.")
            return 1
        bridge = start([node, "index.js"], "bridge", BRIDGE, env)
        procs.append(bridge)
        if not wait_http(f"http://127.0.0.1:{BRIDGE_PORT}/health", bridge):
            say("The bridge did not start. Read the [bridge] lines above for the reason.")
            return 1
        if args.app:
            procs.append(start([sys.executable, "-m", "streamlit", "run", "app/main.py", "--server.port", str(APP_PORT),
                                "--server.headless", "true", "--browser.gatherUsageStats", "false"], "app", ROOT, env))
        page = f"http://127.0.0.1:{BRIDGE_PORT}"
        say("")
        say("=" * 64)
        say(f"  WhatsApp bridge page : {page}   <- scan the QR here")
        say(f"  KrishiPulse API      : http://127.0.0.1:{API_PORT}/health")
        if args.app:
            say(f"  Streamlit app        : http://localhost:{APP_PORT}")
        say("  On the SPARE phone: WhatsApp > Linked devices > Link a device.")
        say("  Then approve your own number on the page and send it: cotton price akola")
        say("  Unofficial link: the number can be banned. Use a spare number.")
        say("  Press Ctrl+C to stop.")
        say("=" * 64)
        if not args.no_browser:
            webbrowser.open(page)
        while all(p.poll() is None for p in procs):
            time.sleep(1)
        say("A part stopped by itself. Read the lines above, then run this again.")
        return 1
    except KeyboardInterrupt:
        say("\nStopping ...")
        return 0
    finally:
        for p in reversed(procs):
            stop(p)


if __name__ == "__main__":
    sys.exit(main())

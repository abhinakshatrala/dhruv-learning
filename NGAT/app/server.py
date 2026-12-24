#!/usr/bin/env python3
"""
Local server + macOS Apple Mail report sender for Dhruv's Personal Learning Plan.
Uses only Python 3 standard library (no pip installs required).
"""

import http.server
import json
import os
import smtplib
import socketserver
import subprocess
import sys
import webbrowser
from email.message import EmailMessage
from pathlib import Path

PORT = int(os.environ.get("STUDIO_PORT", "8765"))
ROOT_DIR = Path(__file__).resolve().parent.parent


def send_via_apple_mail(to_addr: str, subject: str, body: str) -> tuple[bool, str]:
    """Send an email silently through macOS Apple Mail via AppleScript."""
    if sys.platform != "darwin":
        return False, "Apple Mail is only available on macOS."

    script = r'''
on run argv
    set toAddr to item 1 of argv
    set subjText to item 2 of argv
    set bodyText to item 3 of argv
    tell application "Mail"
        set newMsg to make new outgoing message with properties {subject:subjText, content:bodyText & return & return, visible:false}
        tell newMsg
            make new to recipient at end of to recipients with properties {address:toAddr}
        end tell
        send newMsg
    end tell
end run
'''
    try:
        proc = subprocess.run(
            ["osascript", "-", to_addr, subject, body],
            input=script,
            text=True,
            capture_output=True,
            timeout=25,
        )
        if proc.returncode == 0:
            return True, "Sent via macOS Apple Mail."
        err = (proc.stderr or proc.stdout or "Unknown AppleScript error").strip()
        return False, f"Apple Mail error: {err}"
    except Exception as exc:
        return False, f"Failed to invoke Apple Mail: {exc}"


def send_via_smtp(to_addr: str, subject: str, body: str) -> tuple[bool, str]:
    """Optional SMTP fallback if SMTP_USER and SMTP_PASS env vars are set."""
    user = os.environ.get("SMTP_USER", "").strip()
    pwd = os.environ.get("SMTP_PASS", "").strip()
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    port = int(os.environ.get("SMTP_PORT", "465"))
    if not user or not pwd:
        return False, "SMTP credentials not configured."
    try:
        msg = EmailMessage()
        msg["From"] = user
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            server.login(user, pwd)
            server.send_message(msg)
        return True, f"Sent via SMTP ({host})."
    except Exception as exc:
        return False, f"SMTP error: {exc}"


class StudioHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def _send_json(self, code: int, payload: dict):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/health":
            self._send_json(200, {
                "ok": True,
                "platform": sys.platform,
                "mailMode": "smtp" if (os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS")) else "apple-mail"
            })
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/send-report":
            self._send_json(404, {"ok": False, "error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw)
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        to_addr = (payload.get("to") or "").strip()
        subject = (payload.get("subject") or "Dhruv's Personal Learning Plan — Progress Report").strip()
        body = (payload.get("body") or "").strip()

        if not to_addr or "@" not in to_addr:
            self._send_json(400, {"ok": False, "error": "Please enter a valid recipient email address."})
            return
        if not body:
            self._send_json(400, {"ok": False, "error": "Report body is empty."})
            return

        if os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS"):
            ok, msg = send_via_smtp(to_addr, subject, body)
        else:
            ok, msg = send_via_apple_mail(to_addr, subject, body)

        self._send_json(200 if ok else 500, {"ok": ok, "message": msg})


def main():
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", PORT), StudioHandler) as httpd:
        url = f"http://127.0.0.1:{PORT}/index.html"
        print(f"Dhruv's Personal Learning Plan running at {url}")
        print("Keep this window open while practicing so Mac Mail reports can send automatically.")
        print("Press Ctrl+C to stop.")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Local server + macOS Apple Mail report sender for Dhruv's Personal Learning Plan.
Uses only Python 3 standard library (no pip installs required).
"""

import http.server
import json
import os
import re
import smtplib
import socketserver
import subprocess
import sys
import webbrowser
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import unquote, urlsplit

PORT = int(os.environ.get("STUDIO_PORT", "8765"))
ROOT_DIR = Path(__file__).resolve().parent.parent
MAX_REQUEST_BODY = 256 * 1024  # 256 KB
ALLOWED_ORIGINS = {
    f"http://127.0.0.1:{PORT}",
    f"http://localhost:{PORT}",
}
EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


def is_valid_email(addr: str) -> bool:
    if not addr or len(addr) > 254 or "\r" in addr or "\n" in addr:
        return False
    return bool(EMAIL_RE.match(addr))


def has_dotfile_segment(raw_path: str) -> bool:
    """Return True if any decoded path segment starts with '.' (hidden/dotfile)."""
    parsed = urlsplit(raw_path).path
    decoded = unquote(parsed).replace("\\", "/")
    return any(seg.startswith(".") for seg in decoded.split("/") if seg)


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

    def list_directory(self, path):
        self._send_json(403, {"ok": False, "error": "Directory listing disabled."})
        return None

    def do_HEAD(self):
        if has_dotfile_segment(self.path):
            self.send_response(403)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        super().do_HEAD()

    def do_GET(self):
        req_path = urlsplit(self.path).path
        if req_path == "/api/health":
            self._send_json(200, {
                "ok": True,
                "platform": sys.platform,
                "mailMode": "smtp" if (os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS")) else "apple-mail"
            })
            return
        if has_dotfile_segment(self.path):
            self._send_json(403, {"ok": False, "error": "Forbidden."})
            return
        super().do_GET()

    def do_POST(self):
        req_path = urlsplit(self.path).path
        if req_path != "/api/send-report":
            self._send_json(404, {"ok": False, "error": "Not found"})
            return

        # CSRF protection: check Origin (if present) and require application/json
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in ALLOWED_ORIGINS:
            self._send_json(403, {"ok": False, "error": "Forbidden cross-origin request."})
            return

        content_type = (self.headers.get("Content-Type") or "").strip().lower()
        if not content_type.startswith("application/json"):
            self._send_json(415, {"ok": False, "error": "Content-Type must be application/json."})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Invalid Content-Length header."})
            return

        if length < 0:
            self._send_json(400, {"ok": False, "error": "Invalid Content-Length header."})
            return
        if length > MAX_REQUEST_BODY:
            self._send_json(413, {"ok": False, "error": "Request body too large (max 256 KB)."})
            return

        try:
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw)
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "error": "JSON payload must be an object."})
            return

        to_addr = str(payload.get("to") or "").strip()
        subject = str(payload.get("subject") or "Dhruv's Personal Learning Plan — Progress Report").replace("\r", " ").replace("\n", " ").strip()
        body = str(payload.get("body") or "").strip()

        if not is_valid_email(to_addr):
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

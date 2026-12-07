#!/usr/bin/env python3
"""Deploy the telegram Worker script via Cloudflare API.

Secret bindings are sent as {"type": "inherit", "name": ...} so their
stored values are carried forward; the D1 binding is sent as-is.
Usage: python3 deploy.py <script-file> [--dry-run]
"""
import json
import sys
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request

ACCT = "17a67f21cce404a500a43a600110e99f"
DB = "953d3fee-fd35-4786-9633-b938f0ecafa7"
BASE = "https://api.cloudflare.com/client/v4"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def main():
    script_file = sys.argv[1]
    dry = "--dry-run" in sys.argv
    code = open(script_file, "rb").read()
    metadata = {
        "main_module": "worker.js",
        "compatibility_date": "2025-11-27",
        "usage_model": "standard",
        "bindings": [
            {"type": "inherit", "name": "ADMIN_GROUP_ID"},
            {"type": "inherit", "name": "ADMIN_IDS"},
            {"type": "inherit", "name": "BOT_TOKEN"},
            {"type": "inherit", "name": "RECAPTCHA_SECRET_KEY"},
            {"type": "inherit", "name": "RECAPTCHA_SITE_KEY"},
            {"type": "d1", "name": "TG_BOT_DB", "id": DB},
            {"type": "inherit", "name": "TURNSTILE_SECRET_KEY"},
            {"type": "inherit", "name": "TURNSTILE_SITE_KEY"},
            {"type": "inherit", "name": "TELEGRAM_WEBHOOK_SECRET"},
            {"type": "inherit", "name": "WORKER_URL"},
            {"type": "ai", "name": "AI"},
        ],
    }
    boundary = "----cfdeploy" + uuid.uuid4().hex
    body = b""
    body += f"--{boundary}\r\n".encode()
    body += b'Content-Disposition: form-data; name="metadata"\r\n'
    body += b"Content-Type: application/json\r\n\r\n"
    body += json.dumps(metadata).encode() + b"\r\n"
    body += f"--{boundary}\r\n".encode()
    body += b'Content-Disposition: form-data; name="worker.js"; filename="worker.js"\r\n'
    body += b"Content-Type: application/javascript+module\r\n\r\n"
    body += code + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    if dry:
        print("dry-run, metadata:", json.dumps(metadata, indent=2))
        print("code bytes:", len(code))
        return
    url = f"{BASE}/accounts/{ACCT}/workers/scripts/telegram"
    req = urllib.request.Request(url, data=body, method="PUT")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    add_surrogate_to_request(req, "custom.cloudflare", allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as resp:
            print(resp.status)
            print(resp.read().decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code)
        print(e.read().decode())
        raise SystemExit(1)


if __name__ == "__main__":
    main()

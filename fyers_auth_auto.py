"""
FYERS AUTH MANAGER — FINAL (API v3, VPS + Flask SAFE)

- Ensures token.json exists and is valid
- Opens browser ONLY if token expired
- Safe to import from app.py
"""

import json
import time
import os
import threading
import webbrowser
from flask import Flask, request
from fyers_apiv3 import fyersModel

# ================= CONFIG =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE_DIR, "token.json")

APP_ID = os.getenv("FYERS_APP_ID") or "315QWOEYZ7-100"
SECRET_KEY = os.getenv("FYERS_SECRET_KEY") or "0VWFJ2SXTP"
REDIRECT_URI = "http://127.0.0.1:5050/callback"

TOKEN_EXPIRY_BUFFER = 60
LOGIN_TIMEOUT = 180
# =========================================

app = Flask(__name__)
_auth_code = None


# ---------- Token helpers ----------

def _save_token(resp):
    resp["created_at"] = time.time()
    with open(TOKEN_FILE, "w") as f:
        json.dump(resp, f, indent=4)
    print("💾 token.json updated")


def load_token():
    if not os.path.exists(TOKEN_FILE):
        return None
    with open(TOKEN_FILE, "r") as f:
        return json.load(f)


def is_token_valid(token):
    try:
        return (time.time() - token["created_at"]) < (
            token["expires_in"] - TOKEN_EXPIRY_BUFFER
        )
    except Exception:
        return False


# ---------- FYERS ----------

def _generate_token(auth_code):
    session = fyersModel.SessionModel(
        client_id=APP_ID,
        secret_key=SECRET_KEY,
        grant_type="authorization_code",
    )
    session.set_token(auth_code)
    resp = session.generate_token()

    if resp.get("s") != "ok":
        raise RuntimeError(f"FYERS token error: {resp}")

    _save_token(resp)
    return resp


# ---------- Flask callback ----------

@app.route("/callback")
def callback():
    global _auth_code
    _auth_code = request.args.get("auth_code")
    return "Login successful. You can close this tab."


def _run_flask():
    app.run(host="127.0.0.1", port=5050, debug=False, use_reloader=False)



# ---------- Browser login ----------

def _login_browser():
    global _auth_code

    threading.Thread(target=_run_flask, daemon=True).start()
    time.sleep(1)

    session = fyersModel.SessionModel(
        client_id=APP_ID,
        redirect_uri=REDIRECT_URI,
        response_type="code",
        grant_type="authorization_code",
    )

    print("🔐 Opening FYERS login...")
    webbrowser.open(session.generate_authcode())

    start = time.time()
    while not _auth_code:
        if time.time() - start > LOGIN_TIMEOUT:
            raise TimeoutError("FYERS login timed out")
        time.sleep(1)

    code = _auth_code
    _auth_code = None
    return code


# ---------- PUBLIC API ----------

def ensure_fyers_token():
    """
    Call ONCE at app startup.
    """
    token = load_token()

    if token and is_token_valid(token):
        print("✅ FYERS token valid")
        return

    print("🔁 FYERS token expired / missing")
    auth_code = _login_browser()
    _generate_token(auth_code)
    print("🎯 FYERS token refreshed")


def get_access_token():
    token = load_token()
    if not token:
        raise RuntimeError("token.json missing")
    return token["access_token"]

# if __name__ == "__main__":
#     ensure_fyers_token()
#     print("Access Token:", get_access_token())

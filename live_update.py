from fyers_apiv3.FyersWebsocket import data_ws
from app import db, Trade, app   # import flask db + models + app context
import json

# ================= LOAD TOKEN & APP ID ======================
with open("token.json", "r") as f:
    token_data = json.load(f)

ACCESS_TOKEN = token_data["access_token"]
APP_ID = "315QWOEYZ7-100"   # change to your actual app ID
FULL_TOKEN = f"{APP_ID}:{ACCESS_TOKEN}"
# ============================================================


# ================= SYMBOL FORMATTER =========================
def convert_symbol(name: str):
    """
    Convert script name from database into FYERS API subscription format
    Example:
        SBIN -> NSE:SBIN-EQ
        RELIANCE -> NSE:RELIANCE-EQ
        BANKNIFTY 24APR 47500 CE -> NFO:BANKNIFTY24APR47500CE
    """
    if not name:
        return None

    name = name.strip().upper()

    # Simple equity case
    if " " not in name and not any(x in name for x in ["CE", "PE"]):
        return f"NSE:{name}-EQ"

    # Option structure
    parts = name.split()
    if len(parts) >= 4:
        index = parts[0]
        expiry = parts[1]
        strike = parts[2]
        opt_type = parts[3]
        return f"NFO:{index}{expiry}{strike}{opt_type}"

    return None


# ============================================================

# ================= FETCH SYMBOL LIST FROM DB ================
def fetch_symbols_from_db():
    with app.app_context():
        trades = Trade.query.all()

    symbols = set()

    for t in trades:
        if t.script_name:
            formatted = convert_symbol(t.script_name)
            if formatted:
                symbols.add(formatted)

    return list(symbols)


# ============================================================

# ================= UPDATE CMP IN DB =========================
def update_cmp(symbol, price):
    # convert FYERS symbol back to lookup version
    base = symbol.replace("NSE:", "").replace("-EQ", "").upper()

    with app.app_context():
        trades = Trade.query.filter(Trade.script_name.ilike(f"%{base}%")).all()
        for tr in trades:
            tr.cmp = float(price)
        db.session.commit()

    print(f"💾 DB Updated: {base} → CMP={price}")


# ============================================================

# ================= CALLBACKS ================================
def on_message(message):
    """
    message is already dict. Structure example:
      {'symbol': 'NSE:SBIN-EQ', 'ltp': 784.40, ... }
    """
    if "symbol" in message and "ltp" in message:
        symbol = message["symbol"]
        ltp = message["ltp"]

        print(f"📈 Tick: {symbol} = {ltp}")
        update_cmp(symbol, ltp)


def on_error(message):
    print("❌ WebSocket Error:", message)


def on_close(message):
    print("🔌 Socket Closed:", message)


def on_open():
    print("🟢 Connected to FYERS WebSocket — subscribing now...")

    symbols = fetch_symbols_from_db()
    print("🎯 Subscribing to:", symbols)

    data_type = "SymbolUpdate"  # LTP updates
    fyers.subscribe(symbols=symbols, data_type=data_type)
    fyers.keep_running()


# ============================================================

# ================= CREATE WEBSOCKET INSTANCE ===============
fyers = data_ws.FyersDataSocket(
    access_token=FULL_TOKEN,
    log_path="",
    litemode=False,
    write_to_file=False,
    reconnect=True,
    on_connect=on_open,
    on_close=on_close,
    on_error=on_error,
    on_message=on_message,
)

def fetch_symbols_from_db():
    with app.app_context():
        trades = Trade.query.all()

    print("\n=== DEBUG: Script Names from DB ===")
    for t in trades:
        print("->", t.script_name)

    symbols = set()
    ...

# ================= START STREAM =============================
fyers.connect()

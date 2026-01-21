# app.py  — full patched application
import os
import sys
import json
import math
import traceback
from threading import Thread
from datetime import datetime
from fyers_auth_auto import ensure_fyers_token, get_access_token
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
)
from flask_sqlalchemy import SQLAlchemy
import pandas as pd

# Optional: import the fyers websocket (ensure fyers_apiv3 installed)
try:
    from fyers_apiv3.FyersWebsocket import data_ws
except Exception:
    data_ws = None
    print("⚠️  fyers websocket import failed — fyers_apiv3 may not be installed.")

ACCESS_TOKEN = None

# -----------------------------
# Paths / DB fix (absolute path + ensure instance dir)
# -----------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
DB_FILENAME = "trading.db"
DB_PATH = os.path.join(INSTANCE_DIR, DB_FILENAME)

os.makedirs(INSTANCE_DIR, exist_ok=True)

# quick write-check to raise an actionable error early
try:
    open(DB_PATH, "a").close()
except Exception as e:
    print("=" * 80)
    print("ERROR: cannot create/open DB at:", DB_PATH)
    print("Reason:", e)
    print("Fix suggestions: ensure instance/ is writable, remove read-only flag, close other programs locking file.")
    print("=" * 80)
    raise

DB_URI = f"sqlite:///{DB_PATH.replace(os.sep, '/')}"

# -----------------------------
# Flask app + DB
# -----------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "super-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"] = DB_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

print("Using DB URI:", app.config["SQLALCHEMY_DATABASE_URI"])

db = SQLAlchemy(app)

# -----------------------------
# Database model (full fields you used)
# -----------------------------
class Trade(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    date = db.Column(db.Date, nullable=True)
    trade_by = db.Column(db.String(50), nullable=True)
    a_c_holder = db.Column(db.String(50), nullable=True)
    demat = db.Column(db.String(50), nullable=True)
    strategy = db.Column(db.String(50), nullable=True)
    instrument = db.Column(db.String(50), nullable=True)
    entry = db.Column(db.String(20), nullable=True)
    script_name = db.Column(db.String(200), nullable=True)
    series = db.Column(db.String(50), nullable=True)

    strike_price = db.Column(db.Float, nullable=True)
    ce_pe = db.Column(db.String(20), nullable=True)
    trade_status = db.Column(db.String(50), nullable=True)

    qty = db.Column(db.Integer, nullable=True)
    entry_price = db.Column(db.Float, nullable=True)
    cmp = db.Column(db.Float, nullable=True)

    exit_date = db.Column(db.Date, nullable=True)
    exit_price = db.Column(db.Float, nullable=True)

    p_l_unrealised = db.Column(db.Float, nullable=True)
    gross_p_l_realised = db.Column(db.Float, nullable=True)
    brokerage = db.Column(db.Float, nullable=True)
    net_p_l_realised = db.Column(db.Float, nullable=True)

    position_size = db.Column(db.Float, nullable=True)
    intial_sl = db.Column(db.Float, nullable=True)
    trailing_sl = db.Column(db.Float, nullable=True)
    tl_sl_away = db.Column(db.Float, nullable=True)

    stop_loss_type = db.Column(db.String(50), nullable=True)
    open_risk = db.Column(db.Float, nullable=True)
    intial_risk = db.Column(db.Float, nullable=True)

    entry_chart = db.Column(db.String(255), nullable=True)
    exit_chart = db.Column(db.String(255), nullable=True)
    entry_remark = db.Column(db.Text, nullable=True)
    exit_remarks = db.Column(db.Text, nullable=True)
    lesson = db.Column(db.Text, nullable=True)
    obesrvation = db.Column(db.Text, nullable=True)
    feedback = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "date": self.date.isoformat() if self.date else None,
            "trade_by": self.trade_by,
            "a_c_holder": self.a_c_holder,
            "demat": self.demat,
            "strategy": self.strategy,
            "instrument": self.instrument,
            "entry": self.entry,
            "script_name": self.script_name,
            "series": self.series,
            "strike_price": self.strike_price,
            "ce_pe": self.ce_pe,
            "trade_status": self.trade_status,
            "qty": self.qty,
            "entry_price": self.entry_price,
            "cmp": self.cmp,
            "exit_date": self.exit_date.isoformat() if self.exit_date else None,
            "exit_price": self.exit_price,
            "p_l_unrealised": self.p_l_unrealised,
            "gross_p_l_realised": self.gross_p_l_realised,
            "brokerage": self.brokerage,
            "net_p_l_realised": self.net_p_l_realised,
        }


# -----------------------------
# Utilities for parsing & cleaning
# -----------------------------
def clean_header(col):
    col = str(col)
    col = col.replace("\n", " ").replace("\r", " ")
    col = col.replace('"', "")
    col = col.strip()
    col = " ".join(col.split())
    return col


def safe(value):
    if value is None:
        return None
    try:
        if isinstance(value, float) and math.isnan(value):
            return None
    except Exception:
        pass
    if str(value) == "NaT":
        return None
    return value


def parse_date_excel(value):
    v = safe(value)
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if "Timestamp" in str(type(v)):
        try:
            return v.date()
        except Exception:
            return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(v).strip(), fmt).date()
        except Exception:
            pass
    try:
        parsed = pd.to_datetime(v, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.date()
    except Exception:
        return None


def parse_float(v):
    v = safe(v)
    if v is None:
        return None
    try:
        if isinstance(v, str):
            v = v.replace(",", "").strip()
            if v == "":
                return None
        return float(v)
    except Exception:
        try:
            s = str(v).strip()
            neg = False
            if s.startswith("(") and s.endswith(")"):
                neg = True
                s = s[1:-1]
            s = s.replace(",", "")
            f = float(s)
            return -f if neg else f
        except Exception:
            return None


def parse_int(v):
    v = safe(v)
    if v is None:
        return None
    try:
        if isinstance(v, str):
            s = v.replace(",", "").strip()
            if s == "":
                return None
            if s.startswith("(") and s.endswith(")"):
                s = "-" + s[1:-1]
            return int(float(s))
        return int(float(v))
    except Exception:
        return None


def is_row_empty(row):
    for v in row:
        if v is None:
            continue
        if isinstance(v, float) and math.isnan(v):
            continue
        if isinstance(v, str) and v.strip() == "":
            continue
        return False
    return True


def normalize_script_name_for_db(s):
    if s is None:
        return None
    s = str(s).strip().upper()
    # cleanup common suffixes that might be from Excel import
    s = s.replace("'", "")
    s = s.replace(" ", "")
    # e.g. SBILIFE-I => SBILIFE or SBILIFE-I -> we keep core alpha part
    # don't attempt to be perfect for futures/options here — keep simple
    for suffix in ["-I-EQ", "-I", "-EQ", "-INDEX", "-FUT", "_EQ", "-EQ "]:
        s = s.replace(suffix, "")
    return s


def convert_to_fyers_symbol(script_name, instrument="EQ"):
    if script_name is None:
        return None
    script_name = str(script_name).strip().upper()
    # default equity format
    return f"NSE:{script_name}-{instrument}"


# -----------------------------
# Routes
# -----------------------------
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        form = request.form
        try:
            trade = Trade(
                date=parse_date_excel(form.get("date")),
                trade_by=form.get("trade_by"),
                a_c_holder=form.get("a_c_holder"),
                demat=form.get("demat"),
                strategy=form.get("strategy"),
                instrument=form.get("instrument"),
                entry=form.get("entry"),
                script_name=form.get("script_name"),
                series=form.get("series"),
                strike_price=parse_float(form.get("strike_price")),
                ce_pe=form.get("ce_pe"),
                trade_status=form.get("trade_status"),
                qty=parse_int(form.get("qty")),
                entry_price=parse_float(form.get("entry_price")),
                cmp=parse_float(form.get("cmp")),
                exit_date=parse_date_excel(form.get("exit_date")),
                exit_price=parse_float(form.get("exit_price")),
                p_l_unrealised=parse_float(form.get("p_l_unrealised")),
                gross_p_l_realised=parse_float(form.get("gross_p_l_realised")),
                brokerage=parse_float(form.get("brokerage")),
                net_p_l_realised=parse_float(form.get("net_p_l_realised")),
                position_size=parse_float(form.get("position_size")),
                intial_sl=parse_float(form.get("intial_sl")),
                trailing_sl=parse_float(form.get("trailing_sl")),
                tl_sl_away=parse_float(form.get("tl_sl_away")),
                stop_loss_type=form.get("stop_loss_type"),
                open_risk=parse_float(form.get("open_risk")),
                intial_risk=parse_float(form.get("intial_risk")),
                entry_chart=form.get("entry_chart"),
                exit_chart=form.get("exit_chart"),
                entry_remark=form.get("entry_remark"),
                exit_remarks=form.get("exit_remarks"),
                lesson=form.get("lesson"),
                obesrvation=form.get("obesrvation"),
                feedback=form.get("feedback"),
            )

            db.session.add(trade)
            db.session.commit()
            flash("Trade added successfully!", "success")

        except Exception as e:
            db.session.rollback()
            flash(f"Error saving trade: {e}", "danger")

        return redirect(url_for("index"))

    # GET REQUEST – show table
    trades = Trade.query.order_by(Trade.date.desc().nullslast(), Trade.id.desc()).all()
    return render_template("index.html", trades=trades)



@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    if not file or file.filename == "":
        flash("No file selected.", "danger")
        return redirect(url_for("index"))

    try:
        # header=1 because header is on second row in your excel
        df = pd.read_excel(file, sheet_name="All in One Fyers", header=1)
        df.columns = [clean_header(c) for c in df.columns]
        print("Detected columns:", df.columns.tolist())

        df = df.where(pd.notnull(df), None)
        df.dropna(how="all", inplace=True)

        imported = 0
        batch = 0
        batch_size = 200

        for idx, row in df.iterrows():
            if is_row_empty(row):
                continue

            script_val = safe(row.get("Script Name"))
            entry_price_val = safe(row.get("Entry Price"))
            qty_parsed = parse_int(safe(row.get("Qty")))
            date_val = safe(row.get("Date"))

            if script_val is None and entry_price_val is None and qty_parsed is None and date_val is None:
                continue

            try:
                trade = Trade(
                    date=parse_date_excel(safe(row.get("Date"))),
                    trade_by=safe(row.get("Trade By")),
                    a_c_holder=safe(row.get("A/C Holder")),
                    demat=safe(row.get("Demat")),
                    strategy=safe(row.get("Strategy")),
                    instrument=safe(row.get("Instrument")),
                    entry=safe(row.get("Entry")),
                    script_name=safe(row.get("Script Name")),
                    series=safe(row.get("Series")),
                    strike_price=parse_float(safe(row.get("Strike Price"))),
                    ce_pe=safe(row.get("CE/PE")),
                    trade_status=safe(row.get("Trade Status")),
                    qty=qty_parsed,
                    entry_price=parse_float(safe(row.get("Entry Price"))),
                    cmp=parse_float(safe(row.get("CMP"))),
                    exit_date=parse_date_excel(safe(row.get("Exit Date"))),
                    exit_price=parse_float(safe(row.get("Exit Price"))),
                    p_l_unrealised=parse_float(safe(row.get("P/L Unrealised"))),
                    gross_p_l_realised=parse_float(safe(row.get("Gross P/L Realised"))),
                    brokerage=parse_float(safe(row.get("Brokerage"))),
                    net_p_l_realised=parse_float(safe(row.get("Net P/L Realised"))),
                    position_size=parse_float(safe(row.get("Position Size"))),
                    intial_sl=parse_float(safe(row.get("Intial SL"))),
                    trailing_sl=parse_float(safe(row.get("Trailing SL"))),
                    tl_sl_away=parse_float(safe(row.get("TL SL AWAY %"))),
                    stop_loss_type=safe(row.get("Stop Loss TYPE")),
                    open_risk=parse_float(safe(row.get("OPEN RISK"))),
                    intial_risk=parse_float(safe(row.get("Intial Risk"))),
                    entry_chart=safe(row.get("Entry Chart")),
                    exit_chart=safe(row.get("Exit Chart")),
                    entry_remark=safe(row.get("Entry Remark")),
                    exit_remarks=safe(row.get("Exit Remarks")),
                    lesson=safe(row.get("Lesson")),
                    obesrvation=safe(row.get("Obesrvation")),
                    feedback=safe(row.get("Feedback")),
                )
                db.session.add(trade)
                imported += 1
                batch += 1
            except Exception as e:
                tb = traceback.format_exc()
                print("BUILD ERROR at row", idx)
                print("Row content:", dict(row))
                print(tb)
                db.session.rollback()
                flash(f"Error preparing row {idx}: {e}", "danger")
                return redirect(url_for("index"))

            if batch >= batch_size:
                try:
                    db.session.commit()
                    batch = 0
                except Exception as e:
                    db.session.rollback()
                    flash(f"Batch commit failed: {e}", "danger")
                    return redirect(url_for("index"))

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            flash(f"Final DB commit failed: {e}", "danger")
            return redirect(url_for("index"))

        flash(f"Imported {imported} rows successfully!", "success")
        return redirect(url_for("index"))

    except Exception as e:
        tb = traceback.format_exc()
        print("UPLOAD ERROR:", tb)
        flash(f"Upload error: {e}", "danger")
        return redirect(url_for("index"))


@app.route("/trades-json")
def trades_json():
    trades = Trade.query.order_by(Trade.date.desc().nullslast(), Trade.id.desc()).all()
    return jsonify([t.to_dict() for t in trades])


@app.route("/edit/<int:trade_id>", methods=["GET", "POST"])
def edit_trade(trade_id):
    trade = Trade.query.get_or_404(trade_id)
    if request.method == "POST":
        # update fields from form
        form = request.form
        trade.trade_by = form.get("trade_by")
        trade.a_c_holder = form.get("a_c_holder")
        trade.demat = form.get("demat")
        trade.strategy = form.get("strategy")
        trade.instrument = form.get("instrument")
        trade.entry = form.get("entry")
        trade.script_name = form.get("script_name")
        trade.series = form.get("series")
        trade.qty = parse_int(form.get("qty"))
        trade.entry_price = parse_float(form.get("entry_price"))
        trade.cmp = parse_float(form.get("cmp"))
        trade.trade_status = form.get("trade_status")
        # parse dates
        trade.date = parse_date_excel(form.get("date"))
        trade.exit_date = parse_date_excel(form.get("exit_date"))
        # other numeric fields (add as required)
        try:
            db.session.commit()
            flash("Trade updated.", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"DB update failed: {e}", "danger")
        return redirect(url_for("index"))
    return render_template("edit.html", trade=trade)


# -----------------------------
# Fyers WebSocket + live CMP update
# -----------------------------
# # Load Fyers token file (must exist)
# TOKEN_FILE = os.path.join(BASE_DIR, "token.json")
# ACCESS_TOKEN = None
# APP_ID = None
# FULL_TOKEN = None

# if os.path.exists(TOKEN_FILE):
#     try:
#         with open(TOKEN_FILE, "r") as f:
#             token_data = json.load(f)
#         ACCESS_TOKEN = token_data.get("access_token")
#         APP_ID = token_data.get("app_id", "315QWOEYZ7-100")
#         if ACCESS_TOKEN:
#             FULL_TOKEN = f"{APP_ID}:{ACCESS_TOKEN}"
#     except Exception as e:
#         print("Failed to load token.json:", e)
# else:
#     print("Warning: token.json not found — Fyers websocket will not start until token.json is present.")

# defensive wrappers for websocket callbacks
def on_open():
    print("🟢 WebSocket Connected — Subscribing now...")

    # Build list of symbols from DB (unique)
    with app.app_context():
        trades = Trade.query.all()
        syms = set()
        for t in trades:
            if t.script_name:
                # normalize and convert to fyers symbol; default instrument EQ
                core = normalize_script_name_for_db(t.script_name)
                if core:
                    syms.add(convert_to_fyers_symbol(core, instrument="EQ"))

        symbols = sorted(list(syms))
        if not symbols:
            print("No symbols discovered in DB to subscribe.")
            return

    print("📡 Attempting subscribe:", symbols)
    try:
        fyers.subscribe(symbols=symbols, data_type="SymbolUpdate")
    except Exception as e:
        print("❌ WebSocket subscribe failed:", e)


def on_close(message):
    print("🔌 Socket Closed:", message)


def on_error(message):
    print("❌ WebSocket Error:", message)


# def handle_tick_message(raw):
#     """
#     raw may be:
#       - {'type':'cn'...} or {'type':'sub'} etc.
#       - or trade dict with 'symbol' and 'ltp'
#       - or {'d': [ {...} ] } depending on fyers wrapper
#     This function will extract symbol and ltp (if present)
#     and update DB cmp for matching script_name(s).
#     """
#     try:
#         # Print the raw message for debugging
#         print("📩 RAW:", raw)

#         # If structure like {'d': [ { ... } ] }
#         data = None
#         if isinstance(raw, dict) and "d" in raw and isinstance(raw["d"], list) and len(raw["d"]) > 0:
#             data = raw["d"][0]
#         elif isinstance(raw, dict) and "symbol" in raw and ("ltp" in raw or "last_price" in raw):
#             data = raw
#         else:
#             # Not a tick we care about (e.g. cn/ful/sub messages)
#             return

#         # get symbol and ltp robustly
#         symbol = data.get("symbol") or data.get("s")  # fallback
#         ltp = data.get("ltp") or data.get("last_price") or data.get("ask_price") or None
#         if symbol is None or ltp is None:
#             return

#         # convert NSE:SBILIFE-EQ -> core SBILIFE
#         try:
#             core = symbol.split(":")[1].split("-")[0]
#         except Exception:
#             core = normalize_script_name_for_db(symbol)

#         core_key = normalize_script_name_for_db(core)

#         # Update DB inside app context
#         with app.app_context():
#             # find matching trades (script_name normalized)
#             rows = Trade.query.filter(Trade.script_name != None).all()
#             updated = 0
#             for t in rows:
#                 if normalize_script_name_for_db(t.script_name) == core_key:
#                     try:
#                         t.cmp = float(ltp)
#                         updated += 1
#                     except Exception:
#                         # skip if casting fails
#                         continue

#             if updated > 0:
#                 db.session.commit()
#                 print(f"🔄 Updated {updated} rows → {core_key} CMP = {ltp}")

#     except Exception as e:
#         print("Error in handle_tick_message:", e)
#         traceback.print_exc()

def handle_tick_message(raw):
    """
    Process live tick → update CMP + ALL auto-calculated fields.
    This function converts your Excel formulas into Python and updates DB in real-time.
    """

    try:
        # RAW message inspection
        print("📩 RAW:", raw)

        # Extract tick data
        data = None
        if isinstance(raw, dict) and "d" in raw and isinstance(raw["d"], list) and len(raw["d"]) > 0:
            data = raw["d"][0]
        elif isinstance(raw, dict) and "symbol" in raw:
            data = raw
        else:
            return

        symbol = data.get("symbol") or data.get("s")
        ltp = data.get("ltp") or data.get("last_price") or data.get("ask_price")

        if symbol is None or ltp is None:
            return

        # Normalize symbol
        try:
            core = symbol.split(":")[1].split("-")[0]
        except:
            core = symbol

        core_key = normalize_script_name_for_db(core)

        # Update DB
        with app.app_context():
            rows = Trade.query.filter(Trade.script_name != None).all()
            updated = 0

            for t in rows:
                if normalize_script_name_for_db(t.script_name) != core_key:
                    continue

                # -------------------------
                # Update Live CMP
                # -------------------------
                t.cmp = float(ltp)

                # -------------------------
                # 1. UNREALISED P/L  (Excel Formula Converted)
                # -------------------------
                if t.exit_price is None and t.entry_price and t.qty:
                    if t.entry and t.entry.upper() == "SHORT":
                        t.p_l_unrealised = (t.qty * t.entry_price) - (t.qty * t.cmp)
                    else:  # LONG
                        t.p_l_unrealised = (t.qty * t.cmp) - (t.qty * t.entry_price)
                else:
                    t.p_l_unrealised = None

                # -------------------------
                # 2. GROSS P/L REALISED
                # -------------------------
                if t.exit_price and t.entry_price and t.qty:
                    if t.entry and t.entry.upper() == "SHORT":
                        t.gross_p_l_realised = (t.qty * t.entry_price) - (t.qty * t.exit_price)
                    else:
                        t.gross_p_l_realised = (t.qty * t.exit_price) - (t.qty * t.entry_price)
                else:
                    t.gross_p_l_realised = None

                # -------------------------
                # 3. NET P/L REALISED
                # -------------------------
                if t.gross_p_l_realised is not None and t.brokerage is not None:
                    t.net_p_l_realised = t.gross_p_l_realised - t.brokerage
                else:
                    t.net_p_l_realised = None

                # -------------------------
                # 4. POSITION SIZE
                # -------------------------
                if t.exit_price is None and t.entry_price and t.qty:
                    t.position_size = t.qty * t.entry_price
                else:
                    t.position_size = None

                # -------------------------
                # 5. TL SL AWAY %
                # -------------------------
                if t.exit_price is None and t.trailing_sl and t.cmp:
                    if t.entry and t.entry.upper() == "LONG":
                        t.tl_sl_away = (t.cmp - t.trailing_sl) / t.cmp
                    else:  # SHORT
                        t.tl_sl_away = (t.trailing_sl - t.cmp) / t.cmp
                else:
                    t.tl_sl_away = None

                # -------------------------
                # 6. STOP LOSS TYPE
                # -------------------------
                if t.exit_price is None and t.trailing_sl:
                    if t.entry and t.entry.upper() == "LONG" and t.cmp < t.trailing_sl:
                        t.stop_loss_type = "LONG SL TRIGGER"
                    elif t.entry and t.entry.upper() == "SHORT" and t.cmp > t.trailing_sl:
                        t.stop_loss_type = "SHORT SL TRIGGER"
                    else:
                        t.stop_loss_type = ""
                else:
                    t.stop_loss_type = ""

                # -------------------------
                # 7. OPEN RISK
                # -------------------------
                if t.exit_price is None and t.trailing_sl and t.entry_price and t.qty:
                    if t.entry and t.entry.upper() == "LONG":
                        t.open_risk = (t.trailing_sl - t.entry_price) * t.qty
                    else:
                        t.open_risk = (t.entry_price - t.trailing_sl) * t.qty
                else:
                    t.open_risk = None

                # -------------------------
                # 8. INITIAL RISK
                # -------------------------
                if t.exit_price is None and t.intial_sl and t.entry_price and t.qty:
                    if t.entry and t.entry.upper() == "LONG":
                        t.intial_risk = (t.intial_sl - t.entry_price) * t.qty
                    else:
                        t.intial_risk = (t.entry_price - t.intial_sl) * t.qty
                else:
                    t.intial_risk = None

                updated += 1

            if updated > 0:
                db.session.commit()
                print(f"🔄 Updated {updated} rows → {core_key} CMP = {ltp}")

    except Exception as e:
        print("Error in handle_tick_message:", e)
        traceback.print_exc()

def on_message(message):
    # callback used by data_ws.FyersDataSocket; message may be JSON/dict already
    try:
        # if string, try to parse; sometimes library already parsed to dict
        raw = message
        if isinstance(message, str):
            try:
                raw = json.loads(message)
            except Exception:
                raw = message
        handle_tick_message(raw)
    except Exception as e:
        print("Error in on_message:", e)
        traceback.print_exc()


# Start the Fyers socket in background
def start_fyers_socket():
    global fyers
    if data_ws is None or ACCESS_TOKEN is None:
        print("Fyers websocket not started: missing module or token.json.")
        return

    try:
        fyers = data_ws.FyersDataSocket(
            access_token=ACCESS_TOKEN,
            log_path="",
            litemode=False,
            write_to_file=False,
            reconnect=True,
            on_connect=on_open,
            on_close=on_close,
            on_error=on_error,
            on_message=on_message,
        )

        print("🚀 Starting Fyers Live Feed...")
        fyers.connect()
        fyers.keep_running()
    except Exception as e:
        print("Failed to start fyers socket:", e)
        traceback.print_exc()


# Manual update endpoint (for testing)
@app.route("/update-cmp-manual")
def update_cmp_manual():
    symbol = request.args.get("symbol")
    ltp = request.args.get("ltp")
    if not symbol or ltp is None:
        return "Provide ?symbol=SBILIFE&ltp=2006.2", 400
    try:
        ltp_val = float(ltp)
    except Exception:
        return "ltp must be numeric", 400

    core_key = normalize_script_name_for_db(symbol)
    updated = 0
    with app.app_context():
        rows = Trade.query.filter(Trade.script_name != None).all()
        for t in rows:
            if normalize_script_name_for_db(t.script_name) == core_key:
                t.cmp = ltp_val
                updated += 1
        if updated > 0:
            db.session.commit()
    return f"Manually updated {updated} rows for {symbol} -> {ltp_val}"


# -----------------------------
# App start
# -----------------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    # 🔐 AUTH FIRST (safe)
    try:
        ensure_fyers_token()
        ACCESS_TOKEN = get_access_token()
    except Exception as e:
        print("❌ FYERS authentication failed:", e)
        sys.exit(1)

    # 📡 START WEBSOCKET
    if data_ws is not None and ACCESS_TOKEN:
        ws_thread = Thread(target=start_fyers_socket, daemon=True)
        ws_thread.start()
    else:
        print("⚠️ WebSocket not started (missing token or module)")

    # 🌐 START FLASK
    app.run(host="127.0.0.1", port=5000, debug=False)

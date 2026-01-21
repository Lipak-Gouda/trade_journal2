import sqlite3

def init_db():
    conn = sqlite3.connect("trades.db")
    cursor = conn.cursor()

    # Users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT DEFAULT 'user'
        )
    """)

    # Trades table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_date TEXT,
            trade_belongs_to TEXT,
            account_holder TEXT,
            demat TEXT,
            strategy TEXT,
            instrument TEXT,
            entry_side TEXT,
            script_name TEXT,
            trade_status TEXT,
            qty INTEGER,
            entry_price REAL,
            cmp REAL,
            exit_date TEXT,
            exit_price REAL,
            pl_unrealised REAL,
            gross_pl_realised REAL,
            brokerage REAL,
            net_pl_realised REAL,
            position_size REAL,
            stop_loss_price REAL,
            stop_loss_away_pct REAL,
            stop_loss_type TEXT,
            open_risk REAL,
            entry_chart TEXT,
            exit_chart TEXT,
            entry_remark TEXT,
            exit_remark TEXT,
            lesson TEXT,
            observation TEXT,
            feedback TEXT,
            filled_by TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()

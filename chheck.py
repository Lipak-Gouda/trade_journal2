# inspect_db.py
from app import db, Trade, app
with app.app_context():
    rows = Trade.query.with_entities(Trade.id, Trade.script_name, Trade.cmp).all()
    for r in rows[:200]:
        print(r)

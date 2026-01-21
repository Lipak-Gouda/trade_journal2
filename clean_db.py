# clean_db_fix.py
import re
import shutil
import os
from collections import Counter

# import app, db, Trade from your app file
from app import app, db, Trade, INSTANCE_DIR

DB_PATH = os.path.join(INSTANCE_DIR, "trading.db")
bak = DB_PATH + ".bak_clean"
print("Creating backup:", bak)
shutil.copy2(DB_PATH, bak)


def normalize_script(s):
    if s is None:
        return None
    t = str(s)
    # remove zero-width characters
    t = re.sub(r'[\u200B-\u200D\uFEFF]', '', t)
    # replace newlines/tabs with single space
    t = t.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    # strip surrounding quotes/apostrophes/backticks
    t = t.strip().strip("\"'`")
    # remove common suffixes like -I, -EQ, _EQ, -I-EQ etc
    t = re.sub(r'[-_ ]+(I|EQ|I-EQ|I_EQ|EQ-I)$', '', t, flags=re.IGNORECASE)
    # remove non-alphanumeric characters (keep spaces)
    t = re.sub(r'[^A-Za-z0-9 ]+', '', t)
    # collapse multiple spaces and uppercase
    t = " ".join(t.split()).upper()
    return t if t != "" else None


with app.app_context():
    all_rows = Trade.query.with_entities(Trade.id, Trade.script_name).all()
    print("Total rows:", len(all_rows))

    changes = 0
    for id_, s in all_rows:
        norm = normalize_script(s)
        # if normalization changed the stored value (including None -> value)
        # update it
        if norm != s:
            t = db.session.get(Trade, id_)  # SQLAlchemy 2-friendly
            t.script_name = norm
            changes += 1

    db.session.commit()
    print(f"Normalized script_name for {changes} rows.")

    # produce duplicates summary after normalization
    names = [r[0] for r in Trade.query.with_entities(Trade.script_name).all() if r[0]]
    cnt = Counter(names)
    dups = {k: v for k, v in cnt.items() if v > 1}

    print("Duplicates after normalization (script_name => count):")
    if not dups:
        print("  None")
    else:
        for k, v in dups.items():
            print(f"  {k} => {v}")

    # show sample SBILIFE rows for verification
    sample = Trade.query.filter(Trade.script_name.ilike("%SBILIFE%")).all()
    print("SBILIFE rows now:")
    for r in sample:
        print(r.id, r.script_name, r.cmp)

import json
import os
import config as cfg

def load_db():
    if not os.path.exists(cfg.DB_FILE):
        return {}
    try:
        with open(cfg.DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_db(db):
    with open(cfg.DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)
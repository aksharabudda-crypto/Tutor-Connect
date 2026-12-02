"""DB helper. If Member 3 already has one, keep theirs and just make sure
get_db() exists and close_db is registered with the app."""
import os
import mysql.connector
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from flask import g


def get_db():
    if "db" not in g:
        g.db = mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "tutor_app"),
        )
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

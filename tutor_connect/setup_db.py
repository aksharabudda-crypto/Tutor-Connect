"""Creates the database and tables by running schema.sql (no mysql command needed)."""
import os, re
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import mysql.connector

try:
    db = mysql.connector.connect(host=os.getenv("DB_HOST", "localhost"),
                                 user=os.getenv("DB_USER", "root"),
                                 password=os.getenv("DB_PASSWORD", ""))
except mysql.connector.Error as e:
    raise SystemExit(f"Cannot connect to MySQL: {e}\n-> Is MySQL running? Is DB_PASSWORD in .env correct?")
sql = re.sub(r"--.*", "", open("schema.sql", encoding="utf-8").read())
cur = db.cursor()
for stmt in filter(None, (s.strip() for s in sql.split(";"))):
    cur.execute(stmt)
db.commit()
print("Database and tables created.")

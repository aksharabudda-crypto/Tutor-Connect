try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
"""Demo data: tutor@demo.com / student@demo.com (password: demo123)."""
import os
from datetime import date, timedelta
import mysql.connector
from werkzeug.security import generate_password_hash

db = mysql.connector.connect(host=os.getenv("DB_HOST", "localhost"), user=os.getenv("DB_USER", "root"),
                             password=os.getenv("DB_PASSWORD", ""), database=os.getenv("DB_NAME", "tutor_app"))
cur = db.cursor()
pw = generate_password_hash("demo123")
for name, email, role in [("Asha Tutor", "tutor@demo.com", "tutor"), ("Ravi Student", "student@demo.com", "student")]:
    cur.execute("INSERT IGNORE INTO users (name,email,password_hash,role) VALUES (%s,%s,%s,%s)", (name, email, pw, role))
cur.execute("SELECT id FROM users WHERE email='tutor@demo.com'")
tid = cur.fetchone()[0]
cur.execute("""INSERT IGNORE INTO tutor_profiles (user_id,subjects,bio,hourly_rate,experience_years)
               VALUES (%s,'Maths, Physics','Experienced school and college tutor',500,5)""", (tid,))
for i, (mode, loc) in enumerate([("online", None), ("offline", "City Library, Room 2"), ("both", "Student's home / Zoom")], 1):
    d = date.today() + timedelta(days=i)
    cur.execute("""INSERT IGNORE INTO availability_slots (tutor_id,slot_date,start_time,end_time,mode,location)
                   VALUES (%s,%s,'10:00','11:00',%s,%s)""", (tid, d, mode, loc))
db.commit()
print("Seeded demo data.")

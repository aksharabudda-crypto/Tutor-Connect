# Tutor Connect – Online & Offline Tutor Booking Platform (Flask + MySQL)

## Run in VS Code
1. Start MySQL (XAMPP Control Panel -> Start MySQL, or your MySQL service).
2. VS Code: File -> Open Folder -> `tutor_connect`. Install the **Python** extension when prompted.
3. If your MySQL has a password, type it after `DB_PASSWORD=` in the `.env` file (XAMPP: leave empty).
4. Terminal (Ctrl+`):
```
python -m venv venv
venv\Scripts\activate        (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python setup_db.py            # creates database + tables
python seed.py                # optional demo data (tutor@demo.com / student@demo.com, pw demo123)
```
5. Press **F5** (or run `python app.py`) and open http://127.0.0.1:5000

## Member 4 – Database & Booking Module
**Tables:** `availability_slots` (date, time, **mode online/offline/both**, venue, is_booked) ·
`bookings` (student, tutor, slot, subject, **mode**, **location**, **meeting_link**, status, repeated_from).

**Online vs Offline logic**
- Tutor creates slots as online, offline or both; offline/both slots need a venue.
- Student picks a mode the slot supports; offline uses the venue or the student's own address (home tuition).
- Tutor must enter a meeting link to accept an online booking; student sees a Join link in history.
- Search tutors and slots by mode.

**Status flow:** pending → accepted / rejected (tutor) · pending/accepted → cancelled (student) · accepted → completed (tutor, after start time).
Accepting books the slot and auto-rejects competing requests; cancelling an accepted booking frees the slot; row locks prevent double booking.

| Method | Route | Role |
|---|---|---|
| POST | /api/availability `{date,start_time,end_time,mode,location}` | tutor |
| GET / DELETE | /api/availability/mine · /api/availability/<id> | tutor |
| GET | /api/tutors/<id>/availability?mode= | any |
| POST | /api/bookings `{slot_id,subject,mode,location,notes}` | student |
| GET | /api/bookings/requests?status= | tutor |
| POST | /api/bookings/<id>/accept `{meeting_link}` · /reject · /complete | tutor |
| POST | /api/bookings/<id>/cancel · /repeat `{slot_id?}` | student |
| GET | /api/bookings/history?status= | both |

## Test checklist
1. Run `seed.py`, log in as tutor and student (two browsers).
2. Student: search with mode = online / offline, book an online slot and an offline slot.
3. Tutor: accept the online one (enter link) and reject or accept the offline one.
4. Student: history shows mode, venue or Join link; try Cancel and Repeat.
5. Try booking an online-only slot as offline (should error), and accepting online without a link (should error).
6. Tutor: Mark complete (works only after the session start time).

## Other modules
Member 3: `app.py`, `auth_routes.py` (register/login/logout, hashing, sessions, roles, tutor profiles). Frontend: `templates/`.

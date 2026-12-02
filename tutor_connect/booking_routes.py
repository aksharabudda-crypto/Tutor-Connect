"""Member 4: availability + booking module (Flask Blueprint).

Assumes Member 3's login stores session['user_id'] and session['role']
('student' or 'tutor').
"""
from datetime import datetime, date, time, timedelta
from functools import wraps

from flask import Blueprint, jsonify, request, session

from db import get_db

bp = Blueprint("bookings", __name__, url_prefix="/api")


# ---------- helpers ----------
def role_required(role):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                return jsonify(error="Login required"), 401
            if session.get("role") != role:
                return jsonify(error=f"{role} access only"), 403
            return fn(*a, **kw)
        return wrapper
    return deco


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            return jsonify(error="Login required"), 401
        return fn(*a, **kw)
    return wrapper


def clean(row):
    """Make MySQL row JSON-safe (dates, TIME as timedelta)."""
    out = {}
    for k, v in row.items():
        if isinstance(v, timedelta):
            m = int(v.total_seconds() // 60)
            out[k] = f"{m // 60:02d}:{m % 60:02d}"
        elif isinstance(v, (datetime, date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def slot_start(d, t):
    """Combine DATE + TIME (timedelta) into a datetime."""
    return datetime.combine(d, datetime.min.time()) + t


def parse_slot_input(data):
    try:
        d = datetime.strptime(data["date"], "%Y-%m-%d").date()
        s = datetime.strptime(data["start_time"], "%H:%M").time()
        e = datetime.strptime(data["end_time"], "%H:%M").time()
    except (KeyError, ValueError, TypeError):
        return None, "Provide date (YYYY-MM-DD), start_time and end_time (HH:MM)"
    if e <= s:
        return None, "end_time must be after start_time"
    if datetime.combine(d, s) <= datetime.now():
        return None, "Slot must be in the future"
    return (d, s, e), None


# ---------- tutor availability ----------
@bp.post("/availability")
@role_required("tutor")
def add_slot():
    data = request.get_json(silent=True) or {}
    parsed, err = parse_slot_input(data)
    if err:
        return jsonify(error=err), 400
    d, s, e = parsed
    mode = data.get("mode", "both")
    location = (data.get("location") or "").strip() or None
    if mode not in ("online", "offline", "both"):
        return jsonify(error="mode must be online, offline or both"), 400
    if mode != "online" and not location:
        return jsonify(error="Location is required for offline slots"), 400
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute(
        """SELECT id FROM availability_slots
           WHERE tutor_id=%s AND slot_date=%s AND start_time < %s AND end_time > %s""",
        (session["user_id"], d, e, s),
    )
    if cur.fetchone():
        return jsonify(error="Overlaps an existing slot"), 409
    cur.execute(
        "INSERT INTO availability_slots (tutor_id, slot_date, start_time, end_time, mode, location) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (session["user_id"], d, s, e, mode, location),
    )
    db.commit()
    return jsonify(message="Slot added", slot_id=cur.lastrowid), 201


@bp.get("/availability/mine")
@role_required("tutor")
def my_slots():
    cur = get_db().cursor(dictionary=True)
    cur.execute(
        "SELECT * FROM availability_slots WHERE tutor_id=%s AND slot_date >= CURDATE() "
        "ORDER BY slot_date, start_time",
        (session["user_id"],),
    )
    return jsonify([clean(r) for r in cur.fetchall()])


@bp.delete("/availability/<int:slot_id>")
@role_required("tutor")
def delete_slot(slot_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute(
        "SELECT is_booked FROM availability_slots WHERE id=%s AND tutor_id=%s",
        (slot_id, session["user_id"]),
    )
    slot = cur.fetchone()
    if not slot:
        return jsonify(error="Slot not found"), 404
    if slot["is_booked"]:
        return jsonify(error="Cannot delete a booked slot; cancel the booking first"), 409
    cur.execute("DELETE FROM availability_slots WHERE id=%s", (slot_id,))
    db.commit()
    return jsonify(message="Slot deleted")


@bp.get("/tutors/<int:tutor_id>/availability")
@login_required
def tutor_availability(tutor_id):
    """Open (future, unbooked) slots - students use this to pick a time."""
    sql = """SELECT id, tutor_id, slot_date, start_time, end_time, mode, location
           FROM availability_slots
           WHERE tutor_id=%s AND is_booked=0
             AND TIMESTAMP(slot_date, start_time) > NOW()"""
    params = [tutor_id]
    if request.args.get("mode") in ("online", "offline"):
        sql += " AND mode IN (%s,'both')"
        params.append(request.args["mode"])
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql + " ORDER BY slot_date, start_time", params)
    return jsonify([clean(r) for r in cur.fetchall()])


# ---------- booking creation ----------
def create_booking(student_id, slot_id, subject, notes, repeated_from=None,
                   mode="online", location=None):
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute(
        "SELECT * FROM availability_slots WHERE id=%s FOR UPDATE", (slot_id,)
    )
    slot = cur.fetchone()
    if not slot:
        db.rollback()
        return {"error": "Slot not found"}, 404
    if slot["is_booked"]:
        db.rollback()
        return {"error": "Slot already booked"}, 409
    if slot_start(slot["slot_date"], slot["start_time"]) <= datetime.now():
        db.rollback()
        return {"error": "Slot is in the past"}, 400
    if slot["tutor_id"] == student_id:
        db.rollback()
        return {"error": "Cannot book yourself"}, 400
    if mode not in ("online", "offline"):
        db.rollback()
        return {"error": "mode must be online or offline"}, 400
    if slot["mode"] not in ("both", mode):
        db.rollback()
        return {"error": f"This slot is {slot['mode']} only"}, 400
    loc = None
    if mode == "offline":
        loc = (location or slot["location"] or "").strip()
        if not loc:
            db.rollback()
            return {"error": "Location is required for offline sessions"}, 400
    cur.execute(
        "SELECT id FROM bookings WHERE student_id=%s AND slot_id=%s "
        "AND status IN ('pending','accepted')",
        (student_id, slot_id),
    )
    if cur.fetchone():
        db.rollback()
        return {"error": "You already requested this slot"}, 409
    cur.execute(
        """INSERT INTO bookings (student_id, tutor_id, slot_id, subject, notes,
                                repeated_from, mode, location)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (student_id, slot["tutor_id"], slot_id, subject, notes, repeated_from, mode, loc),
    )
    db.commit()
    return {"message": "Booking requested", "booking_id": cur.lastrowid,
            "status": "pending"}, 201


@bp.post("/bookings")
@role_required("student")
def request_booking():
    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip()
    if not data.get("slot_id") or not subject:
        return jsonify(error="slot_id and subject are required"), 400
    body, code = create_booking(
        session["user_id"], data["slot_id"], subject, data.get("notes"),
        mode=data.get("mode", "online"), location=data.get("location"),
    )
    return jsonify(body), code


# ---------- tutor: view / accept / reject ----------
@bp.get("/bookings/requests")
@role_required("tutor")
def tutor_requests():
    status = request.args.get("status", "pending")
    cur = get_db().cursor(dictionary=True)
    cur.execute(
        """SELECT b.id, b.subject, b.notes, b.status, b.created_at,
                  b.mode, b.location, b.meeting_link, u.name AS student_name, u.email AS student_email,
                  s.slot_date, s.start_time, s.end_time
           FROM bookings b
           JOIN users u ON u.id=b.student_id
           JOIN availability_slots s ON s.id=b.slot_id
           WHERE b.tutor_id=%s AND b.status=%s
           ORDER BY s.slot_date, s.start_time""",
        (session["user_id"], status),
    )
    return jsonify([clean(r) for r in cur.fetchall()])


def _load_tutor_booking(cur, booking_id):
    cur.execute(
        "SELECT * FROM bookings WHERE id=%s AND tutor_id=%s FOR UPDATE",
        (booking_id, session["user_id"]),
    )
    return cur.fetchone()


@bp.post("/bookings/<int:booking_id>/accept")
@role_required("tutor")
def accept_booking(booking_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    b = _load_tutor_booking(cur, booking_id)
    if not b:
        db.rollback()
        return jsonify(error="Booking not found"), 404
    if b["status"] != "pending":
        db.rollback()
        return jsonify(error=f"Booking is already {b['status']}"), 409
    cur.execute("SELECT is_booked FROM availability_slots WHERE id=%s FOR UPDATE",
                (b["slot_id"],))
    if cur.fetchone()["is_booked"]:
        db.rollback()
        return jsonify(error="Slot already taken"), 409
    link = ((request.get_json(silent=True) or {}).get("meeting_link") or "").strip()
    if b["mode"] == "online" and not link:
        db.rollback()
        return jsonify(error="Meeting link is required to accept an online session"), 400
    cur.execute("UPDATE bookings SET status='accepted', meeting_link=%s WHERE id=%s",
                (link or None, booking_id))
    cur.execute("UPDATE availability_slots SET is_booked=1 WHERE id=%s", (b["slot_id"],))
    # competing pending requests for the same slot are auto-rejected
    cur.execute(
        "UPDATE bookings SET status='rejected' "
        "WHERE slot_id=%s AND status='pending' AND id<>%s",
        (b["slot_id"], booking_id),
    )
    db.commit()
    return jsonify(message="Booking accepted", status="accepted")


@bp.post("/bookings/<int:booking_id>/reject")
@role_required("tutor")
def reject_booking(booking_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    b = _load_tutor_booking(cur, booking_id)
    if not b:
        db.rollback()
        return jsonify(error="Booking not found"), 404
    if b["status"] != "pending":
        db.rollback()
        return jsonify(error=f"Booking is already {b['status']}"), 409
    cur.execute("UPDATE bookings SET status='rejected' WHERE id=%s", (booking_id,))
    db.commit()
    return jsonify(message="Booking rejected", status="rejected")


@bp.post("/bookings/<int:booking_id>/complete")
@role_required("tutor")
def complete_booking(booking_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    b = _load_tutor_booking(cur, booking_id)
    if not b or b["status"] != "accepted":
        db.rollback()
        return jsonify(error="Only accepted bookings can be completed"), 400
    cur.execute("SELECT slot_date, start_time FROM availability_slots WHERE id=%s",
                (b["slot_id"],))
    s = cur.fetchone()
    if slot_start(s["slot_date"], s["start_time"]) > datetime.now():
        db.rollback()
        return jsonify(error="Session has not started yet"), 400
    cur.execute("UPDATE bookings SET status='completed' WHERE id=%s", (booking_id,))
    db.commit()
    return jsonify(message="Booking completed", status="completed")


# ---------- student: cancel ----------
@bp.post("/bookings/<int:booking_id>/cancel")
@role_required("student")
def cancel_booking(booking_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM bookings WHERE id=%s AND student_id=%s FOR UPDATE",
                (booking_id, session["user_id"]))
    b = cur.fetchone()
    if not b:
        db.rollback()
        return jsonify(error="Booking not found"), 404
    if b["status"] not in ("pending", "accepted"):
        db.rollback()
        return jsonify(error=f"Cannot cancel a {b['status']} booking"), 409
    cur.execute("UPDATE bookings SET status='cancelled' WHERE id=%s", (booking_id,))
    if b["status"] == "accepted":  # free the slot again
        cur.execute("UPDATE availability_slots SET is_booked=0 WHERE id=%s",
                    (b["slot_id"],))
    db.commit()
    return jsonify(message="Booking cancelled", status="cancelled")


# ---------- history + repeat ----------
@bp.get("/bookings/history")
@login_required
def history():
    uid, role = session["user_id"], session.get("role")
    me_col, other_col = ("student_id", "tutor_id") if role == "student" else ("tutor_id", "student_id")
    sql = f"""SELECT b.id, b.subject, b.notes, b.status, b.repeated_from, b.created_at,
                     b.mode, b.location, b.meeting_link,
                     b.tutor_id, b.student_id, u.name AS other_party,
                     s.slot_date, s.start_time, s.end_time
              FROM bookings b
              JOIN users u ON u.id=b.{other_col}
              JOIN availability_slots s ON s.id=b.slot_id
              WHERE b.{me_col}=%s"""
    params = [uid]
    if request.args.get("status"):
        sql += " AND b.status=%s"
        params.append(request.args["status"])
    sql += " ORDER BY s.slot_date DESC, s.start_time DESC"
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql, params)
    return jsonify([clean(r) for r in cur.fetchall()])


@bp.post("/bookings/<int:booking_id>/repeat")
@role_required("student")
def repeat_booking(booking_id):
    """Rebook the same tutor + subject. Optional body: {"slot_id": N}.
    Without slot_id, tries the same weekday/time one week after the original."""
    data = request.get_json(silent=True) or {}
    cur = get_db().cursor(dictionary=True)
    cur.execute(
        """SELECT b.*, s.slot_date, s.start_time FROM bookings b
           JOIN availability_slots s ON s.id=b.slot_id
           WHERE b.id=%s AND b.student_id=%s""",
        (booking_id, session["user_id"]),
    )
    orig = cur.fetchone()
    if not orig:
        return jsonify(error="Booking not found"), 404

    slot_id = data.get("slot_id")
    if slot_id:
        cur.execute("SELECT tutor_id FROM availability_slots WHERE id=%s", (slot_id,))
        s = cur.fetchone()
        if not s or s["tutor_id"] != orig["tutor_id"]:
            return jsonify(error="Slot must belong to the same tutor"), 400
    else:
        cur.execute(
            """SELECT id FROM availability_slots
               WHERE tutor_id=%s AND slot_date=%s AND start_time=%s AND is_booked=0""",
            (orig["tutor_id"], orig["slot_date"] + timedelta(days=7), orig["start_time"]),
        )
        s = cur.fetchone()
        if not s:
            return jsonify(error="Tutor has no free slot at the same time next week. "
                                 "Pick one from /api/tutors/<id>/availability"), 404
        slot_id = s["id"]

    body, code = create_booking(session["user_id"], slot_id, orig["subject"],
                                orig["notes"], repeated_from=booking_id,
                                mode=orig["mode"], location=orig["location"])
    return jsonify(body), code

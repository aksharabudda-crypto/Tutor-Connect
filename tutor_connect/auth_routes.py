"""Member 3: registration, login/logout, role-based pages, tutor profile APIs."""
from flask import (Blueprint, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from booking_routes import login_required, role_required, clean
from db import get_db

bp = Blueprint("auth", __name__)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name, email = f.get("name", "").strip(), f.get("email", "").strip().lower()
        pw, role = f.get("password", ""), f.get("role")
        if not (name and email and len(pw) >= 6 and role in ("student", "tutor")):
            flash("All fields required; password min 6 characters.")
            return render_template("register.html")
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            flash("Email already registered.")
            return render_template("register.html")
        cur.execute("INSERT INTO users (name,email,password_hash,role) VALUES (%s,%s,%s,%s)",
                    (name, email, generate_password_hash(pw), role))
        if role == "tutor":
            cur.execute("INSERT INTO tutor_profiles (user_id) VALUES (%s)", (cur.lastrowid,))
        db.commit()
        flash("Registered! Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        cur = get_db().cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE email=%s",
                    (request.form.get("email", "").strip().lower(),))
        u = cur.fetchone()
        if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
            session.clear()
            session.update(user_id=u["id"], role=u["role"], name=u["name"])
            return redirect(url_for("index"))
        flash("Invalid email or password.")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/student")
@role_required("student")
def student_page():
    return render_template("student.html")


@bp.route("/tutor")
@role_required("tutor")
def tutor_page():
    return render_template("tutor.html")


# ---- tutor profile APIs ----
@bp.get("/api/tutors")
@login_required
def list_tutors():
    q = f"%{request.args.get('subject', '')}%"
    sql = """SELECT u.id, u.name, p.subjects, p.bio, p.hourly_rate, p.experience_years
             FROM users u JOIN tutor_profiles p ON p.user_id=u.id
             WHERE u.role='tutor' AND p.subjects LIKE %s"""
    params = [q]
    if request.args.get("mode") in ("online", "offline"):
        sql += """ AND EXISTS (SELECT 1 FROM availability_slots s WHERE s.tutor_id=u.id
                   AND s.is_booked=0 AND s.mode IN (%s,'both')
                   AND TIMESTAMP(s.slot_date, s.start_time) > NOW())"""
        params.append(request.args["mode"])
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql + " ORDER BY u.name", params)
    rows = [clean(r) for r in cur.fetchall()]
    for r in rows:
        r["hourly_rate"] = float(r["hourly_rate"] or 0)
    return jsonify(rows)


@bp.route("/api/profile", methods=["GET", "PUT"])
@role_required("tutor")
def profile():
    db = get_db()
    cur = db.cursor(dictionary=True)
    if request.method == "PUT":
        d = request.get_json(silent=True) or {}
        try:
            rate, exp = float(d.get("hourly_rate", 0)), int(d.get("experience_years", 0))
        except ValueError:
            return jsonify(error="Rate and experience must be numbers"), 400
        cur.execute("""UPDATE tutor_profiles SET subjects=%s, bio=%s, hourly_rate=%s,
                       experience_years=%s WHERE user_id=%s""",
                    (d.get("subjects", ""), d.get("bio", ""), rate, exp, session["user_id"]))
        db.commit()
        return jsonify(message="Profile updated")
    cur.execute("SELECT * FROM tutor_profiles WHERE user_id=%s", (session["user_id"],))
    p = clean(cur.fetchone() or {})
    p["hourly_rate"] = float(p.get("hourly_rate") or 0)
    return jsonify(p)

import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from flask import Flask, redirect, render_template, session, url_for
from db import close_db
from auth_routes import bp as auth_bp
from booking_routes import bp as booking_bp

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-me-in-production")
app.teardown_appcontext(close_db)
app.register_blueprint(auth_bp)
app.register_blueprint(booking_bp)


@app.route("/")
def index():
    role = session.get("role")
    if role in ("student", "tutor"):
        return redirect(url_for(f"auth.{role}_page"))
    return redirect(url_for("auth.login"))


if __name__ == "__main__":
    app.run(debug=True)

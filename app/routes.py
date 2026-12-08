from flask import Blueprint, render_template, redirect, url_for
from flask_login import current_user

main = Blueprint("main", __name__)


@main.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.role == "admin":
            return redirect(url_for("admin.dashboard"))
        if current_user.role == "examiner":
            return redirect(url_for("examiner.dashboard"))
        if current_user.role == "student":
            return redirect(url_for("student.dashboard"))

    return render_template("index.html")


@main.route("/health")
def health():
    return {"status": "ok"}

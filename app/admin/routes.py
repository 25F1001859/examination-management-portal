from flask import Blueprint, render_template, redirect, url_for, flash, request
from sqlalchemy import or_

from app import db
from app.models import Course
from app.decorators import role_required
from app.admin.forms import CourseForm

admin = Blueprint("admin", __name__)


@admin.route("/dashboard")
@role_required("admin")
def dashboard():
    return render_template("admin/dashboard.html", course_count=Course.query.count())


@admin.route("/courses")
@role_required("admin")
def courses():
    search = request.args.get("q", "").strip()

    query = Course.query

    if search:
        query = query.filter(or_(Course.code.ilike(f"%{search}%"), Course.name.ilike(f"%{search}%")))

    courses = query.order_by(Course.code).all()

    return render_template("admin/courses.html", courses=courses, search=search)


@admin.route("/courses/new", methods=["GET", "POST"])
@role_required("admin")
def create_course():
    form = CourseForm()

    if request.method == "GET":
        form.status.data = "active"

    if form.validate_on_submit():
        code = form.code.data.strip().upper()

        existing = Course.query.filter_by(code=code).first()

        if existing:
            flash("A course with this code already exists.", "danger")
            return render_template("admin/course_form.html", form=form, title="Add Course")

        course = Course(code=code, name=form.name.data.strip(), description=form.description.data, status=form.status.data)

        db.session.add(course)
        db.session.commit()

        flash("Course created successfully.", "success")
        return redirect(url_for("admin.courses"))

    return render_template("admin/course_form.html", form=form, title="Add Course")


@admin.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_course(course_id):
    course = Course.query.get_or_404(course_id)
    form = CourseForm(obj=course)

    if form.validate_on_submit():
        code = form.code.data.strip().upper()

        existing = Course.query.filter(Course.code == code, Course.id != course.id).first()

        if existing:
            flash("Another course already uses this code.", "danger")
            return render_template("admin/course_form.html", form=form, title="Edit Course")

        course.code = code
        course.name = form.name.data.strip()
        course.description = form.description.data
        course.status = form.status.data

        db.session.commit()

        flash("Course updated successfully.", "success")
        return redirect(url_for("admin.courses"))

    return render_template("admin/course_form.html", form=form, title="Edit Course")


@admin.route("/courses/<int:course_id>/delete", methods=["POST"])
@role_required("admin")
def delete_course(course_id):
    course = Course.query.get_or_404(course_id)

    if course.examinations:
        flash("This course has examinations. Deactivate it instead of deleting it.", "warning")
    else:
        db.session.delete(course)
        db.session.commit()
        flash("Course deleted successfully.", "success")

    return redirect(url_for("admin.courses"))

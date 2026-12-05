from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from sqlalchemy import or_
from app import db
from app.models import Course, Examination, User, Rubric, Evaluation, Booking, Slot
from app.decorators import role_required
from app.admin.forms import CourseForm, ExaminationForm, RubricForm

admin = Blueprint("admin", __name__)


def set_exam_course_choices(form, current_course_id=None):
    query = Course.query
    if current_course_id:
        query = query.filter(or_(Course.status == "active", Course.id == current_course_id))
    else:
        query = query.filter_by(status="active")
    courses = query.order_by(Course.code).all()
    form.course_id.choices = [(course.id, f"{course.code} - {course.name}") for course in courses]
    return courses


def get_exam_times(form):
    try:
        return [
            datetime.strptime(form.slot_creation_start.data, "%d/%m/%y %H:%M"),
            datetime.strptime(form.slot_creation_end.data, "%d/%m/%y %H:%M"),
            datetime.strptime(form.booking_start.data, "%d/%m/%y %H:%M"),
            datetime.strptime(form.booking_end.data, "%d/%m/%y %H:%M")
        ]
    except (TypeError, ValueError):
        return None

def valid_exam_timeline(form):
    times = get_exam_times(form)
    if not times:
        flash("Enter valid dates and times for all four timeline fields.", "danger")
        return None

    slot_start, slot_end, booking_start, booking_end = times

    if slot_start >= slot_end:
        flash("Slot creation end must be after its start.", "danger")
        return None

    if slot_end > booking_start:
        flash("Slot creation must end before student booking begins.", "danger")
        return None

    if booking_start >= booking_end:
        flash("Booking end must be after its start.", "danger")
        return None

    return times


def fill_examination(exam, form, times):
    exam.course_id = form.course_id.data
    exam.name = form.name.data.strip()
    exam.exam_type = form.exam_type.data.strip()
    exam.duration = form.duration.data
    exam.max_marks = form.max_marks.data
    exam.slot_creation_start = times[0]
    exam.slot_creation_end = times[1]
    exam.booking_start = times[2]
    exam.booking_end = times[3]
    exam.status = form.status.data

def exam_has_evaluations(exam_id):
    evaluation = (Evaluation.query.join(Booking).join(Slot).filter(Slot.exam_id == exam_id).first())
    return evaluation is not None

@admin.route("/dashboard")
@role_required("admin")
def dashboard():
    return render_template("admin/dashboard.html", course_count=Course.query.count(), examination_count=Examination.query.count(), examiner_count=User.query.filter_by(role="examiner").count(), pending_examiner_count=User.query.filter_by(role="examiner", status="pending").count())


# ---------------- COURSE MANAGEMENT ----------------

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
        if Course.query.filter_by(code=code).first():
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


# ---------------- EXAMINATION MANAGEMENT ----------------

@admin.route("/examinations")
@role_required("admin")
def examinations():
    search = request.args.get("q", "").strip()
    query = Examination.query.join(Course)
    if search:
        query = query.filter(or_(Examination.name.ilike(f"%{search}%"), Examination.exam_type.ilike(f"%{search}%"), Course.code.ilike(f"%{search}%"), Course.name.ilike(f"%{search}%")))
    exams = query.order_by(Examination.created_at.desc()).all()
    return render_template("admin/examinations.html", exams=exams, search=search)


@admin.route("/examinations/new", methods=["GET", "POST"])
@role_required("admin")
def create_examination():
    form = ExaminationForm()
    available_courses = set_exam_course_choices(form)

    if not available_courses:
        flash("Create or activate a course before adding an examination.", "warning")
        return redirect(url_for("admin.courses"))

    if request.method == "GET":
        form.status.data = "draft"

    if form.validate_on_submit():
        times = valid_exam_timeline(form)
        if times:
            exam = Examination()
            fill_examination(exam, form, times)
            db.session.add(exam)
            db.session.commit()
            flash("Examination created successfully.", "success")
            return redirect(url_for("admin.examinations"))

    return render_template("admin/examination_form.html", form=form, title="Add Examination")


@admin.route("/examinations/<int:exam_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_examination(exam_id):
    exam = Examination.query.get_or_404(exam_id)
    form = ExaminationForm(obj=exam)
    set_exam_course_choices(form, exam.course_id)

    if request.method == "GET":
        form.slot_creation_start.data = exam.slot_creation_start.strftime("%d/%m/%y %H:%M") if exam.slot_creation_start else ""
        form.slot_creation_end.data = exam.slot_creation_end.strftime("%d/%m/%y %H:%M") if exam.slot_creation_end else ""
        form.booking_start.data = exam.booking_start.strftime("%d/%m/%y %H:%M") if exam.booking_start else ""
        form.booking_end.data = exam.booking_end.strftime("%d/%m/%y %H:%M") if exam.booking_end else ""

    if form.validate_on_submit():
        times = valid_exam_timeline(form)
        if times:
            fill_examination(exam, form, times)
            db.session.commit()
            flash("Examination updated successfully.", "success")
            return redirect(url_for("admin.examinations"))

    return render_template("admin/examination_form.html", form=form, title="Edit Examination")


@admin.route("/examinations/<int:exam_id>/delete", methods=["POST"])
@role_required("admin")
def delete_examination(exam_id):
    exam = Examination.query.get_or_404(exam_id)

    if exam.slots or exam.rubrics:
        flash("This examination already has slots or rubrics. It cannot be deleted; change its status instead.", "warning")
    else:
        db.session.delete(exam)
        db.session.commit()
        flash("Examination deleted successfully.", "success")

    return redirect(url_for("admin.examinations"))


# ---------------- EXAMINER MANAGEMENT ----------------

@admin.route("/examiners")
@role_required("admin")
def examiners():
    search = request.args.get("q", "").strip()
    query = User.query.filter_by(role="examiner")

    if search:
        query = query.filter(or_(User.name.ilike(f"%{search}%"), User.email.ilike(f"%{search}%"), User.department.ilike(f"%{search}%")))

    examiner_list = query.order_by(User.created_at.desc()).all()
    return render_template("admin/examiners.html", examiners=examiner_list, search=search)


@admin.route("/examiners/<int:examiner_id>/approve", methods=["POST"])
@role_required("admin")
def approve_examiner(examiner_id):
    examiner = User.query.filter_by(id=examiner_id, role="examiner").first_or_404()
    examiner.status = "approved"
    db.session.commit()
    flash(f"{examiner.name}'s account has been approved.", "success")
    return redirect(url_for("admin.examiners"))


@admin.route("/examiners/<int:examiner_id>/deactivate", methods=["POST"])
@role_required("admin")
def deactivate_examiner(examiner_id):
    examiner = User.query.filter_by(id=examiner_id, role="examiner").first_or_404()
    examiner.status = "deactivated"
    db.session.commit()
    flash(f"{examiner.name}'s account has been deactivated.", "warning")
    return redirect(url_for("admin.examiners"))


@admin.route("/examiners/<int:examiner_id>/reactivate", methods=["POST"])
@role_required("admin")
def reactivate_examiner(examiner_id):
    examiner = User.query.filter_by(id=examiner_id, role="examiner").first_or_404()
    examiner.status = "approved"
    db.session.commit()
    flash(f"{examiner.name}'s account has been reactivated.", "success")
    return redirect(url_for("admin.examiners"))

# ---------------- RUBRIC MANAGEMENT ----------------

@admin.route("/examinations/<int:exam_id>/rubrics")
@role_required("admin")
def rubrics(exam_id):
    exam = Examination.query.get_or_404(exam_id)
    rubric_list = Rubric.query.filter_by(exam_id=exam.id).all()

    total_marks = sum(r.max_marks for r in rubric_list)

    return render_template("admin/rubrics.html", exam=exam, rubrics=rubric_list, total_marks=total_marks)


@admin.route("/examinations/<int:exam_id>/rubrics/new", methods=["GET", "POST"])
@role_required("admin")
def create_rubric(exam_id):
    exam = Examination.query.get_or_404(exam_id)
    form = RubricForm()

    if exam_has_evaluations(exam.id):
        flash("Rubrics cannot be changed after evaluations have been submitted.", "warning")
        return redirect(url_for("admin.rubrics", exam_id=exam.id))

    if form.validate_on_submit():
        current_total = sum(r.max_marks for r in exam.rubrics)

        if current_total + form.max_marks.data > exam.max_marks:
            flash("Total rubric marks cannot exceed the examination maximum marks.", "danger")
        else:
            rubric = Rubric(exam_id=exam.id, criterion_name=form.criterion_name.data.strip(), max_marks=form.max_marks.data, weightage=form.weightage.data or 1.0, description=form.description.data)
            db.session.add(rubric)
            db.session.commit()

            flash("Rubric criterion added successfully.", "success")
            return redirect(url_for("admin.rubrics", exam_id=exam.id))

    return render_template("admin/rubric_form.html", form=form, title="Add Rubric Criterion", exam=exam)


@admin.route("/rubrics/<int:rubric_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_rubric(rubric_id):
    rubric = Rubric.query.get_or_404(rubric_id)
    exam = Examination.query.get_or_404(rubric.exam_id)
    form = RubricForm(obj=rubric)

    if exam_has_evaluations(exam.id):
        flash("Rubrics cannot be changed after evaluations have been submitted.", "warning")
        return redirect(url_for("admin.rubrics", exam_id=exam.id))

    if form.validate_on_submit():
        other_total = sum(r.max_marks for r in exam.rubrics if r.id != rubric.id)

        if other_total + form.max_marks.data > exam.max_marks:
            flash("Total rubric marks cannot exceed the examination maximum marks.", "danger")
        else:
            rubric.criterion_name = form.criterion_name.data.strip()
            rubric.max_marks = form.max_marks.data
            rubric.weightage = form.weightage.data or 1.0
            rubric.description = form.description.data

            db.session.commit()

            flash("Rubric criterion updated successfully.", "success")
            return redirect(url_for("admin.rubrics", exam_id=exam.id))

    return render_template("admin/rubric_form.html", form=form, title="Edit Rubric Criterion", exam=exam)


@admin.route("/rubrics/<int:rubric_id>/delete", methods=["POST"])
@role_required("admin")
def delete_rubric(rubric_id):
    rubric = Rubric.query.get_or_404(rubric_id)
    exam_id = rubric.exam_id

    if exam_has_evaluations(exam_id):
        flash("Rubrics cannot be deleted after evaluations have been submitted.", "warning")
    else:
        db.session.delete(rubric)
        db.session.commit()
        flash("Rubric criterion deleted.", "success")

    return redirect(url_for("admin.rubrics", exam_id=exam_id))


# ---------------- EXAMINER ASSIGNMENT ----------------

@admin.route("/examinations/<int:exam_id>/assign-examiners", methods=["GET", "POST"])
@role_required("admin")
def assign_examiners(exam_id):
    exam = Examination.query.get_or_404(exam_id)

    available_examiners = User.query.filter_by(role="examiner", status="approved").order_by(User.name).all()

    if request.method == "POST":
        selected_ids = request.form.getlist("examiner_ids", type=int)

        exam.examiners = [examiner for examiner in available_examiners if examiner.id in selected_ids]

        db.session.commit()

        flash("Examiner assignments updated successfully.", "success")
        return redirect(url_for("admin.examinations"))

    return render_template("admin/assign_examiners.html", exam=exam, examiners=available_examiners)

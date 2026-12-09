from datetime import datetime
import math

from flask import Blueprint, render_template, redirect, url_for, flash, abort, request
from flask_login import current_user

from app import db
from app.models import Examination, Slot, Booking, Rubric, Evaluation
from app.decorators import role_required
from app.examiner.forms import SlotForm, EvaluationForm

examiner = Blueprint("examiner", __name__)


def get_assigned_examination(exam_id):
    exam = Examination.query.get_or_404(exam_id)

    if exam not in current_user.assigned_examinations:
        abort(403)

    return exam


def slot_creation_open(exam):
    now = datetime.now()

    return (
        exam.status == "slot creation"
        and exam.slot_creation_start is not None
        and exam.slot_creation_end is not None
        and exam.slot_creation_start <= now <= exam.slot_creation_end
    )


def booking_started(exam):
    return (
        exam.status in ["open booking", "closed", "completed"]
        or (exam.booking_start is not None and datetime.now() >= exam.booking_start)
    )


def parse_slot_date(form):
    try:
        return datetime.strptime(form.date.data.strip(), "%d/%m/%y").date()
    except (AttributeError, TypeError, ValueError):
        return None


def has_overlapping_slot(date, start_time, end_time, exclude_id=None):
    query = Slot.query.filter(
        Slot.examiner_id == current_user.id,
        Slot.date == date,
        Slot.status != "cancelled",
        Slot.start_time < end_time,
        Slot.end_time > start_time
    )

    if exclude_id is not None:
        query = query.filter(Slot.id != exclude_id)

    return query.first() is not None


def slot_date_is_valid(date):
    return date is not None and date >= datetime.now().date()


@examiner.route("/dashboard")
@role_required("examiner")
def dashboard():
    assigned_exams = current_user.assigned_examinations
    created_slots = Slot.query.filter_by(examiner_id=current_user.id).order_by(Slot.date, Slot.start_time).all()

    booked_count = Booking.query.join(Slot).filter(
        Slot.examiner_id == current_user.id,
        Booking.status.in_(["booked", "completed"])
    ).count()

    pending_count = Booking.query.join(Slot).outerjoin(Evaluation, Evaluation.booking_id == Booking.id).filter(
        Slot.examiner_id == current_user.id,
        Booking.status == "booked",
        Evaluation.id.is_(None)
    ).count()

    return render_template("examiner/dashboard.html", exams=assigned_exams, slots=created_slots, now=datetime.now(), booked_count=booked_count, pending_count=pending_count)


@examiner.route("/slots")
@role_required("examiner")
def slots():
    slot_list = Slot.query.filter_by(examiner_id=current_user.id).order_by(Slot.date, Slot.start_time).all()

    return render_template("examiner/slots.html", slots=slot_list, now=datetime.now())


@examiner.route("/slots/new/<int:exam_id>", methods=["GET", "POST"])
@role_required("examiner")
def create_slot(exam_id):
    exam = get_assigned_examination(exam_id)

    if not slot_creation_open(exam):
        flash("Slot creation is not currently open for this examination.", "warning")
        return redirect(url_for("examiner.dashboard"))

    form = SlotForm()

    if form.validate_on_submit():
        slot_date = parse_slot_date(form)

        if not slot_date_is_valid(slot_date):
            flash("Enter a valid date in DD/MM/YY format. Past dates are not allowed.", "danger")
        elif form.start_time.data >= form.end_time.data:
            flash("End time must be after start time.", "danger")
        elif has_overlapping_slot(slot_date, form.start_time.data, form.end_time.data):
            flash("This slot overlaps with another slot you have created.", "danger")
        else:
            slot = Slot(
                exam_id=exam.id,
                examiner_id=current_user.id,
                date=slot_date,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                capacity=form.capacity.data,
                status="available"
            )

            db.session.add(slot)
            db.session.commit()

            flash("Examination slot created successfully.", "success")
            return redirect(url_for("examiner.slots"))

    return render_template("examiner/slot_form.html", form=form, title="Create Slot", exam=exam)


@examiner.route("/slots/<int:slot_id>/edit", methods=["GET", "POST"])
@role_required("examiner")
def edit_slot(slot_id):
    slot = Slot.query.filter_by(id=slot_id, examiner_id=current_user.id).first_or_404()
    exam = slot.examination

    if booking_started(exam):
        flash("Slots cannot be edited after student booking begins.", "warning")
        return redirect(url_for("examiner.slots"))

    if slot.status in ["cancelled", "completed"]:
        flash("This slot cannot be edited.", "warning")
        return redirect(url_for("examiner.slots"))

    if any(booking.status == "booked" for booking in slot.bookings):
        flash("A slot with active bookings cannot be edited.", "warning")
        return redirect(url_for("examiner.slots"))

    form = SlotForm(obj=slot)

    if request.method == "GET":
        form.date.data = slot.date.strftime("%d/%m/%y")

    if form.validate_on_submit():
        slot_date = parse_slot_date(form)

        if not slot_date_is_valid(slot_date):
            flash("Enter a valid date in DD/MM/YY format. Past dates are not allowed.", "danger")
        elif form.start_time.data >= form.end_time.data:
            flash("End time must be after start time.", "danger")
        elif has_overlapping_slot(slot_date, form.start_time.data, form.end_time.data, exclude_id=slot.id):
            flash("This slot overlaps with another slot you have created.", "danger")
        else:
            slot.date = slot_date
            slot.start_time = form.start_time.data
            slot.end_time = form.end_time.data
            slot.capacity = form.capacity.data

            db.session.commit()

            flash("Slot updated successfully.", "success")
            return redirect(url_for("examiner.slots"))

    return render_template("examiner/slot_form.html", form=form, title="Edit Slot", exam=exam)


@examiner.route("/slots/<int:slot_id>/delete", methods=["POST"])
@role_required("examiner")
def delete_slot(slot_id):
    slot = Slot.query.filter_by(id=slot_id, examiner_id=current_user.id).first_or_404()
    exam = slot.examination

    if booking_started(exam):
        flash("Slots cannot be removed after student booking begins.", "warning")
    elif slot.bookings:
        flash("This slot has booking records and cannot be deleted.", "warning")
    else:
        db.session.delete(slot)
        db.session.commit()
        flash("Slot deleted successfully.", "success")

    return redirect(url_for("examiner.slots"))

# ---------------- BOOKED STUDENTS AND EVALUATIONS ----------------

@examiner.route("/slots/<int:slot_id>/students")
@role_required("examiner")
def slot_students(slot_id):
    slot = Slot.query.filter_by(id=slot_id, examiner_id=current_user.id).first_or_404()
    bookings = Booking.query.filter(Booking.slot_id == slot.id, Booking.status != "cancelled").order_by(Booking.booking_date).all()
    return render_template("examiner/slot_students.html", slot=slot, bookings=bookings)


@examiner.route("/evaluations")
@role_required("examiner")
def evaluations():
    pending = Booking.query.join(Slot).outerjoin(Evaluation, Evaluation.booking_id == Booking.id).filter(
        Slot.examiner_id == current_user.id,
        Booking.status == "booked",
        Evaluation.id.is_(None)
    ).order_by(Slot.date, Slot.start_time, Booking.booking_date).all()

    return render_template("examiner/evaluations.html", bookings=pending)


@examiner.route("/bookings/<int:booking_id>/evaluate", methods=["GET", "POST"])
@role_required("examiner")
def evaluate_booking(booking_id):
    booking = Booking.query.join(Slot).filter(
        Booking.id == booking_id,
        Slot.examiner_id == current_user.id
    ).first_or_404()

    if booking.status != "booked":
        flash("This booking is no longer awaiting evaluation.", "warning")
        return redirect(url_for("examiner.slot_students", slot_id=booking.slot_id))

    if booking.evaluation:
        flash("This student has already been evaluated.", "warning")
        return redirect(url_for("examiner.slot_students", slot_id=booking.slot_id))

    exam = booking.slot.examination
    rubrics = Rubric.query.filter_by(exam_id=exam.id).order_by(Rubric.id).all()

    if not rubrics:
        flash("This examination has no evaluation rubrics. Contact Admin.", "warning")
        return redirect(url_for("examiner.slot_students", slot_id=booking.slot_id))

    form = EvaluationForm()

    if form.validate_on_submit():
        criterion_marks = {}
        total_marks = 0.0

        for rubric in rubrics:
            raw_mark = request.form.get(f"marks_{rubric.id}", "").strip()

            try:
                mark = float(raw_mark)
            except (ValueError, TypeError):
                flash(f"Enter valid marks for {rubric.criterion_name}.", "danger")
                return render_template("examiner/evaluation_form.html", form=form, booking=booking, rubrics=rubrics)

            if not math.isfinite(mark) or mark < 0 or mark > rubric.max_marks:
                flash(f"Marks for {rubric.criterion_name} must be between 0 and {rubric.max_marks}.", "danger")
                return render_template("examiner/evaluation_form.html", form=form, booking=booking, rubrics=rubrics)

            criterion_marks[str(rubric.id)] = mark
            total_marks += mark

        if total_marks > exam.max_marks:
            flash("Total marks cannot exceed the examination maximum marks.", "danger")
            return render_template("examiner/evaluation_form.html", form=form, booking=booking, rubrics=rubrics)

        evaluation = Evaluation(
            booking_id=booking.id,
            examiner_id=current_user.id,
            marks=total_marks,
            criterion_marks=criterion_marks,
            remarks=form.remarks.data.strip() if form.remarks.data else None,
            published=True
        )

        booking.status = "completed"
        db.session.add(evaluation)

        other_pending = Booking.query.filter(
            Booking.slot_id == booking.slot_id,
            Booking.status == "booked",
            Booking.id != booking.id
        ).first()

        if other_pending is None:
            booking.slot.status = "completed"

        db.session.commit()

        flash("Evaluation submitted and result published successfully.", "success")
        return redirect(url_for("examiner.slot_students", slot_id=booking.slot_id))

    return render_template("examiner/evaluation_form.html", form=form, booking=booking, rubrics=rubrics)

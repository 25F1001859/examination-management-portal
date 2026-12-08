from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, flash, abort
from flask_login import current_user

from app import db
from app.models import Examination, Slot, Booking
from app.decorators import role_required
from app.examiner.forms import SlotForm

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

    return render_template("examiner/dashboard.html", exams=assigned_exams, slots=created_slots, now=datetime.now())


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

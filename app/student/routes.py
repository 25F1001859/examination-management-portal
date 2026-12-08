from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import current_user
from sqlalchemy import or_, update

from app import db
from app.models import Course, Examination, Slot, Booking, Evaluation
from app.decorators import role_required

student = Blueprint("student", __name__)


def booking_window_open(exam):
    now = datetime.now()
    return (
        exam.status == "open booking"
        and exam.booking_start is not None
        and exam.booking_end is not None
        and exam.booking_start <= now <= exam.booking_end
    )


def booked_seat_count(slot_id):
    return Booking.query.filter_by(slot_id=slot_id, status="booked").count()


def available_seats(slot):
    return max(slot.capacity - booked_seat_count(slot.id), 0)


def student_has_booking_for_exam(exam_id):
    return Booking.query.join(Slot).filter(
        Booking.student_id == current_user.id,
        Booking.status == "booked",
        Slot.exam_id == exam_id
    ).first() is not None


@student.route("/dashboard")
@role_required("student")
def dashboard():
    now = datetime.now()

    available_exam_count = Examination.query.filter(
        Examination.status == "open booking",
        Examination.booking_start <= now,
        Examination.booking_end >= now
    ).count()

    active_bookings = Booking.query.filter_by(student_id=current_user.id, status="booked").count()

    published_results = Evaluation.query.join(Booking).filter(
        Booking.student_id == current_user.id,
        Evaluation.published.is_(True)
    ).count()

    upcoming_bookings = Booking.query.join(Slot).filter(
        Booking.student_id == current_user.id,
        Booking.status == "booked",
        Slot.date >= now.date()
    ).order_by(Slot.date, Slot.start_time).all()
    upcoming_bookings = [b for b in upcoming_bookings if datetime.combine(b.slot.date, b.slot.start_time) > now][:5]

    return render_template(
        "student/dashboard.html",
        available_exam_count=available_exam_count,
        active_bookings=active_bookings,
        published_results=published_results,
        upcoming_bookings=upcoming_bookings
    )


@student.route("/examinations")
@role_required("student")
def examinations():
    now = datetime.now()
    search = request.args.get("q", "").strip()
    exam_type = request.args.get("type", "").strip()

    query = Examination.query.join(Course, Course.id == Examination.course_id).filter(
        Examination.status == "open booking",
        Examination.booking_start <= now,
        Examination.booking_end >= now
    )

    if search:
        query = query.filter(or_(
            Examination.name.ilike(f"%{search}%"),
            Examination.exam_type.ilike(f"%{search}%"),
            Course.code.ilike(f"%{search}%"),
            Course.name.ilike(f"%{search}%")
        ))

    if exam_type:
        query = query.filter(Examination.exam_type.ilike(exam_type))

    exam_list = query.order_by(Examination.booking_end).all()

    return render_template("student/examinations.html", exams=exam_list, search=search, exam_type=exam_type, now=now)


@student.route("/examinations/<int:exam_id>/slots")
@role_required("student")
def examination_slots(exam_id):
    exam = Examination.query.get_or_404(exam_id)

    if not booking_window_open(exam):
        flash("Booking is not currently open for this examination.", "warning")
        return redirect(url_for("student.examinations"))

    if student_has_booking_for_exam(exam.id):
        flash("You already have an active booking for this examination.", "info")
        return redirect(url_for("student.bookings"))

    now = datetime.now()

    slot_list = Slot.query.filter(
        Slot.exam_id == exam.id,
        Slot.status.in_(["available", "full"])
    ).order_by(Slot.date, Slot.start_time).all()

    slots = []
    for slot in slot_list:
        slot_start = datetime.combine(slot.date, slot.start_time)
        seats = available_seats(slot)
        if seats > 0 and slot_start > now:
            slots.append((slot, seats))

    return render_template("student/slots.html", exam=exam, slots=slots, now=now)


@student.route("/slots/<int:slot_id>/book", methods=["POST"])
@role_required("student")
def book_slot(slot_id):
    # A no-op UPDATE obtains SQLite's write lock before checking capacity.
    # This keeps the capacity check and booking insert in the same transaction.
    result = db.session.execute(update(Slot).where(Slot.id == slot_id).values(capacity=Slot.capacity))

    if result.rowcount == 0:
        db.session.rollback()
        abort(404)

    slot = Slot.query.filter_by(id=slot_id).first_or_404()
    exam = slot.examination
    exam_id = exam.id
    now = datetime.now()

    if not booking_window_open(exam):
        db.session.rollback()
        flash("Booking is not currently open for this examination.", "warning")
        return redirect(url_for("student.examinations"))

    if slot.status not in ["available", "full"]:
        db.session.rollback()
        flash("This slot is not available for booking.", "warning")
        return redirect(url_for("student.examination_slots", exam_id=exam.id))

    if datetime.combine(slot.date, slot.start_time) <= now:
        db.session.rollback()
        flash("This examination slot has already started or passed.", "warning")
        return redirect(url_for("student.examination_slots", exam_id=exam.id))

    if student_has_booking_for_exam(exam.id):
        db.session.rollback()
        flash("You already have an active booking for this examination.", "warning")
        return redirect(url_for("student.bookings"))

    booked_count = booked_seat_count(slot.id)

    if booked_count >= slot.capacity:
        slot.status = "full"
        db.session.commit()
        flash("This slot is full. Please choose another slot.", "warning")
        return redirect(url_for("student.examination_slots", exam_id=exam.id))

    booking = Booking(student_id=current_user.id, slot_id=slot.id, status="booked")
    db.session.add(booking)

    if booked_count + 1 >= slot.capacity:
        slot.status = "full"
    else:
        slot.status = "available"

    db.session.commit()

    flash("Examination slot booked successfully.", "success")
    return redirect(url_for("student.bookings"))


@student.route("/bookings")
@role_required("student")
def bookings():
    booking_list = Booking.query.filter_by(student_id=current_user.id).order_by(Booking.booking_date.desc()).all()
    return render_template("student/bookings.html", bookings=booking_list, now=datetime.now())


@student.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@role_required("student")
def cancel_booking(booking_id):
    booking = Booking.query.filter_by(id=booking_id, student_id=current_user.id).first_or_404()
    slot_id = booking.slot_id

    # Serialize SQLite writes before changing the booking and slot availability.
    db.session.execute(update(Slot).where(Slot.id == slot_id).values(capacity=Slot.capacity))
    db.session.refresh(booking)

    slot = booking.slot
    exam = slot.examination

    if booking.status != "booked":
        db.session.rollback()
        flash("This booking is no longer active.", "warning")
    elif exam.booking_end is None or datetime.now() > exam.booking_end:
        db.session.rollback()
        flash("The cancellation deadline has passed.", "warning")
    else:
        booking.status = "cancelled"
        if slot.status == "full":
            slot.status = "available"
        db.session.commit()
        flash("Booking cancelled successfully.", "success")

    return redirect(url_for("student.bookings"))

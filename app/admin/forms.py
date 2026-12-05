from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField, SubmitField, IntegerField, FloatField
from wtforms.validators import DataRequired, Length, Optional, NumberRange


class CourseForm(FlaskForm):
    code = StringField("Course Code", validators=[DataRequired(), Length(max=20)])
    name = StringField("Course Name", validators=[DataRequired(), Length(max=150)])
    description = TextAreaField("Description", validators=[Optional()])
    status = SelectField("Status", choices=[("active", "Active"), ("inactive", "Inactive")])
    submit = SubmitField("Save Course")


class ExaminationForm(FlaskForm):
    course_id = SelectField("Course", coerce=int, validators=[DataRequired()])
    name = StringField("Examination Name", validators=[DataRequired(), Length(max=150)])
    exam_type = StringField("Examination Type", validators=[DataRequired(), Length(max=30)])
    duration = IntegerField("Duration (minutes)", validators=[DataRequired(), NumberRange(min=1)])
    max_marks = IntegerField("Maximum Marks", validators=[DataRequired(), NumberRange(min=1)])
    slot_creation_start = StringField("Slot Creation Starts", validators=[DataRequired()], render_kw={"placeholder": "DD/MM/YY HH:MM"})
    slot_creation_end = StringField("Slot Creation Ends", validators=[DataRequired()], render_kw={"placeholder": "DD/MM/YY HH:MM"})
    booking_start = StringField("Booking Starts", validators=[DataRequired()], render_kw={"placeholder": "DD/MM/YY HH:MM"})
    booking_end = StringField("Booking Ends", validators=[DataRequired()], render_kw={"placeholder": "DD/MM/YY HH:MM"})
    status = SelectField("Status", choices=[("draft", "Draft"), ("slot creation", "Slot Creation"), ("open booking", "Open Booking"), ("closed", "Closed"), ("completed", "Completed")], validators=[DataRequired()])
    submit = SubmitField("Save Examination")

class RubricForm(FlaskForm):
    criterion_name = StringField("Criterion Name", validators=[DataRequired(), Length(max=150)])
    max_marks = FloatField("Maximum Marks", validators=[DataRequired(), NumberRange(min=0.01)])
    weightage = FloatField("Weightage", default=1.0, validators=[Optional(), NumberRange(min=0)])
    description = TextAreaField("Description", validators=[Optional()])
    submit = SubmitField("Save Criterion")


from flask_wtf import FlaskForm
from wtforms import StringField, TimeField, IntegerField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, NumberRange, Optional, Length


class SlotForm(FlaskForm):
    date = StringField("Examination Date", validators=[DataRequired()], render_kw={"placeholder": "DD/MM/YY", "inputmode": "numeric"})
    start_time = TimeField("Start Time", format="%H:%M", validators=[DataRequired()])
    end_time = TimeField("End Time", format="%H:%M", validators=[DataRequired()])
    capacity = IntegerField("Maximum Student Capacity", validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField("Save Slot")


class EvaluationForm(FlaskForm):
    remarks = TextAreaField("Remarks", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Submit Evaluation")

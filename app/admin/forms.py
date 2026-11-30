from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField, SubmitField
from wtforms.validators import DataRequired, Length, Optional


class CourseForm(FlaskForm):
    code = StringField("Course Code", validators=[DataRequired(), Length(max=20)])
    name = StringField("Course Name", validators=[DataRequired(), Length(max=150)])
    description = TextAreaField("Description", validators=[Optional()])
    status = SelectField("Status", choices=[("active", "Active"), ("inactive", "Inactive")])
    submit = SubmitField("Save Course")

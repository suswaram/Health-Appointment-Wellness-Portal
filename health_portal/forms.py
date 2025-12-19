from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import IntegerField, PasswordField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, NumberRange


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6)])
    submit = SubmitField("Sign in")


class RegisterForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6)])
    submit = SubmitField("Create account")


class QueryForm(FlaskForm):
    question = TextAreaField(
        "Clinical question",
        validators=[DataRequired(), Length(min=5, max=4000)],
        render_kw={"rows": 4, "placeholder": "e.g., What’s the recommended dosage for pediatric asthma?"},
    )
    top_k = IntegerField(
        "How many sources to retrieve",
        validators=[DataRequired(), NumberRange(min=1, max=12)],
        default=4,
    )
    submit = SubmitField("Ask")


class UploadForm(FlaskForm):
    files = FileField(
        "Upload PDFs / TXTs",
        validators=[
            DataRequired(),
            FileAllowed(["pdf", "txt"], "Only .pdf or .txt files are allowed."),
        ],
        render_kw={"multiple": True},
    )
    submit = SubmitField("Upload")

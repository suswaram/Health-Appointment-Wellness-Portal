from flask import Flask, render_template, url_for, flash, redirect, request, jsonify, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, current_user, logout_user, login_required
from models import db, User, Appointment, HealthRecord, WellnessArticle
from forms import RegistrationForm, LoginForm, AppointmentForm, HealthRecordForm
import os
import secrets
from datetime import datetime
import csv
import io
from sqlalchemy import func

app = Flask(__name__)
app.config['SECRET_KEY'] = '5791628bb0b13ce0c676dfde280ba245'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['UPLOAD_FOLDER'] = os.path.join(os.getcwd(), 'health_portal/static/uploads')

# Ensure upload folder exists
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route("/")
@app.route("/home")
def home():
    return render_template('index.html')

@app.route("/register", methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        user = User(username=form.username.data, email=form.email.data, password=hashed_password, role=form.role.data)
        db.session.add(user)
        db.session.commit()
        flash('Your account has been created! You can now log in', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', title='Register', form=form)

@app.route("/login", methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and bcrypt.check_password_hash(user.password, form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('home'))
        else:
            flash('Login Unsuccessful. Please check email and password', 'danger')
    return render_template('login.html', title='Login', form=form)

@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route("/appointment/new", methods=['GET', 'POST'])
@login_required
def new_appointment():
    form = AppointmentForm()
    # Populate doctor choices
    doctors = User.query.filter_by(role='doctor').all()
    form.doctor.choices = [(d.id, d.username) for d in doctors]
    
    if form.validate_on_submit():
        # Combine date and time
        dt = datetime.combine(form.date.data, form.time.data)
        
        # Check double booking
        existing_appt = Appointment.query.filter_by(doctor_id=form.doctor.data, date_time=dt).first()
        if existing_appt:
            flash('This slot is already booked. Please choose another time.', 'danger')
            return render_template('create_appointment.html', title='New Appointment', form=form)
        
        appointment = Appointment(patient_id=current_user.id, doctor_id=form.doctor.data, date_time=dt, reason=form.reason.data)
        db.session.add(appointment)
        db.session.commit()
        flash('Appointment created!', 'success')
        return redirect(url_for('appointments'))
    return render_template('create_appointment.html', title='New Appointment', form=form)

@app.route("/appointments")
@login_required
def appointments():
    if current_user.role == 'doctor':
        appointments = Appointment.query.filter_by(doctor_id=current_user.id).all()
    else:
        appointments = Appointment.query.filter_by(patient_id=current_user.id).all()
    return render_template('appointments.html', appointments=appointments)

def save_file(form_file):
    random_hex = secrets.token_hex(8)
    _, f_ext = os.path.splitext(form_file.filename)
    file_fn = random_hex + f_ext
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], file_fn)
    form_file.save(file_path)
    return file_fn

@app.route("/records/new", methods=['GET', 'POST'])
@login_required
def new_record():
    form = HealthRecordForm()
    if form.validate_on_submit():
        if form.file.data:
            file_file = save_file(form.file.data)
            record = HealthRecord(patient_id=current_user.id, file_path=file_file, description=form.description.data)
            db.session.add(record)
            db.session.commit()
            flash('Health Record uploaded!', 'success')
            return redirect(url_for('records'))
    return render_template('upload_record.html', title='Upload Health Record', form=form)

@app.route("/records")
@login_required
def records():
    records = HealthRecord.query.filter_by(patient_id=current_user.id).all()
    return render_template('records.html', records=records)

@app.route("/wellness")
def wellness():
    articles = WellnessArticle.query.all()
    return render_template('wellness.html', articles=articles)

@app.route("/chat")
def chat():
    return render_template('chat.html')

@app.route("/api/chat", methods=['POST'])
def chat_api():
    data = request.get_json()
    message = data.get('message', '').lower()
    
    if 'appointment' in message:
        response = "You can book an appointment in the Appointments section. We have many doctors available."
    elif 'record' in message or 'report' in message:
        response = "You can upload and view your health records in the Health Records section."
    elif 'wellness' in message:
        response = "Check out our Wellness Tips section for the latest articles on diet and exercise."
    elif 'hello' in message or 'hi' in message:
        response = "Hello! How can I assist you today?"
    else:
        response = "I'm sorry, I didn't understand that. Please ask about appointments, records, or wellness tips."
        
    return jsonify({'response': response})

@app.route("/analytics")
@login_required
def analytics():
    # Only allow doctors and admins
    if current_user.role == 'patient':
        flash('Access Denied', 'danger')
        return redirect(url_for('home'))
        
    # Appointment trends (count per day)
    # SQLite doesn't have Date() function easily used in group_by without more complex SQL logic,
    # so we'll just count total appointments for now or group by status.
    appt_status_counts = db.session.query(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status).all()
    appt_labels = [s[0] for s in appt_status_counts]
    appt_values = [s[1] for s in appt_status_counts]
    
    # User demographics (roles)
    user_role_counts = db.session.query(User.role, func.count(User.id)).group_by(User.role).all()
    user_labels = [r[0] for r in user_role_counts]
    user_values = [r[1] for r in user_role_counts]
    
    return render_template('analytics.html', 
                           appt_labels=appt_labels, appt_values=appt_values,
                           user_labels=user_labels, user_values=user_values)

@app.route("/analytics/export")
@login_required
def export_analytics():
    if current_user.role == 'patient':
        return redirect(url_for('home'))
    
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['ID', 'Patient', 'Doctor', 'Date', 'Time', 'Status'])
    appointments = Appointment.query.all()
    for appt in appointments:
        cw.writerow([appt.id, appt.patient.username, appt.doctor.username, appt.date_time.date(), appt.date_time.time(), appt.status])
        
    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = "attachment; filename=appointments_report.csv"
    output.headers["Content-type"] = "text/csv"
    return output

def seed_wellness_data():
    if WellnessArticle.query.first() is None:
        articles = [
            WellnessArticle(title='Benefits of Drinking Water', content='Drinking water helps maintain the balance of body fluids...', category='Diet'),
            WellnessArticle(title='10 Minute Morning Yoga', content='Start your day with these simple yoga poses...', category='Exercise'),
            WellnessArticle(title='Managing Stress at Work', content='Stress management is crucial for mental health...', category='Mental Health')
        ]
        db.session.add_all(articles)
        db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_wellness_data()
    app.run(debug=True, host='0.0.0.0', port=5000)

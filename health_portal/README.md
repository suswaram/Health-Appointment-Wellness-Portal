# Health Appointment & Wellness Portal

This is a Health Appointment & Wellness Portal built using Python (Flask) as part of the Case Study 2.

## Features

1.  **Authentication & User Management**: Secure login and signup for Patients, Doctors, and Admins.
2.  **Appointment Scheduling**: Book appointments, prevent double-booking, and view your schedule.
3.  **Health Records**: Upload and view medical reports securely.
4.  **Wellness Tips**: Read articles on Diet, Exercise, and Mental Health.
5.  **AI Chat Assistant**: A chatbot to answer common queries about the portal.
6.  **Analytics Dashboard**: View appointment trends and user demographics (Doctor/Admin only), and export reports.

## Prerequisites

- Python 3.x
- pip

## Setup Instructions

1.  Navigate to the project directory:
    ```bash
    cd health_portal
    ```

2.  Install the required dependencies:
    ```bash
    pip install -r requirements.txt
    ```

3.  Run the application:
    ```bash
    python app.py
    ```

4.  Open your web browser and go to:
    `http://localhost:5000`

## How to Use

- **Register**: Create a new account. You can choose to be a Patient, Doctor, or Admin.
- **Appointments**:
    - As a Patient, go to "Book Appointment" to schedule a visit.
    - As a Doctor, view your upcoming appointments.
- **Records**: Upload PDF or Image files of your medical reports.
- **Wellness**: Browse the wellness tips section.
- **Chat**: Use the AI Chat Assistant to ask questions like "How do I book an appointment?".
- **Analytics**: If you are a Doctor or Admin, access the Analytics dashboard to see charts and export data.

## Tech Stack

- **Backend**: Python (Flask), SQLAlchemy (Database)
- **Frontend**: HTML, CSS, Bootstrap, JavaScript
- **Database**: SQLite (can be easily switched to PostgreSQL/MySQL)

## AI Assistant Usage

This project was built with the assistance of an AI Coding Assistant (Gemini-powered Agent). The AI helped with:
- Generating boilerplate code for Flask and SQLAlchemy.
- Creating the database models.
- Implementing the logic for authentication and appointment scheduling.
- Designing the frontend templates using Bootstrap.
- Debugging and ensuring code quality.

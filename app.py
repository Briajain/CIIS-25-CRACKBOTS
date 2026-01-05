from flask import Flask, request, jsonify
import openai

app = Flask(__name__)

# Set up OpenAI API key
openai.api_key = "your_openai_api_key"

@app.route("/chat", methods=["POST"])
def chat():
    user_message = request.json.get("message")
    response = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "You are a helpful assistant for resume building. Provide advice on what to include in the resume based on the user's job preference. At the end, ask if the user wants to download the resume as a PDF or DOCX."},
            {"role": "user", "content": user_message},
        ]
    )
    return jsonify({"response": response.choices[0].message["content"]})
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, session, flash
from fpdf import FPDF
import os
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = "your_secret_key"

# Dummy user and admin database (for demonstration)
users = {"user1": "password1", "user2": "password2"}
admins = {"admin1@example.com": "adminpassword1"}

# Resume templates
TEMPLATES = {
    "compact": {"font_size": 12, "line_height": 8},
    "detailed": {"font_size": 14, "line_height": 10},
}

# Credit system
user_credits = {}  # Store user credits and last refresh time

# Ensure the resumes directory exists
if not os.path.exists("resumes"):
    os.makedirs("resumes")

# Database setup for analytics
def init_db():
    conn = sqlite3.connect('resume_analytics.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS resumes
                 (id INTEGER PRIMARY KEY, username TEXT, template TEXT, timestamp DATETIME)''')
    c.execute('''CREATE TABLE IF NOT EXISTS credit_requests
                 (id INTEGER PRIMARY KEY, username TEXT, requested_credits INTEGER, status TEXT)''')
    conn.commit()
    conn.close()

init_db()

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_type = request.form["user_type"]
        if user_type == "user":
            username = request.form["username"]
            password = request.form["user_password"]  # Updated field name
            if username in users and users[username] == password:
                session["user_type"] = "user"
                session["username"] = username
                return redirect(url_for("resume_builder"))
            else:
                flash("Invalid credentials. Please try again.")
                return redirect(url_for("login"))
        elif user_type == "admin":
            email = request.form["email"]
            password = request.form["admin_password"]  # Updated field name
            if email in admins and admins[email] == password:
                session["user_type"] = "admin"
                session["email"] = email
                return redirect(url_for("admin_dashboard"))
            else:
                flash("Invalid admin credentials. Please try again.")
                return redirect(url_for("login"))
    return render_template("login.html")

@app.route("/resume", methods=["GET", "POST"])
def resume_builder():
    if session.get("user_type") != "user":
        return redirect(url_for("login"))
    
    username = session.get("username")
    if username not in user_credits or (datetime.now() - user_credits[username]["last_refresh"]).days >= 1:
        user_credits[username] = {"credits": 3, "last_refresh": datetime.now()}
    
    if user_credits[username]["credits"] <= 0:
        flash("You have no credits left. Please request additional credits from the admin.")
        return redirect(url_for("resume_builder"))

    if request.method == "POST":
        # Collect user data
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        education = request.form["education"]
        experience = request.form["experience"]
        skills = request.form["skills"]
        achievements = request.form["achievements"]
        template = request.form["template"]

        # Deduct credit
        user_credits[username]["credits"] -= 1

        # Generate resume
        resume_text = f"""
        Name: {name}
        Email: {email}
        Phone: {phone}
        Education: {education}
        Experience: {experience}
        Skills: {skills}
        Achievements: {achievements}
        """

        # Save resume as PDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=TEMPLATES[template]["font_size"])
        pdf.multi_cell(0, TEMPLATES[template]["line_height"], resume_text)
        pdf_filename = f"resumes/{name.replace(' ', '_')}_resume.pdf"
        pdf.output(pdf_filename)

        # Log resume generation for analytics
        conn = sqlite3.connect('resume_analytics.db')
        c = conn.cursor()
        c.execute("INSERT INTO resumes (username, template, timestamp) VALUES (?, ?, ?)",
                  (username, template, datetime.now()))
        conn.commit()
        conn.close()

        flash("Resume generated successfully!")
        return redirect(url_for("resume_builder"))
    return render_template("resume.html", templates=TEMPLATES.keys(), credits=user_credits[username]["credits"])

@app.route("/admin/dashboard")
def admin_dashboard():
    if session.get("user_type") != "admin":
        return redirect(url_for("login"))
    
    # Fetch analytics data
    conn = sqlite3.connect('resume_analytics.db')
    c = conn.cursor()
    c.execute("SELECT template, COUNT(*) FROM resumes GROUP BY template")
    template_stats = c.fetchall()
    c.execute("SELECT username, COUNT(*) FROM resumes GROUP BY username")
    user_stats = c.fetchall()
    c.execute("SELECT * FROM credit_requests WHERE status = 'pending'")
    credit_requests = c.fetchall()
    conn.close()

    return render_template("admin_dashboard.html", template_stats=template_stats, user_stats=user_stats, credit_requests=credit_requests)

@app.route("/admin/approve_credit/<int:request_id>")
def approve_credit(request_id):
    if session.get("user_type") != "admin":
        return redirect(url_for("login"))
    
    conn = sqlite3.connect('resume_analytics.db')
    c = conn.cursor()
    c.execute("UPDATE credit_requests SET status = 'approved' WHERE id = ?", (request_id,))
    conn.commit()
    conn.close()

    flash("Credit request approved.")
    return redirect(url_for("admin_dashboard"))

@app.route("/request_credits", methods=["POST"])
def request_credits():
    if session.get("user_type") != "user":
        return redirect(url_for("login"))
    
    username = session.get("username")
    requested_credits = int(request.form["credits"])

    conn = sqlite3.connect('resume_analytics.db')
    c = conn.cursor()
    c.execute("INSERT INTO credit_requests (username, requested_credits, status) VALUES (?, ?, ?)",
              (username, requested_credits, "pending"))
    conn.commit()
    conn.close()

    flash("Credit request submitted. Please wait for admin approval.")
    return redirect(url_for("resume_builder"))

@app.route("/resumes/<filename>")
def download_resume(filename):
    return send_from_directory("resumes", filename)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
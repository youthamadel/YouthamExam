from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from openpyxl import load_workbook
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path
from datetime import datetime, timedelta, timezone
import secrets
import hmac
import json
import threading
import os

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

EXCEL_FILE = Path(__file__).parent / "students.xlsx"


EXAM_DURATION = 15 * 60
TOTAL_QUESTIONS = 3

excel_lock = threading.RLock()

SESSION_HEADERS = [
    "Student ID",
    "Student Name",
    "Started At",
    "Answers",
    "Current Question",
    "Status",
    "Exam Token",
    "Submitted At",
    "Submission Type"
]

SUBMISSION_HEADERS = [
    "Student ID",
    "Student Name",
    "Q1",
    "Q2",
    "Q3",
    "Submitted At",
    "Submission Type"
]


def now():
    return datetime.now(timezone.utc)


def parse_datetime(value):
    dt = datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def ensure_sheets(workbook):

    if "ExamSessions" not in workbook.sheetnames:
        sheet = workbook.create_sheet("ExamSessions")
        sheet.append(SESSION_HEADERS)

    if "Submissions" not in workbook.sheetnames:
        sheet = workbook.create_sheet("Submissions")
        sheet.append(SUBMISSION_HEADERS)

    return workbook["ExamSessions"], workbook["Submissions"]


def get_headers(sheet):
    return {
        str(cell.value).strip(): cell.column
        for cell in sheet[1]
        if cell.value is not None
    }


def find_attempt(sheet, student_id):

    for row in range(2, sheet.max_row + 1):

        value = sheet.cell(row, 1).value

        if str(value).strip() == str(student_id).strip():
            return row

    return None


def validate_answers(answers):

    if not isinstance(answers, dict):
        raise ValueError("Invalid answers")

    clean = {}

    for key, value in answers.items():

        if key not in ("0", "1", "2"):
            raise ValueError("Invalid question")

        if value not in ("A", "B", "C", "D"):
            raise ValueError("Invalid answer")

        clean[key] = value

    return clean


def remaining_time(started_at):

    elapsed = (now() - parse_datetime(started_at)).total_seconds()

    return max(0, int(EXAM_DURATION - elapsed))


def finish_attempt(workbook, sessions, submissions, row, auto_submit):

    student_id = sessions.cell(row, 1).value
    student_name = sessions.cell(row, 2).value

    try:
        answers = json.loads(sessions.cell(row, 4).value or "{}")
    except (ValueError, TypeError):
        answers = {}

    clean = [
        answers.get(str(i), "")
        for i in range(TOTAL_QUESTIONS)
    ]

    submitted_at = now().isoformat(timespec="seconds")

    submission_type = "AUTO" if auto_submit else "MANUAL"

    # منع إضافة تسليم مكرر
    already_saved = False

    for r in range(2, submissions.max_row + 1):

        existing_id = submissions.cell(r, 1).value

        if str(existing_id).strip() == str(student_id).strip():
            already_saved = True
            break

    if not already_saved:

        submissions.append([
            student_id,
            student_name,
            *clean,
            submitted_at,
            submission_type
        ])

    sessions.cell(row, 6).value = "COMPLETED"
    sessions.cell(row, 8).value = submitted_at
    sessions.cell(row, 9).value = submission_type

    return clean


# =====================================
# LOGIN
# =====================================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        student_id = request.form.get("student_id", "").strip()
        password = request.form.get("password", "")

        if not student_id or not password:
            return render_template(
                "login.html",
                error="Please enter your ID and password."
            )

        if not EXCEL_FILE.exists():
            raise FileNotFoundError("students.xlsx was not found!")

        with excel_lock:

            workbook = load_workbook(EXCEL_FILE)

            try:

                if "Students" not in workbook.sheetnames:
                    raise ValueError("Students sheet not found")

                students = workbook["Students"]
                headers = get_headers(students)

                for required in ("ID", "Name", "Allowed"):
                    if required not in headers:
                        raise ValueError(
                            f"Missing Excel column: {required}"
                        )

                password_column = (
                    headers.get("PasswordHash")
                    or headers.get("Password")
                    or headers.get("PasswordeHash")
                )

                if not password_column:
                    raise ValueError("Password column not found")

                sessions, submissions = ensure_sheets(workbook)

                student_row = None
                student_name = None

                for r in range(2, students.max_row + 1):

                    db_id = students.cell(
                        r, headers["ID"]
                    ).value

                    if str(db_id).strip() != student_id:
                        continue

                    stored_password = students.cell(
                        r, password_column
                    ).value

                    if not stored_password:
                        break

                    stored_password = str(stored_password)

                    if stored_password.startswith(("scrypt:", "pbkdf2:")):

                        valid = check_password_hash(
                            stored_password, password
                        )

                    else:
                        valid = hmac.compare_digest(
                            stored_password, password
                        )

                    if not valid:
                        break

                    student_row = r

                    student_name = students.cell(
                        r, headers["Name"]
                    ).value

                    break

                if student_row is None:
                    return render_template(
                        "login.html",
                        error="Invalid ID or Password."
                    )

                attempt_row = find_attempt(sessions, student_id)

                # الطالب لديه امتحان سابق
                if attempt_row:

                    status = sessions.cell(
                        attempt_row, 6
                    ).value

                    if status != "IN_PROGRESS":

                        return render_template(
                            "login.html",
                            error="You have already submitted this exam."
                        )

                    exam_token = sessions.cell(
                        attempt_row, 7
                    ).value

                else:

                    allowed = students.cell(
                        student_row, headers["Allowed"]
                    ).value

                    if str(allowed).strip().lower() != "yes":

                        return render_template(
                            "login.html",
                            error="You are not allowed to enter this exam."
                        )

                    # تشفير كلمة المرور القديمة إن كانت نصاً عادياً
                    if not stored_password.startswith(("scrypt:", "pbkdf2:")):

                        students.cell(
                            student_row, password_column
                        ).value = generate_password_hash(password)

                    # استهلاك صلاحية الدخول
                    students.cell(
                        student_row, headers["Allowed"]
                    ).value = "NO"

                    exam_token = secrets.token_urlsafe(32)

                    sessions.append([
                        student_id,
                        student_name,
                        now().isoformat(timespec="seconds"),
                        "{}",
                        0,
                        "IN_PROGRESS",
                        exam_token,
                        "",
                        ""
                    ])

                workbook.save(EXCEL_FILE)

            finally:
                workbook.close()

        session.clear()

        session["student_id"] = student_id
        session["student_name"] = str(student_name)
        session["exam_token"] = exam_token

        return redirect(url_for("exam"))

    return render_template("login.html")


# =====================================
# EXAM PAGE
# =====================================

@app.route("/exam")
def exam():

    if "student_id" not in session:
        return redirect(url_for("login"))

    return render_template(
        "exam.html",
        student_name=session["student_name"],
        student_id=session["student_id"]
    )


# =====================================
# GET EXAM STATE
# =====================================

@app.route("/exam-state")
def exam_state():

    if "student_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    with excel_lock:

        workbook = load_workbook(EXCEL_FILE)

        try:

            if "ExamSessions" not in workbook.sheetnames:
                return jsonify({"error": "Exam not found"}), 404

            sessions_sheet = workbook["ExamSessions"]
            submissions_sheet = (
                workbook["Submissions"]
                if "Submissions" in workbook.sheetnames
                else workbook.create_sheet("Submissions")
            )

            row = find_attempt(
                sessions_sheet,
                session["student_id"]
            )

            if not row:
                return jsonify({"error": "Exam not found"}), 404

            token = sessions_sheet.cell(row, 7).value

            if not hmac.compare_digest(
                str(token or ""),
                str(session.get("exam_token", ""))
            ):
                return jsonify({"error": "Invalid token"}), 403

            status = sessions_sheet.cell(row, 6).value

            if status == "COMPLETED":

                return jsonify({
                    "submitted": True,
                    "answers": json.loads(
                        sessions_sheet.cell(row, 4).value or "{}"
                    )
                })

            started_at = sessions_sheet.cell(row, 3).value
            remaining = remaining_time(started_at)

            if remaining <= 0:

                finish_attempt(
                    workbook,
                    sessions_sheet,
                    submissions_sheet,
                    row,
                    True
                )

                workbook.save(EXCEL_FILE)

                return jsonify({
                    "submitted": True,
                    "answers": json.loads(
                        sessions_sheet.cell(row, 4).value or "{}"
                    )
                })

            answers = json.loads(
                sessions_sheet.cell(row, 4).value or "{}"
            )

            current_question = sessions_sheet.cell(row, 5).value or 0

            return jsonify({
                "submitted": False,
                "answers": answers,
                "current_question": current_question,
                "remaining_seconds": remaining
            })

        finally:
            workbook.close()


# =====================================
# SAVE PROGRESS
# =====================================

@app.route("/save-progress", methods=["POST"])
def save_progress():

    if "student_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid data"}), 400

    try:
        answers = validate_answers(data.get("answers"))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    current_question = data.get("current_question", 0)

    if (
        isinstance(current_question, bool)
        or not isinstance(current_question, int)
        or current_question not in range(TOTAL_QUESTIONS)
    ):
        return jsonify({"error": "Invalid question"}), 400

    with excel_lock:

        workbook = load_workbook(EXCEL_FILE)

        try:

            sessions_sheet = workbook["ExamSessions"]
            submissions_sheet = workbook["Submissions"]

            row = find_attempt(
                sessions_sheet,
                session["student_id"]
            )

            if not row:
                return jsonify({"error": "Exam not found"}), 404

            stored_token = str(
                sessions_sheet.cell(row, 7).value or ""
            )

            if not hmac.compare_digest(
                stored_token,
                str(data.get("exam_token", ""))
            ):
                return jsonify({"error": "Invalid token"}), 403

            if sessions_sheet.cell(row, 6).value != "IN_PROGRESS":
                return jsonify({"error": "Exam already submitted"}), 409

            if remaining_time(sessions_sheet.cell(row, 3).value) <= 0:

                finish_attempt(
                    workbook,
                    sessions_sheet,
                    submissions_sheet,
                    row,
                    True
                )

                workbook.save(EXCEL_FILE)

                return jsonify({
                    "error": "Time is over",
                    "submitted": True
                }), 409

            sessions_sheet.cell(row, 4).value = json.dumps(answers)
            sessions_sheet.cell(row, 5).value = current_question

            workbook.save(EXCEL_FILE)

            return jsonify({"success": True})

        finally:
            workbook.close()


# =====================================
# SUBMIT EXAM
# =====================================

@app.route("/submit-exam", methods=["POST"])
def submit_exam():

    if "student_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid data"}), 400

    try:
        answers = validate_answers(data.get("answers"))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    with excel_lock:

        workbook = load_workbook(EXCEL_FILE)

        try:

            sessions_sheet = workbook["ExamSessions"]
            submissions_sheet = workbook["Submissions"]

            row = find_attempt(
                sessions_sheet,
                session["student_id"]
            )

            if not row:
                return jsonify({"error": "Exam not found"}), 404

            stored_token = str(
                sessions_sheet.cell(row, 7).value or ""
            )

            if not hmac.compare_digest(
                stored_token,
                str(data.get("exam_token", ""))
            ):
                return jsonify({"error": "Invalid token"}), 403

            if sessions_sheet.cell(row, 6).value == "COMPLETED":
                return jsonify({
                    "success": True,
                    "already_submitted": True
                })

            # السيرفر هو المرجع النهائي للوقت
            expired = remaining_time(
                sessions_sheet.cell(row, 3).value
            ) <= 0

            auto_submit = expired or data.get("auto_submit") is True

            sessions_sheet.cell(row, 4).value = json.dumps(answers)

            finish_attempt(
                workbook,
                sessions_sheet,
                submissions_sheet,
                row,
                auto_submit
            )

            workbook.save(EXCEL_FILE)

            session["exam_submitted"] = True

            return jsonify({
                "success": True,
                "message": "Exam saved successfully"
            })

        finally:
            workbook.close()


# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("home"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
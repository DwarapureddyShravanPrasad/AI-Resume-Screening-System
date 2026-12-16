"""
routes_candidate.py
--------------------
Candidate-facing routes: dashboard, resume upload, ATS analysis,
history, and PDF feedback report download.
"""

import os
import json
import uuid
from datetime import datetime

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g,
    current_app, send_file, abort
)
from werkzeug.utils import secure_filename

from auth import login_required, hash_password, verify_password
from models import ResumeRepository, ATSScoreRepository, UserRepository
from services.resume_parser import parse_resume, ResumeParsingError
from services.ats_score import calculate_ats_score
from services.skill_extractor import categorize_skills
from services.report_generator import generate_feedback_pdf
from services.ranking import rank_resumes_for_jd

candidate_bp = Blueprint("candidate", __name__)


def _allowed_file(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


@candidate_bp.route("/dashboard")
@login_required
def dashboard():
    user = g.current_user
    resumes = ResumeRepository.find_by_user(user["id"])
    scores = ATSScoreRepository.find_all_for_user(user["id"])

    total_uploads = len(resumes)
    avg_score = round(sum(s["total_score"] for s in scores) / len(scores), 1) if scores else 0
    best_score = max((s["total_score"] for s in scores), default=0)
    latest_score = scores[0]["total_score"] if scores else None

    chart_labels = [s["original_filename"][:18] for s in reversed(scores)]
    chart_values = [s["total_score"] for s in reversed(scores)]

    return render_template(
        "dashboard.html",
        resumes=resumes, scores=scores,
        total_uploads=total_uploads, avg_score=avg_score,
        best_score=best_score, latest_score=latest_score,
        chart_labels=json.dumps(chart_labels), chart_values=json.dumps(chart_values),
    )


@candidate_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        file = request.files.get("resume_file")
        jd_text = request.form.get("job_description", "").strip()
        required_years = request.form.get("required_years", "0").strip()
        try:
            required_years = float(required_years) if required_years else 0.0
        except ValueError:
            required_years = 0.0

        if not file or file.filename == "":
            flash("Please select a resume file to upload.", "danger")
            return render_template("upload.html", job_description=jd_text)

        if not _allowed_file(file.filename):
            flash("Only PDF and DOCX files are supported.", "danger")
            return render_template("upload.html", job_description=jd_text)

        original_filename = secure_filename(file.filename)
        ext = original_filename.rsplit(".", 1)[-1].lower()
        stored_filename = f"{uuid.uuid4().hex}.{ext}"
        save_path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored_filename)
        file.save(save_path)

        try:
            parsed = parse_resume(save_path)
        except ResumeParsingError as e:
            os.remove(save_path)
            flash(str(e), "danger")
            return render_template("upload.html", job_description=jd_text)

        resume_id = ResumeRepository.create(
            g.current_user["id"], original_filename, stored_filename, ext, parsed
        )

        result = calculate_ats_score(parsed, jd_text, required_years)
        score_id = ATSScoreRepository.create(resume_id, jd_text, result)

        flash("Resume analyzed successfully!", "success")
        return redirect(url_for("candidate.analysis", score_id=score_id))

    return render_template("upload.html")


@candidate_bp.route("/analysis/<int:score_id>")
@login_required
def analysis(score_id):
    score = ATSScoreRepository.find_by_id(score_id)
    if not score:
        abort(404)
    resume = ResumeRepository.find_by_id(score["resume_id"])
    if not resume or resume["user_id"] != g.current_user["id"]:
        abort(404)

    matched_skills = json.loads(score["matched_skills"] or "[]")
    missing_skills = json.loads(score["missing_skills"] or "[]")
    feedback = json.loads(score["feedback"] or "[]")
    education = json.loads(resume["education"] or "[]")
    categorized = categorize_skills(matched_skills)

    breakdown = {
        "skills": {"score": score["skills_score"], "max": 40},
        "experience": {"score": score["experience_score"], "max": 20},
        "education": {"score": score["education_score"], "max": 15},
        "keywords": {"score": score["keywords_score"], "max": 15},
        "formatting": {"score": score["formatting_score"], "max": 5},
        "projects": {"score": score["projects_score"], "max": 5},
    }

    return render_template(
        "analysis.html", score=score, resume=resume,
        matched_skills=matched_skills, missing_skills=missing_skills,
        feedback=feedback, education=education, breakdown=breakdown,
        categorized=categorized,
    )


@candidate_bp.route("/report/<int:score_id>/download")
@login_required
def download_report(score_id):
    score = ATSScoreRepository.find_by_id(score_id)
    if not score:
        abort(404)
    resume = ResumeRepository.find_by_id(score["resume_id"])
    if not resume or resume["user_id"] != g.current_user["id"]:
        abort(404)

    result = {
        "total_score": score["total_score"],
        "breakdown": {
            "skills": {"score": score["skills_score"], "max": 40},
            "experience": {"score": score["experience_score"], "max": 20},
            "education": {"score": score["education_score"], "max": 15},
            "keywords": {"score": score["keywords_score"], "max": 15},
            "formatting": {"score": score["formatting_score"], "max": 5},
            "projects": {"score": score["projects_score"], "max": 5},
        },
        "skill_comparison": {
            "matched": json.loads(score["matched_skills"] or "[]"),
            "missing": json.loads(score["missing_skills"] or "[]"),
        },
        "feedback": json.loads(score["feedback"] or "[]"),
    }

    output_path = os.path.join(
        current_app.config["REPORTS_FOLDER"], f"report_{score_id}_{uuid.uuid4().hex[:8]}.pdf"
    )
    generate_feedback_pdf(
        output_path, g.current_user["full_name"], resume["original_filename"],
        result, datetime.now().strftime("%d %b %Y, %I:%M %p"),
    )

    return send_file(output_path, as_attachment=True, download_name="ATS_Feedback_Report.pdf")


@candidate_bp.route("/resume/<int:resume_id>/delete", methods=["POST"])
@login_required
def delete_resume(resume_id):
    resume = ResumeRepository.find_by_id(resume_id)
    if not resume or resume["user_id"] != g.current_user["id"]:
        abort(404)

    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], resume["stored_filename"])
    if os.path.exists(file_path):
        os.remove(file_path)

    ResumeRepository.delete(resume_id, g.current_user["id"])
    flash("Resume deleted.", "info")
    return redirect(url_for("candidate.dashboard"))


@candidate_bp.route("/compare", methods=["GET", "POST"])
@login_required
def compare():
    resumes = ResumeRepository.find_by_user(g.current_user["id"])

    if request.method == "POST":
        jd_text = request.form.get("job_description", "").strip()
        required_years = request.form.get("required_years", "0").strip()
        try:
            required_years = float(required_years) if required_years else 0.0
        except ValueError:
            required_years = 0.0

        if not jd_text:
            flash("Please paste a job description to rank your resumes against.", "danger")
            return render_template("compare.html", resumes=resumes)

        if len(resumes) < 2:
            flash("Upload at least 2 resumes to compare and rank them.", "warning")
            return render_template("compare.html", resumes=resumes)

        ranked = rank_resumes_for_jd(resumes, jd_text, required_years)
        return render_template("compare.html", resumes=resumes, ranked=ranked, jd_text=jd_text)

    return render_template("compare.html", resumes=resumes)


@candidate_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        form_type = request.form.get("form_type")

        if form_type == "profile":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()

            if not full_name or len(full_name) < 2:
                flash("Please enter a valid full name.", "danger")
            elif "@" not in email:
                flash("Please enter a valid email address.", "danger")
            else:
                existing = UserRepository.find_by_email(email)
                if existing and existing["id"] != g.current_user["id"]:
                    flash("That email is already in use by another account.", "danger")
                else:
                    UserRepository.update_profile(g.current_user["id"], full_name, email)
                    flash("Profile updated successfully.", "success")

        elif form_type == "password":
            current_password = request.form.get("current_password", "")
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            has_existing_password = bool(g.current_user["password_hash"])

            if has_existing_password and not verify_password(current_password, g.current_user["password_hash"]):
                flash("Current password is incorrect.", "danger")
            elif len(new_password) < 6:
                flash("New password must be at least 6 characters long.", "danger")
            elif new_password != confirm_password:
                flash("New passwords do not match.", "danger")
            else:
                UserRepository.update_password(g.current_user["id"], hash_password(new_password))
                flash(
                    "Password set successfully. You can now log in with your email and password too."
                    if not has_existing_password else "Password changed successfully.",
                    "success",
                )

        return redirect(url_for("candidate.settings"))

    return render_template("settings.html")

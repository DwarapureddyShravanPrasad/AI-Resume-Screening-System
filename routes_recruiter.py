"""
routes_recruiter.py
--------------------
Recruiter-facing routes: post jobs, bulk-upload resumes against a job,
view AI-ranked candidates, shortlist, and export a CSV report.

Reuses the exact same parsing/scoring pipeline as the candidate side
(services/resume_parser.py, services/ats_score.py, services/skill_extractor.py)
so a resume is scored identically regardless of who uploaded it.
"""

import os
import csv
import io
import uuid
from datetime import datetime

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g,
    current_app, abort, Response
)
from werkzeug.utils import secure_filename

from auth import recruiter_required
from models import JobRepository, JobApplicantRepository, ActivityLogRepository
from services.resume_parser import parse_resume, ResumeParsingError
from services.ats_score import calculate_ats_score
from services.skill_extractor import extract_skills

recruiter_bp = Blueprint("recruiter", __name__, url_prefix="/recruiter")


def _allowed_file(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def _own_job_or_404(job_id):
    job = JobRepository.find_by_id(job_id)
    if not job or job["recruiter_id"] != g.current_user["id"]:
        abort(404)
    return job


@recruiter_bp.route("/dashboard")
@recruiter_required
def dashboard():
    jobs = JobRepository.find_by_recruiter(g.current_user["id"])
    total_jobs = len(jobs)
    open_jobs = sum(1 for j in jobs if j["status"] == "open")

    all_applicant_counts = []
    all_scores = []
    for job in jobs:
        applicants = JobApplicantRepository.find_by_job(job["id"])
        all_applicant_counts.append((job, len(applicants)))
        all_scores.extend(a["total_score"] for a in applicants)

    total_applicants = sum(c for _, c in all_applicant_counts)
    avg_score = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0
    shortlisted_total = sum(
        1 for job in jobs for a in JobApplicantRepository.find_by_job(job["id"]) if a["shortlisted"]
    )

    return render_template(
        "recruiter/dashboard.html",
        jobs=jobs, total_jobs=total_jobs, open_jobs=open_jobs,
        total_applicants=total_applicants, avg_score=avg_score,
        shortlisted_total=shortlisted_total, applicant_counts=dict((j["id"], c) for j, c in all_applicant_counts),
    )


@recruiter_bp.route("/jobs/new", methods=["GET", "POST"])
@recruiter_required
def new_job():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        department = request.form.get("department", "").strip()
        location = request.form.get("location", "").strip()
        job_type = request.form.get("job_type", "Full-time").strip()
        description = request.form.get("description", "").strip()
        required_years = request.form.get("required_years", "0").strip()
        try:
            required_years = float(required_years) if required_years else 0.0
        except ValueError:
            required_years = 0.0

        if not title or not description:
            flash("Please provide at least a job title and description.", "danger")
            return render_template("recruiter/post_job.html", form=request.form)

        required_skills = extract_skills(description)
        job_id = JobRepository.create(
            g.current_user["id"], title, department, location, job_type,
            description, required_skills, required_years,
        )
        ActivityLogRepository.log(g.current_user["id"], "job_posted", f"job_id={job_id} title={title}")
        flash("Job posted successfully! You can now upload resumes to screen against it.", "success")
        return redirect(url_for("recruiter.job_detail", job_id=job_id))

    return render_template("recruiter/post_job.html")


@recruiter_bp.route("/jobs")
@recruiter_required
def jobs_list():
    jobs = JobRepository.find_by_recruiter(g.current_user["id"])
    counts = {j["id"]: len(JobApplicantRepository.find_by_job(j["id"])) for j in jobs}
    return render_template("recruiter/jobs.html", jobs=jobs, counts=counts)


@recruiter_bp.route("/jobs/<int:job_id>")
@recruiter_required
def job_detail(job_id):
    job = _own_job_or_404(job_id)
    applicants = JobApplicantRepository.find_by_job(job_id)
    import json as _json
    required_skills = _json.loads(job["required_skills"] or "[]")

    ranked = []
    for rank, a in enumerate(applicants, start=1):
        ranked.append({
            "row": a,
            "rank": rank,
            "matched_skills": _json.loads(a["matched_skills"] or "[]"),
            "missing_skills": _json.loads(a["missing_skills"] or "[]"),
            "feedback": _json.loads(a["feedback"] or "[]"),
        })

    return render_template(
        "recruiter/job_detail.html", job=job, ranked=ranked,
        required_skills=required_skills, applicant_count=len(applicants),
    )


@recruiter_bp.route("/jobs/<int:job_id>/upload", methods=["POST"])
@recruiter_required
def upload_applicants(job_id):
    job = _own_job_or_404(job_id)
    files = request.files.getlist("resume_files")
    files = [f for f in files if f and f.filename]

    if not files:
        flash("Please select at least one resume file to upload.", "danger")
        return redirect(url_for("recruiter.job_detail", job_id=job_id))

    succeeded, failed = 0, []
    for file in files:
        if not _allowed_file(file.filename):
            failed.append(f"{file.filename} (unsupported type)")
            continue

        original_filename = secure_filename(file.filename)
        ext = original_filename.rsplit(".", 1)[-1].lower()
        stored_filename = f"{uuid.uuid4().hex}.{ext}"
        save_path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored_filename)
        file.save(save_path)

        try:
            parsed = parse_resume(save_path)
            result = calculate_ats_score(parsed, job["description"], job["required_years"])
            JobApplicantRepository.create(
                job_id, original_filename, stored_filename, parsed, result,
                candidate_name=os.path.splitext(original_filename)[0],
            )
            succeeded += 1
        except ResumeParsingError as e:
            failed.append(f"{original_filename} ({e})")
            os.remove(save_path)

    ActivityLogRepository.log(
        g.current_user["id"], "bulk_screen",
        f"job_id={job_id} succeeded={succeeded} failed={len(failed)}",
    )

    if succeeded:
        flash(f"Screened {succeeded} resume(s) successfully.", "success")
    if failed:
        flash(f"Could not process {len(failed)} file(s): {', '.join(failed[:5])}", "warning")

    return redirect(url_for("recruiter.job_detail", job_id=job_id))


@recruiter_bp.route("/jobs/<int:job_id>/applicant/<int:applicant_id>/shortlist", methods=["POST"])
@recruiter_required
def toggle_shortlist(job_id, applicant_id):
    _own_job_or_404(job_id)
    JobApplicantRepository.toggle_shortlist(applicant_id, job_id)
    return redirect(url_for("recruiter.job_detail", job_id=job_id))


@recruiter_bp.route("/jobs/<int:job_id>/applicant/<int:applicant_id>/delete", methods=["POST"])
@recruiter_required
def delete_applicant(job_id, applicant_id):
    _own_job_or_404(job_id)
    JobApplicantRepository.delete(applicant_id, job_id)
    flash("Applicant removed.", "info")
    return redirect(url_for("recruiter.job_detail", job_id=job_id))


@recruiter_bp.route("/jobs/<int:job_id>/status", methods=["POST"])
@recruiter_required
def set_status(job_id):
    job = _own_job_or_404(job_id)
    new_status = "closed" if job["status"] == "open" else "open"
    JobRepository.set_status(job_id, g.current_user["id"], new_status)
    flash(f"Job marked as {new_status}.", "info")
    return redirect(url_for("recruiter.job_detail", job_id=job_id))


@recruiter_bp.route("/jobs/<int:job_id>/delete", methods=["POST"])
@recruiter_required
def delete_job(job_id):
    _own_job_or_404(job_id)
    JobRepository.delete(job_id, g.current_user["id"])
    flash("Job and all screened applicants deleted.", "info")
    return redirect(url_for("recruiter.jobs_list"))


@recruiter_bp.route("/jobs/<int:job_id>/report.csv")
@recruiter_required
def download_report(job_id):
    job = _own_job_or_404(job_id)
    applicants = JobApplicantRepository.find_by_job(job_id)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Rank", "Candidate", "Email", "Phone", "Total Score", "Skills", "Experience",
        "Education", "Keywords", "Formatting", "Projects", "Shortlisted", "Uploaded At",
    ])
    for rank, a in enumerate(applicants, start=1):
        writer.writerow([
            rank, a["candidate_name"], a["contact_email"] or "", a["contact_phone"] or "",
            a["total_score"], a["skills_score"], a["experience_score"], a["education_score"],
            a["keywords_score"], a["formatting_score"], a["projects_score"],
            "Yes" if a["shortlisted"] else "No", a["uploaded_at"],
        ])

    ActivityLogRepository.log(g.current_user["id"], "report_download", f"job_id={job_id}")
    filename = f"{secure_filename(job['title'])}_candidates_{datetime.now().strftime('%Y%m%d')}.csv"
    return Response(
        buffer.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

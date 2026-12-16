"""
routes_admin.py
----------------
Admin-facing routes: user management, system-wide visibility into all
resumes and job postings, activity logs, and contact form submissions.

All destructive actions here operate across the whole system (not scoped
to "your own" data like the candidate/recruiter routes), so every route
is guarded by @admin_required rather than ownership checks.
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, g, abort

from auth import admin_required
from models import (
    UserRepository, ResumeRepository, JobRepository, JobApplicantRepository,
    ActivityLogRepository, ContactMessageRepository,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

VALID_ROLES = {"candidate", "recruiter", "admin"}


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    role_counts = UserRepository.count_by_role()
    total_users = sum(role_counts.values())
    total_resumes = ResumeRepository.count_all()
    total_jobs = JobRepository.count_all()
    total_applicants = JobApplicantRepository.count_all()
    total_messages = ContactMessageRepository.count_all()
    recent_logs = ActivityLogRepository.find_recent(limit=10)

    return render_template(
        "admin/dashboard.html",
        role_counts=role_counts, total_users=total_users, total_resumes=total_resumes,
        total_jobs=total_jobs, total_applicants=total_applicants,
        total_messages=total_messages, recent_logs=recent_logs,
    )


@admin_bp.route("/users")
@admin_required
def users():
    role_filter = request.args.get("role", "").strip() or None
    search = request.args.get("q", "").strip() or None
    all_users = UserRepository.find_all(role=role_filter, search=search)
    return render_template("admin/users.html", users=all_users, role_filter=role_filter or "", search=search or "")


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def update_user_role(user_id):
    new_role = request.form.get("role", "").strip().lower()
    if new_role not in VALID_ROLES:
        flash("Invalid role.", "danger")
        return redirect(url_for("admin.users"))

    if user_id == g.current_user["id"] and new_role != "admin":
        flash("You can't remove your own admin role.", "danger")
        return redirect(url_for("admin.users"))

    UserRepository.update_role(user_id, new_role)
    ActivityLogRepository.log(g.current_user["id"], "admin_role_change", f"user_id={user_id} new_role={new_role}")
    flash("User role updated.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id == g.current_user["id"]:
        flash("You can't delete your own account from here.", "danger")
        return redirect(url_for("admin.users"))

    target = UserRepository.find_by_id(user_id)
    if not target:
        abort(404)

    UserRepository.delete(user_id)
    ActivityLogRepository.log(g.current_user["id"], "admin_user_delete", f"user_id={user_id} email={target['email']}")
    flash(f"User {target['email']} and all their data was deleted.", "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/resumes")
@admin_required
def resumes():
    all_resumes = ResumeRepository.find_all()
    return render_template("admin/resumes.html", resumes=all_resumes)


@admin_bp.route("/resumes/<int:resume_id>/delete", methods=["POST"])
@admin_required
def delete_resume(resume_id):
    ResumeRepository.delete_any(resume_id)
    ActivityLogRepository.log(g.current_user["id"], "admin_resume_delete", f"resume_id={resume_id}")
    flash("Resume deleted.", "info")
    return redirect(url_for("admin.resumes"))


@admin_bp.route("/jobs")
@admin_required
def jobs():
    all_jobs = JobRepository.find_all()
    counts = {j["id"]: len(JobApplicantRepository.find_by_job(j["id"])) for j in all_jobs}
    return render_template("admin/jobs.html", jobs=all_jobs, counts=counts)


@admin_bp.route("/jobs/<int:job_id>/delete", methods=["POST"])
@admin_required
def delete_job(job_id):
    JobRepository.delete_any(job_id)
    ActivityLogRepository.log(g.current_user["id"], "admin_job_delete", f"job_id={job_id}")
    flash("Job posting and its applicants deleted.", "info")
    return redirect(url_for("admin.jobs"))


@admin_bp.route("/logs")
@admin_required
def logs():
    recent_logs = ActivityLogRepository.find_recent(limit=300)
    return render_template("admin/logs.html", logs=recent_logs)


@admin_bp.route("/messages")
@admin_required
def messages():
    all_messages = ContactMessageRepository.find_all()
    return render_template("admin/messages.html", messages=all_messages)


@admin_bp.route("/messages/<int:message_id>/delete", methods=["POST"])
@admin_required
def delete_message(message_id):
    ContactMessageRepository.delete(message_id)
    flash("Message deleted.", "info")
    return redirect(url_for("admin.messages"))

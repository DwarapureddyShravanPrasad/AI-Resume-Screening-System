"""
models.py
---------
Repository-pattern data access layer. Each class wraps CRUD operations
for one table so route handlers never write raw SQL directly.
"""

import json
from database import get_db


class UserRepository:
    @staticmethod
    def create(full_name, email, password_hash, role="candidate"):
        db = get_db()
        cur = db.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (full_name, email, password_hash, role),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_by_email(email):
        db = get_db()
        return db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    @staticmethod
    def find_by_id(user_id):
        db = get_db()
        return db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    @staticmethod
    def update_profile(user_id, full_name, email):
        db = get_db()
        db.execute(
            "UPDATE users SET full_name = ?, email = ? WHERE id = ?",
            (full_name, email, user_id),
        )
        db.commit()

    @staticmethod
    def update_password(user_id, new_password_hash):
        db = get_db()
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (new_password_hash, user_id),
        )
        db.commit()

    @staticmethod
    def find_by_google_id(google_id):
        db = get_db()
        return db.execute("SELECT * FROM users WHERE google_id = ?", (google_id,)).fetchone()

    @staticmethod
    def create_google_user(full_name, email, google_id, avatar_url=None, role="candidate"):
        db = get_db()
        cur = db.execute(
            """INSERT INTO users (full_name, email, password_hash, role, google_id, auth_provider, avatar_url)
               VALUES (?, ?, NULL, ?, ?, 'google', ?)""",
            (full_name, email, role, google_id, avatar_url),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def link_google_account(user_id, google_id, avatar_url=None):
        db = get_db()
        db.execute(
            "UPDATE users SET google_id = ?, avatar_url = COALESCE(?, avatar_url) WHERE id = ?",
            (google_id, avatar_url, user_id),
        )
        db.commit()

    # ---- Admin-facing methods ----
    @staticmethod
    def find_all(role=None, search=None):
        db = get_db()
        query = "SELECT * FROM users WHERE 1=1"
        params = []
        if role:
            query += " AND role = ?"
            params.append(role)
        if search:
            query += " AND (full_name LIKE ? OR email LIKE ?)"
            params += [f"%{search}%", f"%{search}%"]
        query += " ORDER BY created_at DESC"
        return db.execute(query, params).fetchall()

    @staticmethod
    def count_by_role():
        db = get_db()
        rows = db.execute("SELECT role, COUNT(*) as cnt FROM users GROUP BY role").fetchall()
        return {row["role"]: row["cnt"] for row in rows}

    @staticmethod
    def update_role(user_id, role):
        db = get_db()
        db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        db.commit()

    @staticmethod
    def delete(user_id):
        db = get_db()
        # cascade-clean owned data so an admin delete doesn't leave orphans
        resume_ids = [r["id"] for r in db.execute("SELECT id FROM resumes WHERE user_id = ?", (user_id,)).fetchall()]
        for rid in resume_ids:
            db.execute("DELETE FROM ats_scores WHERE resume_id = ?", (rid,))
        db.execute("DELETE FROM resumes WHERE user_id = ?", (user_id,))
        job_ids = [j["id"] for j in db.execute("SELECT id FROM jobs WHERE recruiter_id = ?", (user_id,)).fetchall()]
        for jid in job_ids:
            db.execute("DELETE FROM job_applicants WHERE job_id = ?", (jid,))
        db.execute("DELETE FROM jobs WHERE recruiter_id = ?", (user_id,))
        # activity_logs.user_id references this user - preserve the audit
        # trail (what happened) but detach it from the now-deleted account
        # rather than deleting the log rows outright.
        db.execute("UPDATE activity_logs SET user_id = NULL WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()


class ResumeRepository:
    @staticmethod
    def create(user_id, original_filename, stored_filename, file_type, parsed):
        db = get_db()
        cur = db.execute(
            """INSERT INTO resumes
               (user_id, original_filename, stored_filename, file_type, raw_text,
                word_count, education, experience_years, projects_count,
                contact_email, contact_phone)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id, original_filename, stored_filename, file_type,
                parsed["raw_text"], parsed["word_count"],
                json.dumps(parsed["education"]), parsed["experience_years"],
                parsed["projects_count"], parsed["contact"].get("email"),
                parsed["contact"].get("phone"),
            ),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_by_id(resume_id):
        db = get_db()
        return db.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()

    @staticmethod
    def find_by_user(user_id):
        db = get_db()
        return db.execute(
            "SELECT * FROM resumes WHERE user_id = ? ORDER BY uploaded_at DESC", (user_id,)
        ).fetchall()

    @staticmethod
    def delete(resume_id, user_id):
        db = get_db()
        db.execute("DELETE FROM ats_scores WHERE resume_id = ?", (resume_id,))
        db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))
        db.commit()

    # ---- Admin-facing methods ----
    @staticmethod
    def find_all():
        db = get_db()
        return db.execute(
            """SELECT resumes.*, users.full_name AS owner_name, users.email AS owner_email
               FROM resumes JOIN users ON users.id = resumes.user_id
               ORDER BY resumes.uploaded_at DESC"""
        ).fetchall()

    @staticmethod
    def delete_any(resume_id):
        db = get_db()
        db.execute("DELETE FROM ats_scores WHERE resume_id = ?", (resume_id,))
        db.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
        db.commit()

    @staticmethod
    def count_all():
        db = get_db()
        return db.execute("SELECT COUNT(*) AS cnt FROM resumes").fetchone()["cnt"]


class ATSScoreRepository:
    @staticmethod
    def create(resume_id, jd_text, result):
        db = get_db()
        breakdown = result["breakdown"]
        cur = db.execute(
            """INSERT INTO ats_scores
               (resume_id, jd_text, total_score, skills_score, experience_score,
                education_score, keywords_score, formatting_score, projects_score,
                matched_skills, missing_skills, feedback)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                resume_id, jd_text, result["total_score"],
                breakdown["skills"]["score"], breakdown["experience"]["score"],
                breakdown["education"]["score"], breakdown["keywords"]["score"],
                breakdown["formatting"]["score"], breakdown["projects"]["score"],
                json.dumps(result["skill_comparison"]["matched"]),
                json.dumps(result["skill_comparison"]["missing"]),
                json.dumps(result["feedback"]),
            ),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_by_id(score_id):
        db = get_db()
        return db.execute("SELECT * FROM ats_scores WHERE id = ?", (score_id,)).fetchone()

    @staticmethod
    def find_latest_for_resume(resume_id):
        db = get_db()
        return db.execute(
            "SELECT * FROM ats_scores WHERE resume_id = ? ORDER BY created_at DESC LIMIT 1",
            (resume_id,),
        ).fetchone()

    @staticmethod
    def find_all_for_user(user_id):
        db = get_db()
        return db.execute(
            """SELECT ats_scores.*, resumes.original_filename, resumes.uploaded_at
               FROM ats_scores
               JOIN resumes ON resumes.id = ats_scores.resume_id
               WHERE resumes.user_id = ?
               ORDER BY ats_scores.created_at DESC""",
            (user_id,),
        ).fetchall()


class ContactMessageRepository:
    @staticmethod
    def create(name, email, subject, message):
        db = get_db()
        cur = db.execute(
            "INSERT INTO contact_messages (name, email, subject, message) VALUES (?, ?, ?, ?)",
            (name, email, subject, message),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_all():
        db = get_db()
        return db.execute("SELECT * FROM contact_messages ORDER BY created_at DESC").fetchall()

    @staticmethod
    def delete(message_id):
        db = get_db()
        db.execute("DELETE FROM contact_messages WHERE id = ?", (message_id,))
        db.commit()

    @staticmethod
    def count_all():
        db = get_db()
        return db.execute("SELECT COUNT(*) AS cnt FROM contact_messages").fetchone()["cnt"]


class JobRepository:
    @staticmethod
    def create(recruiter_id, title, department, location, job_type, description, required_skills, required_years):
        db = get_db()
        cur = db.execute(
            """INSERT INTO jobs (recruiter_id, title, department, location, job_type, description, required_skills, required_years)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (recruiter_id, title, department, location, job_type, description, json.dumps(required_skills), required_years),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_by_id(job_id):
        db = get_db()
        return db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()

    @staticmethod
    def find_by_recruiter(recruiter_id):
        db = get_db()
        return db.execute(
            "SELECT * FROM jobs WHERE recruiter_id = ? ORDER BY created_at DESC", (recruiter_id,)
        ).fetchall()

    @staticmethod
    def set_status(job_id, recruiter_id, status):
        db = get_db()
        db.execute(
            "UPDATE jobs SET status = ? WHERE id = ? AND recruiter_id = ?",
            (status, job_id, recruiter_id),
        )
        db.commit()

    @staticmethod
    def delete(job_id, recruiter_id):
        db = get_db()
        db.execute("DELETE FROM job_applicants WHERE job_id = ?", (job_id,))
        db.execute("DELETE FROM jobs WHERE id = ? AND recruiter_id = ?", (job_id, recruiter_id))
        db.commit()

    # ---- Admin-facing methods ----
    @staticmethod
    def find_all():
        db = get_db()
        return db.execute(
            """SELECT jobs.*, users.full_name AS recruiter_name, users.email AS recruiter_email
               FROM jobs JOIN users ON users.id = jobs.recruiter_id
               ORDER BY jobs.created_at DESC"""
        ).fetchall()

    @staticmethod
    def delete_any(job_id):
        db = get_db()
        db.execute("DELETE FROM job_applicants WHERE job_id = ?", (job_id,))
        db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        db.commit()

    @staticmethod
    def count_all():
        db = get_db()
        return db.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()["cnt"]


class JobApplicantRepository:
    @staticmethod
    def create(job_id, original_filename, stored_filename, parsed, result, candidate_name=None):
        db = get_db()
        breakdown = result["breakdown"]
        contact = parsed["contact"]
        cur = db.execute(
            """INSERT INTO job_applicants
               (job_id, original_filename, stored_filename, candidate_name, contact_email, contact_phone,
                raw_text, word_count, education, experience_years, projects_count,
                total_score, skills_score, experience_score, education_score, keywords_score,
                formatting_score, projects_score, matched_skills, missing_skills, feedback)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id, original_filename, stored_filename,
                candidate_name or (contact.get("email") or original_filename),
                contact.get("email"), contact.get("phone"),
                parsed["raw_text"], parsed["word_count"], json.dumps(parsed["education"]),
                parsed["experience_years"], parsed["projects_count"],
                result["total_score"], breakdown["skills"]["score"], breakdown["experience"]["score"],
                breakdown["education"]["score"], breakdown["keywords"]["score"],
                breakdown["formatting"]["score"], breakdown["projects"]["score"],
                json.dumps(result["skill_comparison"]["matched"]),
                json.dumps(result["skill_comparison"]["missing"]),
                json.dumps(result["feedback"]),
            ),
        )
        db.commit()
        return cur.lastrowid

    @staticmethod
    def find_by_id(applicant_id):
        db = get_db()
        return db.execute("SELECT * FROM job_applicants WHERE id = ?", (applicant_id,)).fetchone()

    @staticmethod
    def find_by_job(job_id, sort_by_score=True):
        db = get_db()
        order = "total_score DESC" if sort_by_score else "uploaded_at DESC"
        return db.execute(f"SELECT * FROM job_applicants WHERE job_id = ? ORDER BY {order}", (job_id,)).fetchall()

    @staticmethod
    def toggle_shortlist(applicant_id, job_id):
        db = get_db()
        row = db.execute(
            "SELECT shortlisted FROM job_applicants WHERE id = ? AND job_id = ?", (applicant_id, job_id)
        ).fetchone()
        if row is None:
            return
        new_val = 0 if row["shortlisted"] else 1
        db.execute("UPDATE job_applicants SET shortlisted = ? WHERE id = ?", (new_val, applicant_id))
        db.commit()
        return new_val

    @staticmethod
    def delete(applicant_id, job_id):
        db = get_db()
        db.execute("DELETE FROM job_applicants WHERE id = ? AND job_id = ?", (applicant_id, job_id))
        db.commit()

    @staticmethod
    def count_all():
        db = get_db()
        return db.execute("SELECT COUNT(*) AS cnt FROM job_applicants").fetchone()["cnt"]


class ActivityLogRepository:
    @staticmethod
    def log(user_id, action, details=""):
        db = get_db()
        db.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details),
        )
        db.commit()

    @staticmethod
    def find_recent(limit=200):
        db = get_db()
        return db.execute(
            """SELECT activity_logs.*, users.full_name, users.email
               FROM activity_logs LEFT JOIN users ON users.id = activity_logs.user_id
               ORDER BY activity_logs.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()

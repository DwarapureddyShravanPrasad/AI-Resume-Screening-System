# ResumeIQ — AI Resume Screening System

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.8-F7931E?logo=scikitlearn&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

An AI-powered Applicant Tracking System (ATS) that parses resumes, compares them
against a job description, and produces an instant, explainable ATS score with
actionable feedback — built as a final-year AIML major project.

> **Screenshot placeholder** — add screenshots of the landing page, dashboard,
> and analysis page here once deployed (`docs/screenshots/`).

---

## ✨ Features

### Candidate
- **Resume parsing** — extracts text, contact info, education, experience, and
  projects from PDF/DOCX resumes (`pdfplumber`, `python-docx`)
- **Skill extraction** — rule-based matching against a curated multi-domain
  skills database (AI/ML, web dev, databases, cloud/DevOps, data, tools)
- **ATS scoring engine** — weighted 0–100 score across 6 signals:
  Skills (40) · Experience (20) · Education (15) · Keyword/TF-IDF similarity (15)
  · Formatting (5) · Projects (5)
- **Keyword similarity** — TF-IDF vectorization + cosine similarity
  (`scikit-learn`) between resume and job description
- **AI feedback engine** — rule-based, actionable improvement suggestions
- **Compare & Rank** — a weighted re-ranking algorithm (`services/ranking.py`)
  that scores every uploaded resume against one job description and
  recommends the best version to submit (70% ATS score, 20% skill coverage,
  10% recency)
- **Dashboard** — score history line chart, latest-score radar chart (Chart.js)
- **Downloadable PDF report** — polished feedback report per analysis (`reportlab`)

### Recruiter
- **Post jobs** — required skills are auto-extracted from the job description
- **Bulk resume screening** — upload many PDF/DOCX resumes at once against one job
- **AI-ranked candidates** — every applicant is parsed and scored with the
  exact same engine as the candidate side, then ranked by score
- **Shortlisting** — one-click shortlist/unshortlist per candidate
- **CSV export** — download the full ranked candidate list with score breakdowns
- **Job management** — open/close postings, delete jobs and applicants

### Admin
- **User management** — search/filter users, promote/demote roles, delete accounts (cascades their data)
- **System-wide visibility** — view every resume and every job posting across all users
- **Activity logs** — registrations, logins, job posts, bulk screenings, admin actions
- **Contact message inbox** — view and delete messages submitted via the Contact page
- Admin accounts are **never self-registrable** — see "Creating the first admin" below

### Platform-wide
- **Authentication** — JWT-based auth in an httponly cookie, PBKDF2 password hashing,
  and optional "Continue with Google" (OAuth 2.0 / OpenID Connect, account auto-linking by email)
- **Account settings** — update profile info and change password
- **Marketing/info pages** — About, Pricing, FAQ, and a functional Contact form
  (messages are persisted to the database)
- **Responsive, theme-able UI** — Tailwind CSS, dark/light mode, glassmorphism cards

## 🏗️ Architecture

```
Browser (Tailwind + Chart.js, server-rendered Jinja templates)
        │
        ▼
Flask app (Blueprints: main / auth / candidate / recruiter / admin)
        │
        ├── auth.py          → JWT issuing/verification, password hashing
        ├── models.py        → repository-pattern data access layer
        ├── database.py      → SQLite connection + schema
        └── services/
              ├── resume_parser.py   → text extraction + section detection
              ├── skill_extractor.py → skills DB matching
              ├── ats_score.py       → weighted scoring engine (TF-IDF + rules)
              └── report_generator.py→ PDF report rendering
```

**Design pattern:** Repository pattern for data access, service layer for business
logic (parsing/scoring/reporting/ranking), Blueprints per role (`main`, `auth`,
`candidate`, `recruiter`, `admin`) for MVC-style route separation.

## 🧱 Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| ML / Scoring | scikit-learn (TF-IDF, cosine similarity), rule-based extraction |
| Resume Parsing | pdfplumber, python-docx |
| Database | SQLite (dev) — schema is portable to PostgreSQL/MySQL for production |
| Auth | PyJWT, Werkzeug password hashing (PBKDF2), Google OAuth 2.0 (optional) |
| Frontend | Server-rendered Jinja2 + Tailwind CSS (pre-compiled) + Chart.js |
| Reports | ReportLab (PDF), built-in `csv` (CSV) |
| Deployment | Docker, Gunicorn |

## 👥 Roles

| Role | How to get it | Capabilities |
|---|---|---|
| **Candidate** | Default on self-registration | Upload/analyze resumes, dashboard, Compare & Rank, settings |
| **Recruiter** | Select "Recruiter" at registration | Post jobs, bulk-screen resumes, rank/shortlist candidates, CSV export |
| **Admin** | Never self-registrable — see below | Manage all users, view all resumes/jobs, activity logs, contact inbox |

### Creating the first admin

Admin accounts can't be created through the registration form (by design —
open self-service admin signup would be a security hole). To promote an
existing account to admin:

```bash
flask --app app.py promote-admin
```

It will prompt for the email of an account that has already registered on
the site, then promote it. Log out and back in on that account afterward.

## 🚀 Getting Started

### 1. Clone & install

```bash
git clone <your-repo-url>
cd resume-screening
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Build the stylesheet (only needed if you edit `static/css/input.css`)

Tailwind is **pre-compiled** into `static/css/style.css` — the app has no
runtime dependency on the Tailwind CDN. If you change styles or add new
utility classes in the templates, rebuild with:

```bash
npx tailwindcss -i ./static/css/input.css -o ./static/css/style.css -c ./tailwind.config.js --minify
```

### 3. Configure environment

```bash
cp .env.example .env
# edit .env and set real SECRET_KEY / JWT_SECRET_KEY values
```

### 4. Run

```bash
python app.py
```

Visit **http://localhost:5000** — the SQLite database and folders are created
automatically on first run.

### Setting up Google Login (optional)

"Continue with Google" is disabled by default and the button won't appear
until you configure it:

1. Go to [console.cloud.google.com](https://console.cloud.google.com/) → create/select a project.
2. **APIs & Services → OAuth consent screen** — configure it (External, add your email as a test user if the app is in Testing mode).
3. **APIs & Services → Credentials → Create Credentials → OAuth client ID** — type **Web application**.
4. Under **Authorized redirect URIs**, add: `http://localhost:5000/auth/google/callback`
5. Copy the generated **Client ID** and **Client Secret** into your `.env` file:
   ```
   GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=your-client-secret
   ```
6. Restart the app. The Google button will now appear on the Login and Register pages.

If you deploy the app somewhere other than `localhost:5000`, update both the
Authorized redirect URI in Google Cloud Console **and** `GOOGLE_REDIRECT_URI`
in `.env` to match your real domain.

### 5. Run with Docker

```bash
docker compose up --build
```

## 📡 API / Route Reference

| Method | Route | Description |
|---|---|---|
| GET | `/` | Landing page |
| GET/POST | `/register` | Create an account (Candidate or Recruiter) |
| GET/POST | `/login` | Authenticate, issues JWT cookie |
| GET | `/auth/google` | Start Google OAuth flow (redirects to Google) |
| GET | `/auth/google/callback` | Google OAuth callback — creates/links account, issues JWT cookie |
| GET | `/logout` | Clear session |
| GET | `/dashboard` | Candidate dashboard (stats + charts) |
| GET/POST | `/upload` | Upload resume + optional JD, triggers analysis |
| GET | `/analysis/<score_id>` | Full ATS breakdown for one analysis |
| GET | `/report/<score_id>/download` | Download PDF feedback report |
| POST | `/resume/<resume_id>/delete` | Delete a resume and its scores |
| GET/POST | `/compare` | Rank all uploaded resumes against one job description |
| GET/POST | `/settings` | Update profile / change password |
| GET | `/about`, `/pricing`, `/faq` | Static informational pages |
| GET/POST | `/contact` | Contact form (persisted to `contact_messages`) |
| GET | `/recruiter/dashboard` | Recruiter stats + job list |
| GET/POST | `/recruiter/jobs/new` | Post a job (auto-extracts required skills from the JD) |
| GET | `/recruiter/jobs` | List your job postings |
| GET | `/recruiter/jobs/<job_id>` | Job detail — bulk upload + ranked candidates |
| POST | `/recruiter/jobs/<job_id>/upload` | Bulk-upload resumes to screen against this job |
| POST | `/recruiter/jobs/<job_id>/applicant/<id>/shortlist` | Toggle shortlist on a candidate |
| POST | `/recruiter/jobs/<job_id>/applicant/<id>/delete` | Remove a screened applicant |
| POST | `/recruiter/jobs/<job_id>/status` | Open/close a job posting |
| POST | `/recruiter/jobs/<job_id>/delete` | Delete a job and its applicants |
| GET | `/recruiter/jobs/<job_id>/report.csv` | Download ranked candidates as CSV |
| GET | `/admin/dashboard` | System-wide stats |
| GET | `/admin/users` | Search/filter users |
| POST | `/admin/users/<id>/role` | Change a user's role |
| POST | `/admin/users/<id>/delete` | Delete a user and cascade their data |
| GET | `/admin/resumes` | All candidate resumes system-wide |
| POST | `/admin/resumes/<id>/delete` | Delete any resume |
| GET | `/admin/jobs` | All recruiter job postings system-wide |
| POST | `/admin/jobs/<id>/delete` | Delete any job |
| GET | `/admin/logs` | Recent activity log |
| GET | `/admin/messages` | Contact form submissions |
| POST | `/admin/messages/<id>/delete` | Delete a contact message |

## 🧪 Testing

```bash
# Example manual test flow
python -m pytest tests/    # add tests under tests/ as the project grows
```

Recommended coverage for submission: unit tests for `services/ats_score.py`
(scoring math), `services/resume_parser.py` (section splitting), and
`services/ranking.py` (weighted re-ranking math), plus integration tests for
the register → upload → analyze flow (candidate) and post job → bulk screen →
rank flow (recruiter).

## 📂 Project Structure

```
resume-screening/
├── app.py                     # Flask app factory + `flask promote-admin` CLI command
├── config.py                   # Environment-driven configuration
├── database.py                 # SQLite schema + safe migrations
├── models.py                    # Repository-pattern data layer (all roles)
├── auth.py                      # JWT, password hashing, Google OAuth, role decorators
├── routes_main.py               # Public routes (landing, about, pricing, faq, contact)
├── routes_auth.py               # Register/login/logout + Google OAuth
├── routes_candidate.py          # Candidate routes
├── routes_recruiter.py          # Recruiter routes (jobs, bulk screening, ranking)
├── routes_admin.py              # Admin routes (users, resumes, jobs, logs, messages)
├── services/
│   ├── resume_parser.py
│   ├── skill_extractor.py
│   ├── ats_score.py
│   ├── ranking.py               # Weighted re-ranking / recommendation engine
│   └── report_generator.py
├── data/skills_master.json      # Master skills database
├── templates/
│   ├── recruiter/               # Recruiter-only templates
│   ├── admin/                   # Admin-only templates
│   └── *.html                   # Shared/candidate/public templates
├── static/                       # Compiled CSS (from input.css) + JS
├── tailwind.config.js             # Tailwind theme (colors, fonts, shadows)
├── uploads/                       # Uploaded resumes (gitignored)
├── instance/                      # SQLite DB + generated reports (gitignored)
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## 🔒 Security Notes

- Passwords hashed with PBKDF2-SHA256 (Werkzeug), never stored in plaintext
- JWT stored in an `httponly`, `SameSite=Lax` cookie (mitigates XSS token theft)
- Google OAuth uses a signed `state` token to prevent CSRF on the callback
- Role-based access control (`@recruiter_required`, `@admin_required`) on every
  non-public route; recruiter/admin routes additionally check resource ownership
  (a recruiter can only see/edit their own jobs)
- Admin accounts are never self-registrable — only created via `flask promote-admin`
- File uploads restricted by extension and size (5MB max)
- Parameterized SQL queries throughout (`sqlite3` placeholders) — no string-built SQL
- `secure_filename()` applied to all uploaded filenames

For production, add: HTTPS termination (Nginx), rate limiting, CSRF tokens on
forms, and a managed Postgres/MySQL instance in place of SQLite.

## 📄 License

MIT — see `LICENSE`.

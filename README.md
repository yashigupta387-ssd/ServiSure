# ServiSure

[![tests](https://github.com/SudhanshuChandra707/ServiSure/actions/workflows/tests.yml/badge.svg)](https://github.com/SudhanshuChandra707/ServiSure/actions/workflows/tests.yml)

**AI-Powered Local Service Reliability and Recommendation System**

> *Find reliable services. Empower skilled workers.*

ServiSure is a web application that helps residents of **Greater Noida, Uttar Pradesh** find reliable
local service providers (plumbers, electricians, AC technicians, carpenters, cleaners and others) and
helps skilled workers build a verifiable reputation. Every provider receives a transparent
**Trust Score** (0–100) that is calculated only from bookings, booking-linked reviews and administrator-upheld
complaints recorded on the platform, and customers receive **explained recommendations** that also give
new providers a fair chance to be discovered.

The project was developed as an MCA academic project. It is built with Django 5.2 and MySQL.

> **All demonstration data is fictional.** The names, phone numbers, addresses, bookings, reviews,
> complaints and "verification documents" created by `python manage.py seed_demo` are invented for
> demonstration. They do not describe real people or real businesses. Accounts ending in
> `@servisure.demo` are demonstration accounts.

---

## Contents

1. [Features](#features)
2. [Technology stack](#technology-stack)
3. [Project structure](#project-structure)
4. [Installation](#installation)
5. [Configuration (.env)](#configuration-env)
6. [Demonstration accounts](#demonstration-accounts)
7. [Final acceptance demo walkthrough](#final-acceptance-demo-walkthrough)
8. [Main URLs](#main-urls)
9. [Running the tests](#running-the-tests)
10. [Management commands](#management-commands)
11. [Security measures implemented](#security-measures-implemented)
12. [Known limitations](#known-limitations)
13. [Further documentation](#further-documentation)

---

## Features

### For customers
- Registration and login with an e-mail address and password; an optional home locality is used for
  recommendations.
- Browse service categories and search providers by keyword, service, locality (the selected locality
  and the other localities of the same zone), "verified only", "available now" and maximum price.
- Sort results by best match (recommendation ranking), Trust Score, rating, price or experience. Every
  result carries a one-sentence explanation of why it is shown.
- Provider profile with Trust Score, confidence level, six-component breakdown with explanations,
  score-history chart (Chart.js), services and prices, localities served and visible reviews.
- Side-by-side comparison of two or three providers.
- Booking requests with date and time (up to 60 days ahead), locality, address and problem description;
  the quoted price is taken from the provider's price for that service.
- Booking list with tabs (active, completed, cancelled/rejected, all), booking detail with a full status
  timeline, cancellation (an accepted booking only up to 2 hours before the scheduled time).
- One verified review per completed booking (rating 1–5, comment, "arrived on time?", "price as agreed?"),
  within 30 days of completion.
- Booking-linked complaints (only for bookings the provider had accepted) with status tracking.
- Personalised dashboard with up to six recommendations, bookings awaiting a review and notifications.

### For service providers
- Registration as a provider, or adding the provider role to an existing customer account (one account
  can hold both roles and switch between the two dashboards).
- Profile management: headline, description, experience, base price, photo, availability, working days
  and localities served; a seven-item profile-completion meter. A profile appears in search only when it
  has a headline, at least one service and at least one locality.
- Services with an indicative price per visit, per hour or per job.
- Upload of a verification document (PDF/JPG/PNG, at most 5 MB) to request a "Verified" badge.
- Booking requests: accept, reject, start, mark completed (final price required) and cancel an accepted
  booking (reason required). The customer's address and phone number are shown only after acceptance.
- Availability switch, worker dashboard with Trust Score breakdown and history chart, pending and active
  jobs, recent reviews; list of received reviews.

### For administrators
- Administrator dashboard: totals, Chart.js charts (bookings by status, bookings per month, bookings per
  category, Trust Score bands), verification queue (approve / reject with a note), open complaints,
  suspicious-activity flags and top providers.
- Complaint workflow: Open → Under review → Upheld / Dismissed (a resolved complaint can be re-opened to
  Under review). Only **upheld** complaints affect the Trust Score.
- Django admin site ("ServiSure Administration") for categories, localities, users (activate/deactivate),
  provider profiles (verify, reject, recalculate score), reviews (hide/show for moderation), complaints,
  bookings (status and timestamp fields read-only, because status changes must go through the state
  machine; the event timeline is shown inline) and Trust Score history (no manual creation).
- Private verification documents viewable only by administrators.

### Platform features
- **Trust Score engine** – transparent, rule-based weighted score with six components, a minimum of
  3 completed jobs ("Not Enough Data Yet" before that), missing-data re-weighting, confidence levels and a
  full history. See [docs/TRUST_SCORE_ALGORITHM.md](docs/TRUST_SCORE_ALGORITHM.md).
- **Explainable recommendation engine** – six-factor knowledge-based ranking with a fair-discovery rule for
  new providers and a generated explanation sentence. This is a rule-based method, not machine learning.
- **Booking state machine** – one function (`apps/bookings/transitions.py::change_status`) performs every
  status change with role checks, row locking, an audit event and a notification.
- **In-app notifications** for booking, review, complaint, verification and score events.
- **Read-only JSON API** (Django REST Framework). See [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).
- **Repeatable demonstration data** (`seed_demo`) whose Trust Scores are produced by the real engine.

---

## Technology stack

| Layer | Technology | Version |
|---|---|---|
| Language | Python | 3.12 or newer (tested on 3.14.6) |
| Web framework | Django | 5.2.20 |
| REST API | Django REST Framework | 3.16.1 |
| Database | MySQL (project database) | 8.0 or 8.4 |
| MySQL driver | mysqlclient | 2.3.2 |
| Image handling | Pillow | 13.0.0 |
| Environment variables | python-dotenv | 1.2.4 |
| Django dependencies | asgiref / sqlparse / tzdata | 3.13.0 / 0.6.1 / 2026.6 |
| Test coverage | coverage | 7.18.0 |
| CSS framework | Bootstrap (CDN) | 5.3.3 |
| Icons | Bootstrap Icons (CDN) | 1.11.3 |
| Charts | Chart.js (CDN) | 4.4.1 |
| Fallback database | SQLite (bundled with Python) | – |

All Python package versions are pinned in [requirements.txt](requirements.txt). Bootstrap, Bootstrap Icons
and Chart.js are loaded from the jsDelivr CDN in `templates/base.html`, so the browser needs internet access.

---

## Project structure

```text
ServiSure/
├── manage.py
├── requirements.txt
├── .env.example                 # template for the local .env file (never commit .env)
├── config/                      # Django project package
│   ├── settings.py              # settings read from environment variables
│   ├── urls.py                  # root URL configuration
│   ├── wsgi.py / asgi.py
├── apps/
│   ├── accounts/                # custom User (e-mail login), UserRole, Notification, RBAC decorators
│   ├── services/                # ServiceCategory, ServiceArea (localities and zones)
│   ├── workers/                 # WorkerProfile, WorkerService, WorkerServiceArea, search, profile, compare
│   ├── bookings/                # Booking, BookingEvent, state machine (transitions.py)
│   ├── reviews/                 # Review and review eligibility rules
│   ├── complaints/              # Complaint and the administrator complaint workflow
│   ├── trust_engine/            # Trust Score calculator, TrustScoreHistory, recalculate_trust command
│   ├── recommendations/         # recommendation ranking, fair discovery, explanations
│   └── dashboard/               # landing page, dashboards, suspicious-activity flags, JSON API, seed_demo
├── templates/                   # Django templates (base layout, pages per app, includes, error pages)
├── static/                      # css/servisure.css, js/app.js, images/favicon.svg
├── media/
│   ├── public/                  # MEDIA_ROOT: profile photos (served at /media/ in DEBUG)
│   └── private/                 # PRIVATE_MEDIA_ROOT: verification documents (no public URL)
├── tests/                       # automated test suite (Django test runner)
└── docs/
    ├── PROJECT_OVERVIEW.md
    ├── DATABASE_DESIGN.md
    ├── TRUST_SCORE_ALGORITHM.md
    ├── API_DOCUMENTATION.md
    └── er_diagram.png
```

---

## Installation

### Prerequisites
- Python 3.12 or newer (`python --version`)
- MySQL Server 8.0 or 8.4 (8.0.16 or newer is needed for the database check constraints to be enforced)
- Git (optional) and an internet connection for `pip` and for the CDN assets

### 1. Create a virtual environment and install the dependencies

**Windows (PowerShell)**

```powershell
cd C:\Projects\ServiSure
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell refuses to run `Activate.ps1`, allow local scripts for the current user once with
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**Linux / macOS (bash or zsh)**

```bash
git clone https://github.com/SudhanshuChandra707/ServiSure.git
cd ServiSure
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`mysqlclient` is compiled on Linux/macOS and needs the MySQL client development headers and a C compiler,
for example `sudo apt install python3-dev default-libmysqlclient-dev build-essential pkg-config` on
Debian/Ubuntu, or `brew install mysql-client pkg-config` on macOS. If `mysqlclient` cannot be installed,
`config/settings.py` falls back to PyMySQL when it is installed (`pip install PyMySQL`).

### 2. Create the MySQL database and user

Log in to MySQL as an administrative user (`mysql -u root -p`) and run, replacing `'...'` with a strong
password of your choice:

```sql
CREATE DATABASE servisure CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'servisure'@'localhost' IDENTIFIED BY '...';
GRANT ALL PRIVILEGES ON servisure.* TO 'servisure'@'localhost';
-- The Django test runner creates and drops a separate database named test_servisure,
-- so the user also needs privileges (including CREATE and DROP) on that database:
GRANT ALL PRIVILEGES ON test_servisure.* TO 'servisure'@'localhost';
FLUSH PRIVILEGES;
```

`.env.example` uses `DB_HOST=127.0.0.1`, which connects over TCP. MySQL may treat `'servisure'@'localhost'`
and TCP connections from `127.0.0.1` differently on some installations; if the login is refused, either
set `DB_HOST=localhost` or create the user as `'servisure'@'127.0.0.1'` as well.

### 3. Create the `.env` file

**Windows (PowerShell)**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS**

```bash
cp .env.example .env
```

Open `.env` and set at least `SECRET_KEY` and `DB_PASSWORD`. A random secret key can be generated with:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 4. Create the tables, load the demonstration data and start the server

The commands are the same on every platform (with the virtual environment activated):

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser      # optional – seed_demo already creates admin@servisure.demo
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in a browser. `createsuperuser` asks for an e-mail address, a first name and
a password; superusers automatically receive the administrator role.

### SQLite fallback (only for machines without MySQL)

MySQL is the project database. For a quick demonstration on a machine without a MySQL server, the
settings also accept SQLite. In `.env` set:

```ini
DB_ENGINE=sqlite
# SQLITE_NAME=servisure.sqlite3   (optional; the default file name)
```

and run the same `migrate`, `seed_demo` and `runserver` commands. The database file is created in the
project folder. **This is a fallback only:** MySQL-specific behaviour (utf8mb4 character set, strict
SQL mode, InnoDB row locking) is not exercised on SQLite, and the database design in
[docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) describes the MySQL schema.

---

## Configuration (.env)

All secrets and environment-specific values are read from environment variables, loaded from `.env` by
python-dotenv (`config/settings.py`).

| Variable | Default in settings | Purpose |
|---|---|---|
| `SECRET_KEY` | none | Required when `DEBUG` is off (the server refuses to start without it). A development-only key is used when `DEBUG=True` and the variable is empty. |
| `DEBUG` | `False` | `True` only for development. |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated host names. |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma-separated origins, needed behind HTTPS on a real domain. |
| `DB_ENGINE` | `mysql` | `mysql` (project database) or `sqlite` (fallback). |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | `servisure`, `servisure`, empty, `127.0.0.1`, `3306` | MySQL connection. |
| `SQLITE_NAME` | `servisure.sqlite3` | File name used when `DB_ENGINE=sqlite`. |
| `SECURE_COOKIES` | `True` | When `DEBUG` is off, marks session and CSRF cookies as Secure (HTTPS only). |
| `LOG_LEVEL` | `INFO` | Level of the `servisure` logger. |

Business rules are kept together in the `SERVISURE` setting: city `Greater Noida`, review window
30 days, minimum notice of 2 hours for a customer to cancel an accepted booking, at most 3 providers in a
comparison, and 6 recommendations on the customer dashboard.

---

## Demonstration accounts

Created by `python manage.py seed_demo`. **The password of every demonstration account is
`ServiSure@2026`.** All people and data are fictional.

| Role | E-mail | Name | Notes |
|---|---|---|---|
| Administrator | `admin@servisure.demo` | Demo Administrator | Superuser; administrator dashboard and Django admin |
| Customer | `customer1@servisure.demo` | Aditi Sharma | Locality Alpha 1; used in the acceptance demo |
| Customer | `customer2@servisure.demo` | Rohit Mehra | Beta 1 |
| Customer | `customer3@servisure.demo` | Neha Gupta | Gamma 1 |
| Customer | `customer4@servisure.demo` | Karan Malhotra | Gaur City |
| Customer | `customer5@servisure.demo` | Priya Nair | Delta 1 |
| Customer | `customer6@servisure.demo` | Sameer Khan | Knowledge Park III |
| Provider | `worker1@servisure.demo` | **Ramesh Kumar** | **Plumber, Alpha 1** (also Alpha 2, Beta 1, Beta 2); verified; used in the acceptance demo |
| Provider | `worker2@servisure.demo` | Suresh Yadav | Plumbing and RO purifier; verified |
| Provider | `worker3@servisure.demo` | Imran Khan | Electrician; verified |
| Provider | `worker4@servisure.demo` | Vikas Sharma | Electrician; not verified; has an open complaint |
| Provider | `worker5@servisure.demo` | Manoj Vishwakarma | Carpenter; verified |
| Provider | `worker6@servisure.demo` | Deepak Chauhan | AC and appliance repair; verified; one upheld complaint |
| Provider | `worker7@servisure.demo` | Sunita Devi | House cleaning; verified |
| Provider | `worker8@servisure.demo` | Rajesh Pal | Painter; not verified |
| Provider | `worker9@servisure.demo` | Farhan Ali | Pest control; verified |
| Provider | `worker10@servisure.demo` | Neeraj Gupta | RO purifier and appliance repair; verified |
| Provider | `worker11@servisure.demo` | **Arjun Singh** | **New plumber** (Alpha 1, Beta 1) with 1 completed job – shows "Not Enough Data Yet" and demonstrates **fair discovery**; verification pending |
| Provider | `worker12@servisure.demo` | Pooja Rani | New house cleaner with no completed jobs |
| Provider | `worker13@servisure.demo` | **Anil Verma** | Electrician with a **low Trust Score**: worker cancellations, late arrivals, price deviations and two upheld complaints; appears in the **suspicious-activity flags** |

`seed_demo` is repeatable: it deletes only the accounts ending in `@servisure.demo` (and their bookings,
reviews, complaints and files) and creates them again. Service categories and localities are updated in
place. The random generator uses a fixed seed (`--seed 2026` by default), and the Trust Scores are computed
by the real trust engine from the generated bookings, not typed in.

---

## Final acceptance demo walkthrough

This walkthrough exercises the complete booking life cycle and shows the Trust Score being updated by the
system. Run `python manage.py seed_demo` first so the starting data is known.

| Step | Actor | Action | What to observe |
|---|---|---|---|
| 1 | – | Start the server (`python manage.py runserver`) and open <http://127.0.0.1:8000/>. | Landing page of ServiSure. |
| 2 | Customer | Log in as `customer1@servisure.demo` (Aditi Sharma, locality Alpha 1). | Customer dashboard with recommendations and notifications. |
| 3 | Customer | Search for **Plumbing** in locality **Alpha 1** (`/workers/search/`). | Ranked plumbers serving the Alpha–Beta zone, each with an explanation sentence; Arjun Singh (new provider) is listed with "Not Enough Data Yet". |
| 4 | Customer | Open **Ramesh Kumar**'s profile. | Trust Score, confidence, six-component breakdown, score-history chart, services, localities and reviews. Note the current score, completed jobs and review count. |
| 5 | Customer | Fill in the booking form: service Plumbing, locality Alpha 1, a future date and time, an address and a description of at least 10 characters; submit. | Booking created with status **Pending** and a reference such as `SS-00042`; the quoted price is Ramesh Kumar's plumbing price. Ramesh Kumar receives a notification. |
| 6 | Provider | Log out and log in as `worker1@servisure.demo`. Open **Booking requests** (`/bookings/requests/`). | The new request appears under "New requests". |
| 7 | Provider | Open the booking and click **Accept**. | Status **Accepted**; the customer's address and phone number are now visible to the provider; the customer is notified. |
| 8 | Provider | Click **Start job**. | Status **In Progress**; the timeline records the event. |
| 9 | Provider | Enter the final price and click **Mark completed**. | Status **Completed** (the change is refused without a final price). The customer is asked to rate the job. The Trust Score is recalculated. |
| 10 | Customer | Log in again as `customer1@servisure.demo`, open the booking (My bookings → Completed) and write a review: rating, comment (10–1000 characters), "arrived on time?" and "price as agreed?". | Review saved; a second review for the same booking is not possible. Ramesh Kumar is notified of the new review. |
| 11 | Customer | Open Ramesh Kumar's profile again. | Completed jobs and review count have increased, the new review is listed and the score history has new points; the Trust Score shown is the recalculated value. |
| 12 | Provider | Log in as `worker1@servisure.demo` and open the worker dashboard (`/worker/`). | The dashboard shows the recalculated Trust Score, its breakdown and history chart, the completed job and the new review; if the score value changed, a notification "Your Trust Score is now …" is present. |

Optional extensions: log in as `admin@servisure.demo` to see the administrator dashboard, the
suspicious-activity flags for Anil Verma and the verification request of Arjun Singh; raise a complaint as
the customer and uphold or dismiss it as the administrator to see its effect on the score.

---

## Main URLs

| URL | Name | Access | Purpose |
|---|---|---|---|
| `/` | `dashboard:landing` | public | Landing page |
| `/trust-score/` | `dashboard:trust_explained` | public | How the Trust Score works |
| `/services/` | `services:categories` | public | Service categories |
| `/workers/search/` | `workers:search` | public | Search and ranked results |
| `/workers/compare/?ids=1,2,3` | `workers:compare` | public | Compare up to three providers |
| `/workers/<id>/` | `workers:profile` | public (listed profiles) | Provider profile and Trust Score breakdown |
| `/accounts/register/`, `/accounts/login/`, `/accounts/logout/` | `accounts:*` | public | Registration, login, logout (POST) |
| `/accounts/profile/`, `/accounts/password/` | `accounts:profile`, `accounts:password_change` | logged in | Account details and password change |
| `/accounts/notifications/` | `accounts:notifications` | logged in | Notifications |
| `/dashboard/` | `dashboard:customer` | customer | Customer dashboard and recommendations |
| `/bookings/` | `bookings:mine` | customer | My bookings |
| `/bookings/new/<worker_id>/` | `bookings:create` | customer | Booking request |
| `/bookings/<id>/` | `bookings:detail` | booking's customer or provider, administrator | Booking detail and actions |
| `/reviews/booking/<booking_id>/`, `/reviews/written/` | `reviews:create`, `reviews:written` | customer | Write a review; reviews written |
| `/complaints/`, `/complaints/new/<booking_id>/` | `complaints:mine`, `complaints:create` | customer | My complaints; raise a complaint |
| `/worker/` | `dashboard:worker` | provider | Worker dashboard |
| `/bookings/requests/` | `bookings:requests` | provider | Incoming booking requests and jobs |
| `/workers/me/edit/`, `/workers/me/services/`, `/workers/me/verification/` | `workers:*` | provider | Profile, services, verification |
| `/reviews/received/` | `reviews:received` | provider | Reviews received |
| `/admin-dashboard/` | `dashboard:admin` | administrator | Administrator dashboard |
| `/admin-dashboard/complaints/` | `dashboard:admin_complaints` | administrator | Complaint queue and resolution |
| `/workers/<id>/document/` | `workers:document` | administrator | Stream a private verification document |
| `/admin/` | Django admin | administrator (staff) | Data management |
| `/api/...` | `api:*` | see API documentation | Read-only JSON API |

---

## Running the tests

The automated tests are in the `tests/` package, one module per area: `test_accounts.py`, `test_access.py`,
`test_workers.py`, `test_search.py`, `test_bookings.py`, `test_reviews.py`, `test_trust_engine.py`,
`test_recommendations.py`, `test_complaints.py`, `test_security.py`, `test_dashboard.py` and
`test_acceptance.py` (the full customer-to-review journey and the `seed_demo` command), with shared
helpers in `factories.py`. Each test's docstring starts with its test ID (TC-01 to TC-46, TC-EX-xx, TC-SEC-xx).

```bash
python manage.py test                 # whole suite
python manage.py test tests.test_trust_engine -v 2   # one module, verbose
```

With `DB_ENGINE=mysql` the test runner creates and afterwards drops the database `test_servisure`
(utf8mb4 / utf8mb4_unicode_ci), which is why the MySQL user needs privileges on it. With
`DB_ENGINE=sqlite` an in-memory database is used.

Coverage:

```bash
coverage run --source=apps,config manage.py test
coverage report -m
coverage html          # writes htmlcov/index.html
```

Test results from an actual run are recorded in [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md).

### Continuous integration

Every push and pull request runs [`.github/workflows/tests.yml`](.github/workflows/tests.yml) in GitHub
Actions. It runs the whole suite three times: on SQLite with Python 3.12, on SQLite with Python 3.14
(with `manage.py check`, a missing-migration check, coverage and `seed_demo`), and on a **MySQL 8.0**
server with Python 3.14 (migrations, tests and `seed_demo`). The status badge at the top of this file
shows the result of the latest run.

---

## Management commands

| Command | Description |
|---|---|
| `python manage.py seed_demo [--seed N]` | Create (or re-create) the fictional Greater Noida demonstration data: 9 service categories, 17 localities in 5 zones, 1 administrator, 6 customers, 13 providers, past bookings in every status, reviews, complaints, notifications and Trust Score histories produced by the trust engine. |
| `python manage.py recalculate_trust [worker_id ...]` | Recalculate the Trust Score of every provider, or only of the given `WorkerProfile` ids, and print the results. Writes a history row with trigger "manual" for each provider. |
| `python manage.py migrate` | Create or update the database tables. |
| `python manage.py createsuperuser` | Create an administrator (e-mail login; the administrator role is added automatically). |
| `python manage.py collectstatic` | Copy static files to `staticfiles/` for deployment behind a web server. |

---

## Security measures implemented

- **Authentication** – Django's authentication with e-mail as the login name (stored in lower case);
  passwords are stored as salted hashes by Django's default password hasher; password validators enforce
  a minimum of 8 characters and reject passwords that are common, entirely numeric or too similar to the
  user's details.
- **Role-based access control** – roles are stored in `UserRole`; the decorators `customer_required`,
  `worker_required` and `admin_required` (`apps/accounts/decorators.py`) protect every role-specific view;
  administrators are staff users.
- **Object-level access control** – a booking is returned only to its customer, its provider or an
  administrator (otherwise HTTP 404, so the existence of other bookings is not revealed); a complaint only
  to the customer who raised it or an administrator; providers can edit only their own services.
- **CSRF protection** on all forms (`CsrfViewMiddleware`); every state-changing action that is not a form
  page (status changes, role changes, availability, service update/delete, verification decisions) accepts
  only POST requests.
- **Business-rule enforcement on the server** – all booking status changes go through one state machine
  that checks the actor's side, the allowed transition and the extra rules; reviews and complaints have
  server-side eligibility checks.
- **Concurrency safety** – booking status changes, complaint resolution and Trust Score recalculation lock
  the affected row (`select_for_update`) inside a transaction; the unique booking key on `Review`
  guarantees one review per booking even under simultaneous submissions; score recalculation runs only
  after the transaction commits.
- **Privacy of contact data** – the customer's address and phone number are shown to the provider only
  after the booking has been accepted; the JSON API returns no phone numbers, addresses or documents.
- **Private file storage** – verification documents are stored in `media/private/`, outside `MEDIA_ROOT`,
  have no public URL and are streamed only to administrators through a permission-checked view.
- **Upload validation** – profile photos: JPG/JPEG/PNG/WEBP, at most 2 MB, validated as images by Pillow;
  documents: PDF/JPG/JPEG/PNG, at most 5 MB.
- **Open-redirect protection** – notification links and the `next` parameter of booking actions are
  redirected only to local paths.
- **Injection protection** – all database access uses the Django ORM (parameterised queries); templates
  escape output automatically.
- **Security headers and cookies** – `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin`, HttpOnly session cookie; Secure session and CSRF cookies when `DEBUG` is off.
- **Secrets management** – the secret key and database credentials come from `.env`, which is excluded by
  `.gitignore`; the application refuses to start without `SECRET_KEY` when `DEBUG` is off.
- **Audit trail** – every booking creation and status change is stored in `BookingEvent` with the actor and
  time; every score calculation is stored in `TrustScoreHistory` with its trigger.
- **Database integrity** – MySQL strict mode (`STRICT_TRANS_TABLES`), foreign keys, unique constraints
  and check constraints (see [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md)).
- **Account deactivation** – administrators deactivate accounts instead of deleting them; deactivated
  providers disappear from search.

---

## Known limitations

- **No payments.** Prices are indicative; the final price is recorded by the provider, but no money is
  handled by the platform.
- **No real identity verification.** Verification is a manual administrator decision on an uploaded
  document; no external identity service is used. The demonstration documents are placeholder images.
- **No GPS or distance calculation.** "Nearby" means another locality in the same zone of Greater Noida.
- **CDN assets need internet access.** Bootstrap, Bootstrap Icons and Chart.js are loaded from a CDN; the
  pages lose their styling and charts offline.
- **Fictional data.** The demonstration data is invented; the Trust Score weights have not been calibrated
  with real users.
- **Single city.** Localities and zones cover Greater Noida only (the city is a configuration value).
- **Notifications are in-app only.** No e-mail, SMS or push notifications are sent, and there is no
  e-mail-based password reset or e-mail address verification.
- **No login throttling** (rate limiting of failed login attempts) is implemented.
- **MySQL check constraints need MySQL 8.0.16 or newer.** On older servers Django does not create them and
  only the application-level validation applies.
- **Simple slot rule.** A request is refused on a day the provider does not work, or within 90 minutes of
  one of the provider's confirmed (Accepted or In Progress) jobs. Job length is not modelled, and Pending
  requests do not block a slot.
- **MySQL tested only in CI.** No MySQL server was available on the development machine, so the manual
  browser checks used SQLite. The automated tests, migrations and `seed_demo` do run on MySQL 8.0 in
  GitHub Actions and pass there; MySQL 8.4 has not been tried (see [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md)).

---

## Further documentation

| Document | Contents |
|---|---|
| [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) | Problem statement, objectives, scope, requirements, architecture, booking state machine, privacy design, suspicious-activity flags, future scope |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | ER diagram, table definitions, constraints and indexes, normalisation, MySQL configuration |
| [docs/TRUST_SCORE_ALGORITHM.md](docs/TRUST_SCORE_ALGORITHM.md) | Trust Score formula, rules and recommendation ranking |
| [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | Read-only JSON API endpoints |

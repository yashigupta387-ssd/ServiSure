# ServiSure – Project Overview

**AI-Powered Local Service Reliability and Recommendation System**
*Find reliable services. Empower skilled workers.*
Service region: Greater Noida, Uttar Pradesh

This document describes the purpose, requirements and design of ServiSure as implemented in the code.
Related documents: [README](../README.md), [Database design](DATABASE_DESIGN.md),
[Trust Score algorithm](TRUST_SCORE_ALGORITHM.md), [JSON API](API_DOCUMENTATION.md).

---

## 1. Problem statement

Residents of a growing city such as Greater Noida regularly need plumbers, electricians, AC technicians,
carpenters, cleaners and other local service providers. In practice they rely on word of mouth, society
notice boards or general listings, where:

- there is no reliable way to judge whether a provider arrives on time, finishes the work and charges
  the agreed price;
- ratings, where they exist, are often not tied to an actual job, so they can be inflated or unfair;
- a single star average hides *why* a provider is good or poor, and a provider with one review can appear
  better than one with fifty;
- capable workers who are new to an area have no visible track record and are rarely chosen, so they find
  it hard to build a reputation;
- sharing a home address and phone number with an unknown person before a job is confirmed is a privacy risk.

ServiSure addresses these problems with a booking platform in which every review and complaint is linked
to a real booking, and in which each provider's reliability is summarised by a transparent, explainable
Trust Score calculated from recorded evidence.

## 2. Objectives

1. Provide a single platform where customers can search, compare and book local service providers in
   Greater Noida by service and locality.
2. Compute a **transparent Trust Score** (0–100) for each provider from booking outcomes, punctuality,
   verified feedback, upheld complaints, cancellations and price adherence, and show its breakdown and
   history.
3. Accept reviews **only for completed bookings** (one per booking) and complaints **only for accepted
   bookings**, so that reputation data is evidence-based.
4. Rank providers with an **explainable recommendation method** and give **new providers fair discovery**
   instead of burying them at the bottom.
5. Protect customer privacy by revealing contact details only when a booking is accepted, and keep
   verification documents private.
6. Give administrators the tools to verify providers, resolve complaints, moderate reviews and notice
   suspicious activity.

## 3. Scope

### 3.1 In scope
- Web application for three roles: customer, service provider and administrator (one account may hold
  both the customer and the provider role).
- Service categories and localities of Greater Noida grouped into zones.
- Provider profiles, services with indicative prices, localities served, working days and availability.
- Search, filtering, sorting, comparison and recommendations with explanations.
- Booking life cycle governed by a state machine, with an audit timeline.
- Booking-linked reviews and complaints; administrator complaint workflow and review moderation.
- Rule-based Trust Score engine with history; manual and automatic recalculation.
- Manual provider verification based on an uploaded document.
- In-app notifications; administrator dashboard with charts and suspicious-activity flags.
- Read-only JSON API; repeatable fictional demonstration data.

### 3.2 Out of scope
- Online payments, invoices, commissions or refunds.
- Automated identity verification against external or government databases.
- GPS location, maps, distance calculation or live tracking.
- E-mail, SMS or push notifications; e-mail-based password reset.
- Native mobile applications.
- Machine-learning models (the Trust Score and the recommendation ranking are deliberately rule-based).
- Cities other than Greater Noida.

## 4. User roles and functional requirements

Roles are stored in the `UserRole` table (`customer`, `worker`, `admin`). Administrators are staff users
(`is_staff`); `createsuperuser` and `seed_demo` also add the `admin` role row, but access is decided by the staff flag alone.

### 4.1 Customer

| ID | Requirement |
|---|---|
| FR-C1 | Register with e-mail, first name, optional last name, optional 10-digit Indian mobile number, optional locality and password; log in with e-mail and password; change password; edit profile. |
| FR-C2 | Browse active service categories. |
| FR-C3 | Search listed providers by keyword, category, locality (the selected locality or another locality of the same zone), verified only, available now and maximum price; sort by best match, Trust Score, rating, price or experience; 12 results per page, each with an explanation. |
| FR-C4 | View a provider profile with Trust Score, confidence, six-component breakdown, score history, services, localities, working days and the ten latest visible reviews. |
| FR-C5 | Compare two or three providers side by side. |
| FR-C6 | Request a booking for a service the provider offers, in a locality the provider serves, at a future date and time no more than 60 days ahead, with an address and a description of at least 10 characters. Booking is refused if the provider is unavailable or is the customer themself, if the provider does not work on that weekday, or if the time is within 90 minutes of one of the provider's confirmed jobs. These rules are checked on the server for every request, not only by the form. |
| FR-C7 | View own bookings by tab (active, completed, cancelled/rejected, all) and the booking detail with its event timeline. |
| FR-C8 | Cancel a Pending booking; cancel an Accepted booking only if the scheduled time is at least 2 hours away. |
| FR-C9 | Write one review per Completed booking within 30 days of completion: rating 1–5, comment of 10–1000 characters, "arrived on time?" and "price as agreed?". |
| FR-C10 | Raise a complaint (type and description of at least 20 characters) about a booking that the provider had accepted; at most one open or under-review complaint per booking at a time; follow its status. |
| FR-C11 | See up to six personalised recommendations, bookings awaiting a review and recent notifications on the customer dashboard. |
| FR-C12 | Add the provider role to the same account and switch between dashboards. |

### 4.2 Service provider

| ID | Requirement |
|---|---|
| FR-W1 | Register as a provider (a profile is created automatically) or add the provider role to a customer account. |
| FR-W2 | Maintain the profile: headline, description, years of experience (0–60), base price, photo, availability, working days and localities served; see a seven-item profile-completion meter. |
| FR-W3 | Add, update and remove services with an indicative price per visit, per hour or per job; a service with open bookings cannot be removed. |
| FR-W4 | Appear in search only when the profile has a headline, at least one service and at least one locality, and the account is active. |
| FR-W5 | Upload a verification document (PDF, JPG or PNG up to 5 MB) to request verification; see the result and the administrator's note. |
| FR-W6 | View incoming requests and jobs by tab; accept or reject a Pending request; start an Accepted job; mark an In-Progress job Completed with the final price; cancel an Accepted booking with a reason. |
| FR-W7 | See the customer's address and phone number only after accepting the booking. |
| FR-W8 | Switch availability on or off; while unavailable, no new requests can be made. |
| FR-W9 | View the worker dashboard: Trust Score, breakdown, history chart, pending/active/recent jobs, recent reviews; view all received reviews. |
| FR-W10 | Receive notifications about requests, cancellations, reviews, complaint outcomes, verification decisions and Trust Score changes. |

### 4.3 Administrator

| ID | Requirement |
|---|---|
| FR-A1 | View the administrator dashboard: totals (customers, providers, bookings, completed, pending, open complaints), charts (bookings by status, bookings per month over the last year, bookings per category, Trust Score bands), top five providers and categories with provider counts. |
| FR-A2 | Review verification requests, open the private document, approve or reject with a note. |
| FR-A3 | Process complaints: Open → Under review → Upheld or Dismissed, with notes; re-open a resolved complaint to Under review. Upholding (or re-opening an upheld complaint) triggers a Trust Score recalculation. |
| FR-A4 | See suspicious-activity flags (Section 8) with links to the relevant records. |
| FR-A5 | Use the Django admin site to manage categories, localities, users (activate/deactivate), provider profiles (verify, reject, recalculate score), reviews (hide/show, which recalculates the score), complaints, bookings (status fields read-only) and score history. |
| FR-A6 | Recalculate Trust Scores manually (`recalculate_trust` command or admin action). |

## 5. Non-functional requirements

| Category | Requirement and how it is met |
|---|---|
| **Security** | Hashed passwords with Django validators (minimum length 8, common, numeric and similarity checks); role-based decorators on every protected view; object-level checks returning HTTP 404 for other users' bookings; CSRF protection and POST-only state changes; server-side business rules; private document storage; upload type and size validation; open-redirect protection; security headers (`X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin`); secrets in `.env`. |
| **Data integrity and reliability** | MySQL InnoDB with foreign keys, unique and check constraints and strict SQL mode; transactions with row locks for status changes, complaint resolution and score recalculation; score recalculation after commit; append-only audit records (`BookingEvent`, `TrustScoreHistory`); `PROTECT` on foreign keys that would otherwise delete booking history. |
| **Performance** | Cached score and counters on `WorkerProfile` for search and sorting; indexes on frequently filtered columns (Section 4 of the database design); `select_related`/`prefetch_related` so that the number of queries for a result list does not grow with the number of providers; pagination (10 bookings, 12 search results and 20 notifications per page). |
| **Usability and accessibility** | Responsive Bootstrap 5.3 layout; consistent navigation per role; plain-language explanations of scores and recommendations; "Not Enough Data Yet" instead of a misleading zero; form help texts and field-level validation messages; status labels and timelines on bookings. |
| **Maintainability** | Nine Django apps with single responsibilities; one state-machine function for all booking status changes; Trust Score weights and business settings in one place each (`WEIGHTS`, `settings.SERVISURE`); pure calculator function separate from database code; automated test suite in `tests/`. |
| **Portability** | Pure-Python dependencies pinned in `requirements.txt`; configuration through environment variables; runs on Windows, Linux and macOS; MySQL 8.0/8.4 as the project database with an SQLite fallback for machines without MySQL. |
| **Privacy** | Contact details revealed only after acceptance; documents private; API without personal data; demonstration data entirely fictional (Section 7). |

## 6. System architecture

### 6.1 Three-tier architecture

| Tier | Implementation |
|---|---|
| **Presentation** | Server-rendered Django templates (`templates/`), Bootstrap 5.3.3, Bootstrap Icons 1.11.3 and Chart.js 4.4.1 from a CDN, `static/css/servisure.css` and `static/js/app.js`. A read-only JSON API (Django REST Framework) serves the same data in JSON. |
| **Application (business logic)** | Django 5.2 views, forms and service modules: authentication and roles, search, booking state machine, review and complaint rules, Trust Score engine, recommendation engine, notifications, dashboards and flags. |
| **Data** | MySQL 8 (InnoDB, utf8mb4) accessed through the Django ORM; file storage for public photos (`media/public`) and private documents (`media/private`). |

### 6.2 Django apps

| App | Responsibility |
|---|---|
| `accounts` | Custom `User` model with e-mail login, `UserRole`, `Notification`; registration, login, profile, role switching, notification list; RBAC decorators; context processor (unread count, active view); in-app notification service. |
| `services` | Reference data: `ServiceCategory` and `ServiceArea` (localities grouped into zones); category list page. |
| `workers` | `WorkerProfile`, `WorkerService`, `WorkerServiceArea`; search, provider profile, comparison, profile and service management, verification upload, private document streaming. |
| `bookings` | `Booking` and `BookingEvent`; booking creation service; the booking state machine (`transitions.py`); customer and provider booking lists and detail pages. |
| `reviews` | `Review`; eligibility rules (completed, own booking, once, within 30 days) and submission; review lists. |
| `complaints` | `Complaint`; complaint creation by customers and the administrator workflow service (`update_status`). |
| `trust_engine` | `TrustScoreHistory`; pure calculator (`calculator.py`), evidence gathering, recalculation, breakdown and explanations (`services.py`); `recalculate_trust` command. |
| `recommendations` | Six-factor ranking, fair-discovery rule and explanation sentences (`engine.py`, `explain.py`); no models. |
| `dashboard` | Landing page, "How the Trust Score works" page, customer/worker/administrator dashboards, verification and complaint decisions, suspicious-activity flags (`flags.py`), JSON API (`api.py`), `seed_demo` command. |

### 6.3 Request flow and module interaction

```mermaid
flowchart LR
    B["Browser<br/>(Bootstrap, Chart.js)"] -->|HTTP request| MW["Django middleware<br/>security, session, CSRF,<br/>authentication, messages"]
    MW --> URL["URL dispatcher<br/>config/urls.py"]
    URL --> V["Views<br/>role decorators and<br/>object-level checks"]
    URL --> API["JSON API<br/>dashboard/api.py (DRF)"]

    V --> ACC["accounts<br/>users, roles, notifications"]
    V --> WRK["workers<br/>profiles, services, search"]
    V --> BKG["bookings<br/>state machine<br/>transitions.change_status"]
    V --> REV["reviews<br/>eligibility, submit_review"]
    V --> CMP["complaints<br/>update_status"]
    V --> DSH["dashboard<br/>dashboards, flags"]

    WRK --> REC["recommendations<br/>ranking, fair discovery,<br/>explanations"]
    DSH --> REC
    API --> REC
    REC --> TE
    BKG -->|"on commit: completed or<br/>worker cancellation"| TE["trust_engine<br/>recalculate, breakdown"]
    REV -->|on commit| TE
    CMP -->|"on commit: upheld<br/>or re-opened"| TE
    BKG --> NOTE["accounts.notifications<br/>notify()"]
    REV --> NOTE
    CMP --> NOTE
    TE --> NOTE

    ACC & WRK & BKG & REV & CMP & TE & DSH --> ORM["Django ORM"]
    ORM --> DB[("MySQL 8<br/>InnoDB, utf8mb4")]
    WRK --> FS[("File storage<br/>media/public, media/private")]
    V -->|"rendered template"| B
```

## 7. Booking state machine

All status changes are made by `change_status()` in [`apps/bookings/transitions.py`](../apps/bookings/transitions.py).
It locks the booking row, checks that the actor is the booking's customer or provider and that the
transition is in the `ALLOWED` table for that side, validates the extra rules, sets the relevant timestamp,
writes a `BookingEvent`, notifies the other party, and – after the transaction commits – recalculates the
provider's Trust Score when the booking is completed or cancelled by the provider.

```mermaid
stateDiagram-v2
    state "In Progress" as InProgress

    [*] --> Pending : Customer requests booking
    Pending --> Accepted : Worker accepts
    Pending --> Rejected : Worker rejects
    Pending --> Cancelled : Customer cancels
    Accepted --> InProgress : Worker starts job
    Accepted --> Cancelled : Customer (at least 2 h before) or Worker (reason required)
    InProgress --> Completed : Worker completes (final price required)
    Rejected --> [*]
    Cancelled --> [*]
    Completed --> [*]
```

| From | To | Allowed for | Extra rule | Effect |
|---|---|---|---|---|
| – | Pending | Customer | Provider available, offers the service and serves the locality; a working day, no confirmed job within 90 minutes; date in the future, at most 60 days ahead | `quoted_price` copied from the provider's price; provider notified |
| Pending | Accepted | Worker | – | `accepted_at` set; contact details become visible to the provider; customer notified |
| Pending | Rejected | Worker | – | `closed_at` set; customer notified |
| Pending | Cancelled | Customer | – | `closed_at`, `cancelled_by = customer`; provider notified |
| Accepted | In Progress | Worker | – | `started_at` set; customer notified |
| Accepted | Cancelled | Customer or Worker | Worker must give a reason; customer only if the scheduled time is at least 2 hours away (`CUSTOMER_CANCEL_MIN_HOURS`) | `closed_at`, `cancelled_by`, `cancel_reason`; other party notified; a worker cancellation triggers a score recalculation |
| In Progress | Completed | Worker | Final price required, between 0 and 999999.99 | `completed_at`, `final_price`; customer asked to review; score recalculation |

Rejected, Cancelled and Completed are final states. Any other transition is refused with the message
"This change is not allowed."

**Rules attached to the outcome of a booking**
- **Reviews** – only the booking's customer, only when the status is Completed, only once per booking
  (also enforced by the unique `booking_id` of `Review`) and only within 30 days of completion
  (`REVIEW_WINDOW_DAYS`).
- **Complaints** – only the booking's customer and only if the booking was accepted at some point
  (`accepted_at` is set), so a complaint can concern an accepted, in-progress, completed or
  later-cancelled booking. Only one Open or Under-review complaint per customer and booking at a time.
  A complaint affects the Trust Score only after an administrator marks it **Upheld**.

## 8. Suspicious-activity flags

The administrator dashboard lists flags produced by [`apps/dashboard/flags.py`](../apps/dashboard/flags.py).
The rules are deliberately simple; **a flag only brings a record to an administrator's attention and is
not proof of misconduct.** Flags are computed when the dashboard is opened and are not stored.

| Rule | Condition | Severity | Purpose |
|---|---|---|---|
| (a) Possible review farming | The same customer–provider pair has 3 or more completed bookings within any 7-day window (bookings completed in the last 30 days are examined). | warning | Detect artificial jobs created to inflate reviews and scores. |
| (b) Repeated upheld complaints | A provider has 2 or more complaints upheld (resolved) in the last 30 days. | danger | Highlight providers whose misconduct has been confirmed repeatedly. |
| (c) High cancellation rate | A provider with at least 5 accepted bookings cancelled more than 30% of them after accepting. | warning | Detect unreliable providers. |
| (d) Frequent customer cancellations | A customer cancelled 3 or more bookings in the last 7 days. | info | Detect customers who may be misusing bookings. |

Each flag links to the corresponding filtered list or record in the Django admin site. In the
demonstration data, the provider Anil Verma (`worker13`) is designed to trigger rules (b) and (c).

## 9. Privacy design

- **Contact details on a need-to-know basis.** The customer's address and phone number are shown to the
  provider only when the booking is Accepted, In Progress or Completed (`CONTACT_VISIBLE_STATUSES`).
- **Bookings are private to their parties.** A booking page is available only to its customer, its
  provider and administrators; other users receive HTTP 404.
- **Private verification documents.** Documents are stored under `media/private/`, outside the public
  media folder, have no URL and are streamed only to administrators.
- **Data minimisation.** The platform collects no payment details, no identity numbers, no GPS location
  and no date of birth. The phone number is optional. Locality is chosen from a fixed list.
- **Public profiles show only professional information.** Only listed profiles are public; the JSON API
  returns public profile fields only.
- **Fair treatment of new providers.** A provider with fewer than 3 completed jobs is shown as
  "Not Enough Data Yet" rather than with a low score.
- **Complaints are allegations until upheld.** Open and dismissed complaints do not affect the score.
- **Fictional demonstration data.** All seeded people, phone numbers, addresses and documents are invented
  and marked as fictional; demonstration accounts use the domain `@servisure.demo`, and seeded providers, bookings and complaints carry an `is_demo` flag.

## 10. Future scope

- Online payment integration and digital invoices.
- Integration with an official identity-verification service for providers.
- E-mail, SMS or WhatsApp notifications and e-mail-based password reset.
- Map-based locality selection and distance-based matching.
- Time-slot scheduling with conflict detection for providers.
- Extension to other cities through the existing city setting and locality/zone data.
- Hindi and other regional language interfaces.
- Calibration of Trust Score weights with real pilot data, and learning-based ranking once enough real data
  exists, while keeping explanations.
- Native or progressive mobile application using the JSON API.
- Login throttling and two-factor authentication for administrators.

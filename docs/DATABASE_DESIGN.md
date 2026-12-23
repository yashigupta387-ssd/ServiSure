# ServiSure – Database Design

This document describes the relational schema of ServiSure as defined by the Django models
(`apps/*/models.py`) and the initial migrations (`apps/*/migrations/0001_initial.py`). The project
database is **MySQL 8.0 / 8.4** with the InnoDB storage engine and the `utf8mb4` character set.
Related documents: [README](../README.md), [Project overview](PROJECT_OVERVIEW.md),
[Trust Score algorithm](TRUST_SCORE_ALGORITHM.md).

---

## 1. Entity–relationship diagram

The schema has **13 application entities**:

| App | Entities |
|---|---|
| `accounts` | User, UserRole, Notification |
| `services` | ServiceCategory, ServiceArea |
| `workers` | WorkerProfile, WorkerService, WorkerServiceArea |
| `bookings` | Booking, BookingEvent |
| `reviews` | Review |
| `complaints` | Complaint |
| `trust_engine` | TrustScoreHistory |

### 1.1 ER diagram (Mermaid, generated from the models)

Notation: `||` exactly one, `o|` zero or one, `o{` zero or many. PK = primary key, FK = foreign key,
UK = unique.

```mermaid
erDiagram
    User ||--o{ UserRole : "holds"
    User ||--o{ Notification : "receives"
    ServiceArea |o--o{ User : "is default locality of"
    User ||--o| WorkerProfile : "has provider profile"

    WorkerProfile ||--o{ WorkerService : "offers"
    ServiceCategory ||--o{ WorkerService : "is offered as"
    WorkerProfile ||--o{ WorkerServiceArea : "serves"
    ServiceArea ||--o{ WorkerServiceArea : "is served by"

    User ||--o{ Booking : "requests (customer)"
    WorkerProfile ||--o{ Booking : "receives"
    ServiceCategory ||--o{ Booking : "categorises"
    ServiceArea ||--o{ Booking : "locates"
    Booking ||--o{ BookingEvent : "is logged by"
    User |o--o{ BookingEvent : "acts in"

    Booking ||--o| Review : "is reviewed by"
    User ||--o{ Review : "writes"
    WorkerProfile ||--o{ Review : "receives"

    Booking ||--o{ Complaint : "is subject of"
    User ||--o{ Complaint : "raises"
    User |o--o{ Complaint : "resolves"

    WorkerProfile ||--o{ TrustScoreHistory : "has score history"

    User {
        bigint id PK
        varchar email UK
        varchar password
        varchar first_name
        varchar last_name
        varchar phone
        bigint locality_id FK
        bool is_active
        bool is_staff
        bool is_superuser
        datetime last_login
        datetime date_joined
    }
    UserRole {
        bigint id PK
        bigint user_id FK
        varchar role
        datetime created_at
    }
    Notification {
        bigint id PK
        bigint user_id FK
        varchar message
        varchar link
        bool is_read
        datetime created_at
    }
    ServiceCategory {
        bigint id PK
        varchar name UK
        varchar slug UK
        varchar icon
        varchar description
        smallint display_order
        bool is_active
        datetime created_at
    }
    ServiceArea {
        bigint id PK
        varchar name UK
        varchar zone
        varchar city
        varchar pincode
        bool is_active
    }
    WorkerProfile {
        bigint id PK
        bigint user_id FK, UK
        varchar headline
        longtext bio
        smallint experience_years
        varchar photo
        varchar id_document
        decimal base_price
        bool is_available
        varchar working_days
        varchar verification_status
        varchar verification_note
        datetime verification_requested_at
        decimal trust_score "cached"
        varchar trust_confidence "cached"
        int completed_jobs "cached"
        decimal avg_rating "cached"
        int review_count "cached"
        bool is_demo
        datetime created_at
        datetime updated_at
    }
    WorkerService {
        bigint id PK
        bigint worker_id FK
        bigint category_id FK
        decimal price
        varchar price_unit
    }
    WorkerServiceArea {
        bigint id PK
        bigint worker_id FK
        bigint area_id FK
    }
    Booking {
        bigint id PK
        bigint customer_id FK
        bigint worker_id FK
        bigint category_id FK
        bigint area_id FK
        varchar address
        longtext description
        datetime scheduled_at
        decimal quoted_price
        decimal final_price
        varchar status
        varchar cancelled_by
        varchar cancel_reason
        bool is_demo
        datetime created_at
        datetime updated_at
        datetime accepted_at
        datetime started_at
        datetime completed_at
        datetime closed_at
    }
    BookingEvent {
        bigint id PK
        bigint booking_id FK
        varchar from_status
        varchar to_status
        bigint actor_id FK
        varchar note
        datetime created_at
    }
    Review {
        bigint id PK
        bigint booking_id FK, UK
        bigint customer_id FK
        bigint worker_id FK
        smallint rating
        longtext comment
        bool arrived_on_time
        bool price_as_agreed
        bool is_visible
        datetime created_at
    }
    Complaint {
        bigint id PK
        bigint booking_id FK
        bigint raised_by_id FK
        varchar complaint_type
        longtext description
        varchar status
        longtext admin_notes
        bigint resolved_by_id FK
        datetime resolved_at
        bool is_demo
        datetime created_at
        datetime updated_at
    }
    TrustScoreHistory {
        bigint id PK
        bigint worker_id FK
        decimal score
        decimal completion
        decimal punctuality
        decimal feedback
        decimal complaint
        decimal cancellation
        decimal pricing
        int jobs_considered
        varchar confidence
        json evidence
        varchar trigger
        datetime created_at
    }
```

### 1.2 Report figure

The ER diagram of the project report (Figure 3.7) is reproduced below. It is a simplified view: it omits
some attributes, including the copied `customer_id` and `worker_id` columns of `Review` (Section 5.2) and
`resolved_by_id` of `Complaint`. Where the two diagrams differ, the Mermaid diagram above and the tables
below, which follow the code, are authoritative.

![ServiSure ER diagram (report Figure 3.7)](er_diagram.png)

---

## 2. Table definitions

Conventions used in the tables:

- Table names are those generated by Django: `<app label>_<model name in lower case>`.
- Types are the MySQL column types that Django 5.2 generates: `BigAutoField` → `bigint AUTO_INCREMENT`,
  `ForeignKey`/`OneToOneField` to a `bigint` key → `bigint`, `CharField(n)` → `varchar(n)`,
  `TextField` → `longtext`, `DecimalField(m, d)` → `numeric(m,d)` (stored by MySQL as `DECIMAL(m,d)`),
  `BooleanField` → `bool` (stored as `tinyint(1)`), `DateTimeField` → `datetime(6)`,
  `PositiveSmallIntegerField` → `smallint UNSIGNED`, `PositiveIntegerField` → `integer UNSIGNED`,
  `JSONField` → `json`, `FileField`/`ImageField` → `varchar(100)` (relative file path),
  `EmailField` → `varchar(254)`, `SlugField(n)` → `varchar(n)`.
- All columns are `NOT NULL` unless marked **NULL**. "Blank allowed" means the application accepts an
  empty string; the column is still `NOT NULL`.
- Every foreign-key column has an index (created by Django). Choice lists are enforced by Django
  validation, not by the database.
- `auto_now_add` columns are set on insert, `auto_now` columns on every save.

### 2.1 `accounts_user` – User

Custom user model (`AUTH_USER_MODEL = "accounts.User"`) derived from `AbstractUser` without the
`username` field; the e-mail address is the login name (`USERNAME_FIELD = "email"`).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | Surrogate key |
| `password` | varchar(128) | | Salted password hash (Django hasher format) |
| `last_login` | datetime(6) | NULL | Time of last login |
| `is_superuser` | bool | default 0 | Has all permissions |
| `is_staff` | bool | default 0 | May use the admin site; ServiSure treats staff users as administrators |
| `is_active` | bool | default 1 | Deactivated accounts cannot log in and are hidden from search |
| `date_joined` | datetime(6) | default now | Registration time |
| `email` | varchar(254) | UNIQUE | Login name, stored in lower case |
| `first_name` | varchar(150) | required | First name |
| `last_name` | varchar(150) | blank allowed | Last name |
| `phone` | varchar(15) | blank allowed; validated `^[6-9]\d{9}$` | Indian mobile number without +91 |
| `locality_id` | bigint | NULL, FK → `services_servicearea.id` ON DELETE SET NULL | Default locality for recommendations |

Django also creates the link tables `accounts_user_groups` and `accounts_user_user_permissions` for the
standard `groups` and `user_permissions` many-to-many fields inherited from `AbstractUser`.

### 2.2 `accounts_userrole` – UserRole

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `user_id` | bigint | FK → `accounts_user.id` ON DELETE CASCADE | Account |
| `role` | varchar(10) | choices `customer`, `worker`, `admin` | Role held |
| `created_at` | datetime(6) | auto_now_add | When the role was added |

Constraint: `uq_user_role` UNIQUE (`user_id`, `role`) – a role can be held only once per account.

### 2.3 `accounts_notification` – Notification

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `user_id` | bigint | FK → `accounts_user.id` ON DELETE CASCADE | Recipient |
| `message` | varchar(255) | | Notification text |
| `link` | varchar(200) | blank allowed | Local path opened by the notification |
| `is_read` | bool | default 0 | Read flag |
| `created_at` | datetime(6) | auto_now_add | Creation time |

Index: `idx_notif_user_read` (`user_id`, `is_read`) – unread count shown on every page.

### 2.4 `services_servicecategory` – ServiceCategory

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `name` | varchar(60) | UNIQUE | e.g. Plumbing |
| `slug` | varchar(60) | UNIQUE | URL-friendly name used in search links, e.g. `plumbing` |
| `icon` | varchar(40) | default `tools` | Bootstrap Icons name |
| `description` | varchar(200) | blank allowed | Short description |
| `display_order` | smallint UNSIGNED | default 0 | Sort order |
| `is_active` | bool | default 1 | Inactive categories are hidden |
| `created_at` | datetime(6) | auto_now_add | |

### 2.5 `services_servicearea` – ServiceArea

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `name` | varchar(80) | UNIQUE | Locality, e.g. Alpha 1 |
| `zone` | varchar(60) | INDEX | Group of neighbouring localities used for "nearby" matching, e.g. Alpha–Beta |
| `city` | varchar(60) | default `Greater Noida` | City |
| `pincode` | varchar(6) | blank allowed | PIN code |
| `is_active` | bool | default 1 | Inactive localities are hidden |

### 2.6 `workers_workerprofile` – WorkerProfile

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `user_id` | bigint | UNIQUE, FK → `accounts_user.id` ON DELETE CASCADE | One profile per account (one-to-one) |
| `headline` | varchar(120) | blank allowed | Short professional title; required to be listed |
| `bio` | longtext | blank allowed | Professional description |
| `experience_years` | smallint UNSIGNED | default 0; validated ≤ 60 | Years of experience |
| `photo` | varchar(100) | NULL | Path of the profile photo in public storage (`photos/%Y/%m/`); JPG/JPEG/PNG/WEBP, ≤ 2 MB |
| `id_document` | varchar(100) | NULL | Path of the verification document in **private** storage (`verification/%Y/%m/`); PDF/JPG/JPEG/PNG, ≤ 5 MB |
| `base_price` | numeric(8,2) | default 0; CHECK ≥ 0 | Indicative starting price in INR |
| `is_available` | bool | default 1 | Accepting new booking requests |
| `working_days` | varchar(20) | default `0,1,2,3,4,5` | Weekday numbers (Monday = 0), comma-separated |
| `verification_status` | varchar(12) | INDEX; choices `unverified`, `pending`, `verified`, `rejected`; default `unverified` | Verification state |
| `verification_note` | varchar(255) | blank allowed | Administrator's note on rejection |
| `verification_requested_at` | datetime(6) | NULL | When verification was requested |
| `trust_score` | numeric(5,1) | NULL; CHECK NULL or 0–100; INDEX | **Cached** current Trust Score; NULL = Not Enough Data Yet |
| `trust_confidence` | varchar(6) | choices `none`, `low`, `medium`, `high`; default `none` | **Cached** confidence level |
| `completed_jobs` | integer UNSIGNED | default 0 | **Cached** number of completed bookings |
| `avg_rating` | numeric(3,2) | default 0 | **Cached** plain average of visible ratings |
| `review_count` | integer UNSIGNED | default 0 | **Cached** number of visible booking-linked reviews |
| `is_demo` | bool | default 0 | Fictional record created by `seed_demo` |
| `created_at` | datetime(6) | auto_now_add | |
| `updated_at` | datetime(6) | auto_now | |

The many-to-many relations `categories` (through `WorkerService`) and `areas` (through
`WorkerServiceArea`) do not create columns.

Constraints: `ck_worker_base_price_nonneg` CHECK (`base_price` >= 0); `ck_worker_trust_range` CHECK
(`trust_score` IS NULL OR (`trust_score` >= 0 AND `trust_score` <= 100)).
Indexes: `idx_worker_trust` (`trust_score`); index on `verification_status`.

### 2.7 `workers_workerservice` – WorkerService (junction)

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `worker_id` | bigint | FK → `workers_workerprofile.id` ON DELETE CASCADE | Provider |
| `category_id` | bigint | FK → `services_servicecategory.id` ON DELETE PROTECT | Service offered |
| `price` | numeric(8,2) | CHECK ≥ 0 | Indicative price for this service |
| `price_unit` | varchar(6) | choices `visit`, `hour`, `job`; default `visit` | Unit of the price |

Constraints: `uq_worker_category` UNIQUE (`worker_id`, `category_id`); `ck_workerservice_price_nonneg`
CHECK (`price` >= 0).

### 2.8 `workers_workerservicearea` – WorkerServiceArea (junction)

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `worker_id` | bigint | FK → `workers_workerprofile.id` ON DELETE CASCADE | Provider |
| `area_id` | bigint | FK → `services_servicearea.id` ON DELETE PROTECT | Locality served |

Constraint: `uq_worker_area` UNIQUE (`worker_id`, `area_id`).

### 2.9 `bookings_booking` – Booking

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | Shown to users as the reference `SS-00001` |
| `customer_id` | bigint | FK → `accounts_user.id` ON DELETE PROTECT | Customer who requested the booking |
| `worker_id` | bigint | FK → `workers_workerprofile.id` ON DELETE PROTECT | Provider |
| `category_id` | bigint | FK → `services_servicecategory.id` ON DELETE PROTECT | Service requested |
| `area_id` | bigint | FK → `services_servicearea.id` ON DELETE PROTECT | Locality of the job |
| `address` | varchar(255) | | Full address; shown to the provider only after acceptance |
| `description` | longtext | | Description of the work (at least 10 characters, form-validated) |
| `scheduled_at` | datetime(6) | | Requested date and time |
| `quoted_price` | numeric(8,2) | CHECK ≥ 0 | Provider's price for the service at booking time |
| `final_price` | numeric(8,2) | NULL; CHECK NULL or ≥ 0 | Price charged, entered on completion |
| `status` | varchar(12) | INDEX; choices `pending`, `accepted`, `rejected`, `in_progress`, `completed`, `cancelled`; default `pending` | Current state (changed only by the state machine) |
| `cancelled_by` | varchar(10) | blank allowed; choices `customer`, `worker` | Side that cancelled |
| `cancel_reason` | varchar(255) | blank allowed | Reason for rejection or cancellation |
| `is_demo` | bool | default 0 | Fictional record created by `seed_demo` |
| `created_at` | datetime(6) | auto_now_add | Request time |
| `updated_at` | datetime(6) | auto_now | |
| `accepted_at` | datetime(6) | NULL | Time of acceptance |
| `started_at` | datetime(6) | NULL | Time the job was started |
| `completed_at` | datetime(6) | NULL | Time of completion |
| `closed_at` | datetime(6) | NULL | Time of rejection or cancellation |

Constraints: `ck_booking_quoted_nonneg` CHECK (`quoted_price` >= 0); `ck_booking_final_nonneg` CHECK
(`final_price` IS NULL OR `final_price` >= 0).
Indexes: `idx_booking_worker_status` (`worker_id`, `status`); `idx_booking_customer_status`
(`customer_id`, `status`); index on `status`.

### 2.10 `bookings_bookingevent` – BookingEvent (audit log)

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `booking_id` | bigint | FK → `bookings_booking.id` ON DELETE CASCADE | Booking |
| `from_status` | varchar(12) | blank allowed (empty for creation) | Previous status |
| `to_status` | varchar(12) | | New status |
| `actor_id` | bigint | NULL, FK → `accounts_user.id` ON DELETE SET NULL | User who made the change |
| `note` | varchar(255) | blank allowed | Reason or remark |
| `created_at` | datetime(6) | auto_now_add | Time of the event |

One row is written for the creation and for every status change of a booking.

### 2.11 `reviews_review` – Review

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `booking_id` | bigint | UNIQUE, FK → `bookings_booking.id` ON DELETE CASCADE | Reviewed booking (one-to-one) |
| `customer_id` | bigint | FK → `accounts_user.id` ON DELETE CASCADE | Author (copied from the booking) |
| `worker_id` | bigint | FK → `workers_workerprofile.id` ON DELETE CASCADE | Reviewed provider (copied from the booking) |
| `rating` | smallint UNSIGNED | CHECK 1–5 | Star rating |
| `comment` | longtext | validated 10–1000 characters | Review text |
| `arrived_on_time` | bool | | Customer's answer to "Did the provider arrive on time?" |
| `price_as_agreed` | bool | | Customer's answer to "Was the final price as agreed?" |
| `is_visible` | bool | default 1 | Administrators can hide a review after moderation |
| `created_at` | datetime(6) | auto_now_add | |

Constraint: `ck_review_rating_range` CHECK (`rating` >= 1 AND `rating` <= 5); the UNIQUE `booking_id`
allows **one review per booking**.
Index: `idx_review_worker_visible` (`worker_id`, `is_visible`).

### 2.12 `complaints_complaint` – Complaint

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `booking_id` | bigint | FK → `bookings_booking.id` ON DELETE CASCADE | Booking complained about |
| `raised_by_id` | bigint | FK → `accounts_user.id` ON DELETE CASCADE | Customer who raised it |
| `complaint_type` | varchar(14) | choices `late_arrival`, `no_show`, `poor_quality`, `overcharging`, `behaviour`, `damage`, `other` | Type |
| `description` | longtext | validated ≥ 20 characters | Account of what happened |
| `status` | varchar(12) | INDEX; choices `open`, `under_review`, `upheld`, `dismissed`; default `open` | Workflow state |
| `admin_notes` | longtext | blank allowed | Administrator's notes |
| `resolved_by_id` | bigint | NULL, FK → `accounts_user.id` ON DELETE SET NULL | Administrator who resolved it |
| `resolved_at` | datetime(6) | NULL | Time of resolution (Upheld or Dismissed) |
| `is_demo` | bool | default 0 | Fictional record created by `seed_demo` |
| `created_at` | datetime(6) | auto_now_add | |
| `updated_at` | datetime(6) | auto_now | |

### 2.13 `trust_engine_trustscorehistory` – TrustScoreHistory

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint AUTO_INCREMENT | PK | |
| `worker_id` | bigint | FK → `workers_workerprofile.id` ON DELETE CASCADE | Provider |
| `score` | numeric(5,1) | NULL | Trust Score; NULL = Not Enough Data Yet |
| `completion`, `punctuality`, `feedback`, `complaint`, `cancellation`, `pricing` | numeric(5,1) | NULL each | The six components (0–100); NULL when not computable |
| `jobs_considered` | integer UNSIGNED | default 0 | Completed jobs used in the calculation |
| `confidence` | varchar(6) | default `none` | `none`, `low`, `medium` or `high` |
| `evidence` | json | default `{}` | Counts behind the components, used for explanations |
| `trigger` | varchar(10) | choices `booking`, `review`, `complaint`, `seed`, `manual`; default `manual` | What caused the recalculation |
| `created_at` | datetime(6) | auto_now_add | Time of calculation |

Index: `idx_trust_worker_created` (`worker_id`, `created_at`). One row is appended per recalculation.

On MySQL 8.0.16 or newer, Django additionally adds a column check `>= 0` to every `Positive…Field`
column (`display_order`, `experience_years`, `completed_jobs`, `review_count`, `rating`,
`jobs_considered`).

---

## 3. Relationships

| Relationship | Cardinality | Implemented by | On delete of parent |
|---|---|---|---|
| User – UserRole | 1 : N | `accounts_userrole.user_id` | CASCADE |
| User – Notification | 1 : N | `accounts_notification.user_id` | CASCADE |
| ServiceArea – User (default locality) | 1 : N, optional | `accounts_user.locality_id` (NULL) | SET NULL |
| User – WorkerProfile | 1 : 0..1 | `workers_workerprofile.user_id` (UNIQUE) | CASCADE |
| WorkerProfile – ServiceCategory | M : N | junction `workers_workerservice` | CASCADE from profile; PROTECT category |
| WorkerProfile – ServiceArea | M : N | junction `workers_workerservicearea` | CASCADE from profile; PROTECT area |
| User (customer) – Booking | 1 : N | `bookings_booking.customer_id` | PROTECT |
| WorkerProfile – Booking | 1 : N | `bookings_booking.worker_id` | PROTECT |
| ServiceCategory – Booking | 1 : N | `bookings_booking.category_id` | PROTECT |
| ServiceArea – Booking | 1 : N | `bookings_booking.area_id` | PROTECT |
| Booking – BookingEvent | 1 : N | `bookings_bookingevent.booking_id` | CASCADE |
| User (actor) – BookingEvent | 1 : N, optional | `bookings_bookingevent.actor_id` (NULL) | SET NULL |
| Booking – Review | 1 : 0..1 | `reviews_review.booking_id` (UNIQUE) | CASCADE |
| User (customer) – Review | 1 : N | `reviews_review.customer_id` | CASCADE |
| WorkerProfile – Review | 1 : N | `reviews_review.worker_id` | CASCADE |
| Booking – Complaint | 1 : N | `complaints_complaint.booking_id` | CASCADE |
| User (raised by) – Complaint | 1 : N | `complaints_complaint.raised_by_id` | CASCADE |
| User (resolved by) – Complaint | 1 : N, optional | `complaints_complaint.resolved_by_id` (NULL) | SET NULL |
| WorkerProfile – TrustScoreHistory | 1 : N | `trust_engine_trustscorehistory.worker_id` | CASCADE |

`PROTECT` on the booking foreign keys means that a user, provider profile, category or locality that is
referenced by a booking cannot be deleted; booking history is preserved. Accounts are deactivated instead
of deleted.

---

## 4. Indexes and constraints

### 4.1 Named constraints

| Name | Table | Definition | Purpose |
|---|---|---|---|
| `uq_user_role` | `accounts_userrole` | UNIQUE (`user_id`, `role`) | No duplicate role per account |
| `uq_worker_category` | `workers_workerservice` | UNIQUE (`worker_id`, `category_id`) | A provider lists a service once |
| `uq_worker_area` | `workers_workerservicearea` | UNIQUE (`worker_id`, `area_id`) | A provider lists a locality once |
| `ck_worker_base_price_nonneg` | `workers_workerprofile` | CHECK `base_price >= 0` | No negative prices |
| `ck_worker_trust_range` | `workers_workerprofile` | CHECK `trust_score IS NULL OR trust_score BETWEEN 0 AND 100` | Score within range |
| `ck_workerservice_price_nonneg` | `workers_workerservice` | CHECK `price >= 0` | No negative prices |
| `ck_booking_quoted_nonneg` | `bookings_booking` | CHECK `quoted_price >= 0` | No negative prices |
| `ck_booking_final_nonneg` | `bookings_booking` | CHECK `final_price IS NULL OR final_price >= 0` | No negative prices |
| `ck_review_rating_range` | `reviews_review` | CHECK `rating BETWEEN 1 AND 5` | Valid star rating |

### 4.2 Unique columns

`accounts_user.email`, `services_servicecategory.name`, `services_servicecategory.slug`,
`services_servicearea.name`, `workers_workerprofile.user_id` (one-to-one) and `reviews_review.booking_id`
(one-to-one: **one review per booking**; a simultaneous second submission fails on this key and is
reported to the user as "already reviewed").

### 4.3 Indexes

| Name | Table | Columns | Supports |
|---|---|---|---|
| `idx_notif_user_read` | `accounts_notification` | (`user_id`, `is_read`) | Unread notification count on every page |
| `idx_worker_trust` | `workers_workerprofile` | (`trust_score`) | Ordering and sorting by Trust Score |
| `idx_booking_worker_status` | `bookings_booking` | (`worker_id`, `status`) | Provider's request and job lists |
| `idx_booking_customer_status` | `bookings_booking` | (`customer_id`, `status`) | Customer's booking tabs |
| `idx_review_worker_visible` | `reviews_review` | (`worker_id`, `is_visible`) | Visible reviews of a provider |
| `idx_trust_worker_created` | `trust_engine_trustscorehistory` | (`worker_id`, `created_at`) | Score history charts and latest row |
| (auto-named) | `services_servicearea` | (`zone`) | "Nearby" search by zone |
| (auto-named) | `workers_workerprofile` | (`verification_status`) | Verification queue, "verified only" filter |
| (auto-named) | `bookings_booking` | (`status`) | Status counts on the dashboards |
| (auto-named) | `complaints_complaint` | (`status`) | Open complaint queue |
| (auto-named) | every foreign-key column | – | Joins and referential checks |

MySQL enforces CHECK constraints from version **8.0.16**; Django creates them only on servers that support
them. On every database the same rules are also enforced by model and form validators.

---

## 5. Normalisation

### 5.1 Normal forms

- **First normal form (1NF).** Every table has a primary key, and columns hold single values. Repeating
  groups are modelled as separate tables: roles (`UserRole`), services offered (`WorkerService`),
  localities served (`WorkerServiceArea`), status history (`BookingEvent`) and score history
  (`TrustScoreHistory`). Two documented exceptions are treated as single values by design:
  `WorkerProfile.working_days` stores a small fixed set of weekday numbers as one comma-separated string
  (never queried by individual day in SQL; interpreted by the model), and `TrustScoreHistory.evidence`
  is a JSON snapshot of the counts used for an explanation, kept only for display and audit.
- **Second normal form (2NF).** All tables use a single-column surrogate key (`id`), so no non-key column
  can depend on part of a composite key. Natural composite keys of the junction tables are enforced as
  unique constraints (`uq_worker_category`, `uq_worker_area`, `uq_user_role`), and their non-key columns
  (`price`, `price_unit`) depend on the whole pair (worker, category).
- **Third normal form (3NF).** Non-key columns describe only their own entity: locality data is held once
  in `ServiceArea` and referenced from users, bookings and providers; category data once in
  `ServiceCategory`; person data once in `User` and referenced from `WorkerProfile` (one-to-one) rather
  than repeated. The exceptions below are deliberate and controlled.

### 5.2 Controlled redundancy

| Redundant data | Source of truth | Why it is stored | How consistency is kept |
|---|---|---|---|
| `WorkerProfile.trust_score`, `trust_confidence`, `completed_jobs`, `avg_rating`, `review_count` | Bookings, reviews and complaints; latest `TrustScoreHistory` row | Search, sorting and listing of many providers without recalculating scores or aggregating per request | Written **only** by the trust engine (`apps/trust_engine/services.py::recalculate`) in the same transaction as the new history row, under a row lock. Recalculation is triggered after every relevant event (completion, worker cancellation, review, review moderation, complaint upheld or re-opened) and can be run manually with `recalculate_trust`. |
| `Review.customer_id`, `Review.worker_id` | `Booking.customer_id`, `Booking.worker_id` | Direct indexed access to a provider's visible reviews (`idx_review_worker_visible`) and a customer's written reviews without joining bookings | Set from the booking by `submit_review` (and by `seed_demo`), and bookings never change customer or provider. No database constraint ties the copies to the booking; to keep them consistent, reviews cannot be added in the Django admin site (only hidden or shown). |
| `Booking.quoted_price` | `WorkerService.price` (or `WorkerProfile.base_price`) | A historical snapshot: the price agreed at booking time must not change when the provider later edits prices; the Pricing component compares `final_price` with it | Copied once by `create_booking`; never updated afterwards. |
| Component values in `TrustScoreHistory` | Recomputable from the evidence | History charts and explanations exactly as they were at the time | Append-only; rows are never edited by the application. |

---

## 6. MySQL configuration

Database settings in `config/settings.py` when `DB_ENGINE=mysql`:

```python
"ENGINE": "django.db.backends.mysql",
"OPTIONS": {
    "charset": "utf8mb4",
    "init_command": ("SET sql_mode='STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
                     "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'"),
},
"TEST": {"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_unicode_ci"},
```

- **Character set `utf8mb4`.** The database is created with `CHARACTER SET utf8mb4 COLLATE
  utf8mb4_unicode_ci` and the connection uses `utf8mb4`, so any Unicode text (for example names written in
  Devanagari, or the ★ symbol used in review notifications) is stored correctly. The test database `test_servisure` is created with the
  same character set and collation.
- **Strict mode.** `STRICT_TRANS_TABLES` makes MySQL reject invalid or truncated values instead of silently
  adjusting them. The `init_command` also keeps MySQL 8's other safety modes (no zero dates, error on division by zero, no silent engine substitution).
- **InnoDB.** InnoDB is the default storage engine of MySQL 8.0/8.4 and is required for foreign keys,
  transactions and the row locks (`SELECT … FOR UPDATE`) used by the booking state machine, the
  complaint workflow and the trust engine. The settings do not override the engine, so the server default
  must remain InnoDB. It can be checked with
  `SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = 'servisure';`
- **Time zone.** `USE_TZ = True` and `TIME_ZONE = "Asia/Kolkata"`: datetimes are stored in UTC and shown in
  Indian Standard Time. The administrator dashboard groups bookings by month in Python, in local time,
  so it does not depend on MySQL's time zone tables being loaded.
- **Versions.** MySQL 8.0 or 8.4; 8.0.16 or newer for CHECK constraints.

### 6.1 Creating the database

```sql
CREATE DATABASE servisure CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'servisure'@'localhost' IDENTIFIED BY '...';
GRANT ALL PRIVILEGES ON servisure.* TO 'servisure'@'localhost';
GRANT ALL PRIVILEGES ON test_servisure.* TO 'servisure'@'localhost';   -- for the test runner
FLUSH PRIVILEGES;
```

---

## 7. Migrations

Each app with models has one initial migration (`0001_initial.py`, generated by Django 5.2.20). The
dependency order is: `services` → `accounts` (needs `ServiceArea` for `locality`) → `workers` →
`bookings` → `reviews`, `complaints`; `trust_engine` depends on `workers`.

```bash
python manage.py migrate                          # create or update all tables
python manage.py showmigrations                   # list applied migrations
python manage.py sqlmigrate bookings 0001         # show the SQL generated for MySQL
python manage.py makemigrations --check --dry-run # confirm that models and migrations agree
```

`sqlmigrate` connects to the configured database and prints the exact DDL (column types, constraint and
index names) for that server version.

---

## 8. File storage: public and private media

| Kind | Model field | Storage location | URL | Access |
|---|---|---|---|---|
| Profile photos | `WorkerProfile.photo` | `MEDIA_ROOT` = `media/public/photos/<year>/<month>/` | `/media/...` (served by Django only when `DEBUG=True`; by the web server in deployment) | Public |
| Verification documents | `WorkerProfile.id_document` | `PRIVATE_MEDIA_ROOT` = `media/private/verification/<year>/<month>/` via `PrivateStorage` | none (`base_url=None`) | Administrators only, streamed by `/workers/<id>/document/` (`admin_required`) |

The database stores only the relative file path (`varchar(100)`); the files themselves are on disk.
Uploads are validated for extension and size (photo ≤ 2 MB, document ≤ 5 MB). Request limits:
`FILE_UPLOAD_MAX_MEMORY_SIZE` = 2.5 MB (larger uploads are buffered to a temporary file) and
`DATA_UPLOAD_MAX_MEMORY_SIZE` = 5 MB for the non-file part of a request. `seed_demo` removes the files of
the demonstration providers before re-creating them. The contents of `media/public/` and `media/private/`
are excluded from version control by `.gitignore`.

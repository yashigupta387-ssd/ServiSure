# ServiSure — Testing Report

Every result in this report comes from a test run that was actually executed on the date below. Nothing is estimated or copied from a plan.

## 1. Test environment

| Item | Value |
|---|---|
| Date of run | 14 December 2026 |
| Operating system | Windows 11 Home (build 26300) |
| Python | 3.14.6 |
| Django | 5.2.20 LTS (Django REST Framework 3.16.1) |
| Database used for the run | SQLite, in memory (`DB_ENGINE=sqlite`); repeated on MySQL 8.0 in CI, see below |
| Coverage tool | coverage.py 7.18.0 |
| Command | `python manage.py test tests -v 2` |

**About MySQL.** No MySQL server was installed on the development machine, so the local run above and the manual checks used SQLite. The same suite was then run on a MySQL 8.0 server in GitHub Actions ([run 49348322934](https://github.com/SudhanshuChandra707/ServiSure/actions/runs/49348322934), 14 December 2026, Ubuntu, Python 3.14): migrations applied, **69 tests ran and all passed** (21.3 s), and `seed_demo` completed. The test database `test_servisure` was created by the MySQL `root` user of the CI service container. The workflow is `.github/workflows/tests.yml`; it also runs the suite on SQLite with Python 3.12 and 3.14 on every push.

## 2. Summary

| Measure | Result |
|---|---|
| Tests run | 69 |
| Passed | 69 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Run time | 18.7 s |
| Line coverage of `apps/` (migrations excluded) | 87% (2,446 statements, 313 not run) |

The 69 tests cover the 39 planned cases TC-01 to TC-39 from the project report, 12 variants of them (marked with a letter, such as TC-17b), 7 extra dashboard tests (TC-40 to TC-46), 8 extra Trust Score and seed tests (TC-EX-01 to TC-EX-08) and 3 security tests (TC-SEC-01 to TC-SEC-03).

## 3. Defects found and fixed

| # | Found by | Defect | Fix | Re-test |
|---|---|---|---|---|
| D-1 | TC-12 (first run: 58 of 59 passed) | A photo larger than 2 MB was accepted. The form shrank the photo to 600 × 600 px before the model's 2 MB check ran, so the check only ever saw the small copy. | `WorkerProfileForm.clean_photo` now checks the size of the original upload before resizing (`apps/workers/forms.py`). | TC-12 passes |
| D-2 | Manual browser test | The right-hand column of the booking page grew wider than its column and was cut off. | Grid stacks limited to their column width (`minmax(0, 1fr)`) in `static/css/servisure.css`. | Checked in browser: no element wider than the page |
| D-3 | Manual browser test | On a phone, the search filters filled the whole first screen. | Filters fold away on small screens behind a "Show filters" button (`templates/workers/search.html`). | Checked at 375 px width |
| D-4 | TC-EX-08 output | `seed_demo` printed its demo-account summary even when run quietly. | The summary is printed only at verbosity 1 or more. | TC-EX-08 passes |
| D-5 | Code review during documentation | Booking rules were enforced only by the form's dropdowns: the service accepted a locality the provider does not serve, a day the provider does not work, and a slot clashing with a confirmed job. | `slot_problems()` in `apps/bookings/services.py`, used by both the form and `create_booking`. | New TC-17b, TC-17c, TC-18b pass |
| D-6 | Code review during documentation | A user with an `admin` role row but no staff flag counted as an administrator in some checks but not others. | Administrator status is now the staff flag alone (`User.has_role`). | TC-07, TC-40 pass |
| D-7 | Code review during documentation | "Complaints only after acceptance" was checked in the view only, so the Django admin could bypass it; reviews could be added by hand in the Django admin. | Rule added to `Complaint.clean()`; adding reviews in the Django admin is disabled. | TC-36b passes |
| D-8 | Code review during documentation | On MySQL without time-zone tables (usual on Windows) the "bookings per month" chart would be empty, because database month truncation needs them. | Months are grouped in Python instead. MySQL `sql_mode` now keeps the other safe defaults besides strict mode. | TC-40 passes; not run on MySQL |

## 4. Results by test case

| Test ID | Module | Description and expected result | Result |
|---|---|---|---|
| TC-01 | accounts | Registering a new customer creates the account with the Customer role and opens the customer dashboard. | Pass |
| TC-02 | accounts | Registering with an email that already exists shows "already registered" and creates no account. | Pass |
| TC-03 | accounts | A weak password such as "12345" is rejected and no account is created. | Pass |
| TC-04 | accounts | Logging in with correct credentials redirects to home, which sends each role to its own dashboard. | Pass |
| TC-05 | accounts | A wrong password shows an error and the user is not logged in. | Pass |
| TC-06 | access | A customer adds the Worker role: same user id holds both roles, a WorkerProfile exists and the view can be switched. | Pass |
| TC-06b | access | Switching to a role the user does not hold is refused (404). | Pass |
| TC-07 | access | A customer requesting /worker/ receives 403 Forbidden. | Pass |
| TC-08 | access | An anonymous visitor requesting /bookings/ is redirected to the login page. | Pass |
| TC-09 | access | Opening another user's booking id returns 404 (no data leak). | Pass |
| TC-10 | workers | A worker saves a profile with 2 categories and 3 areas and is then listed in search for them. | Pass |
| TC-11 | workers | A non-image file named photo.jpg is rejected with a "valid image" error. | Pass |
| TC-12 | workers | A real image larger than 2 MB is rejected with a size error. | Pass |
| TC-12b | workers | A valid small photo is accepted and stored at most 600x600 pixels. | Pass |
| TC-13 | search | Searching plumbing in Alpha 1 returns only plumbers serving Alpha 1 or its zone. | Pass |
| TC-14 | search | sort=trust orders scored workers by descending Trust Score with Not-Enough-Data workers after them. | Pass |
| TC-15 | search | A search with no matching providers shows "No providers found". | Pass |
| TC-16 | bookings | Creating a booking stores it as Pending, notifies the worker and logs a BookingEvent. | Pass |
| TC-17 | bookings | A booking for a past date shows a form error and no booking is created. | Pass |
| TC-17b | bookings | A request for a day the provider does not work (Sunday) is refused with the working days listed. | Pass |
| TC-17c | bookings | A request within 90 minutes of the provider's confirmed job is refused; a later slot is accepted. | Pass |
| TC-18 | bookings | Booking a category the worker does not offer is rejected. | Pass |
| TC-18b | bookings | create_booking refuses a locality the provider does not serve, even if the form is bypassed. | Pass |
| TC-19 | bookings | The worker accepts: status Accepted, customer notified, address shown to the worker only after acceptance. | Pass |
| TC-20 | bookings | A customer POSTing "accept" on their own booking is refused and the booking is unchanged. | Pass |
| TC-21 | bookings | Moving a booking straight from Pending to Completed is refused with "not allowed". | Pass |
| TC-22 | bookings | Marking a job completed without a final price shows an error and it stays In Progress. | Pass |
| TC-23 | bookings | A customer cannot cancel an accepted booking 1 hour before the scheduled time. | Pass |
| TC-23b | bookings | The same cancellation more than 2 hours before the slot is allowed and notifies the worker. | Pass |
| TC-24 | reviews | Reviewing a completed booking saves the review and updates the worker's average, count and Trust Score. | Pass |
| TC-25 | reviews | A review of a booking that is still In Progress is refused. | Pass |
| TC-26 | reviews | A second review of the same booking is refused and only one review row exists. | Pass |
| TC-27 | reviews | A rating of 6 fails validation in the form and in the model. | Pass |
| TC-28 | trust_engine | A worker with 2 completed jobs has no score and shows "Not Enough Data Yet" with 2 of 3. | Pass |
| TC-28a | trust_engine | With 2 completed jobs the calculator returns no score (Not Enough Data Yet). | Pass |
| TC-29 | trust_engine | The report's worked example gives Trust Score 81.5 with medium confidence and the expected components. | Pass |
| TC-30 | trust_engine | 5 completed jobs and no reviews: feedback is None and the remaining weights sum to 1. | Pass |
| TC-31 | trust_engine | One open and one dismissed complaint leave the complaint component at 100. | Pass |
| TC-32 | trust_engine | Completing a booking creates a TrustScoreHistory row with trigger "booking". | Pass |
| TC-32b | trust_engine | A worker cancelling an accepted booking recalculates the score and lowers the cancellation component. | Pass |
| TC-33 | recommendations | Of two otherwise equal workers, the one in the selected locality ranks higher and its reason names the locality. | Pass |
| TC-34 | recommendations | With 6+ established workers ranked above a new eligible worker, the new worker takes position 6 with "New on ServiSure". | Pass |
| TC-34b | recommendations | A new worker outside the locality's zone is not promoted by fair discovery. | Pass |
| TC-35 | recommendations | Every recommendation carries a non-empty explanation in every context. | Pass |
| TC-36 | complaints | A customer files a complaint on an accepted booking: it is Open and visible to staff. | Pass |
| TC-36b | complaints | A complaint cannot be raised on a booking the provider never accepted. | Pass |
| TC-37 | complaints | An administrator upholds a complaint: the worker is notified and the Trust Score is recalculated. | Pass |
| TC-37b | complaints | A dismissed complaint cannot be moved straight to Upheld. | Pass |
| TC-38 | security | POSTing the booking form without a CSRF token is rejected with 403 and nothing is saved. | Pass |
| TC-38b | security | A status change POST without a CSRF token is rejected with 403. | Pass |
| TC-39 | acceptance | Customer finds a plumber in Alpha 1, books, the worker accepts/starts/completes, the customer reviews and the score updates. | Pass |
| TC-40 | dashboard | The administrator dashboard renders totals and charts for staff and returns 403 to a customer. | Pass |
| TC-41 | dashboard | An administrator approves a pending verification request; the worker becomes Verified and is notified. | Pass |
| TC-42 | dashboard | Resolving a complaint through the admin dashboard form marks it Upheld and records the administrator. | Pass |
| TC-43 | dashboard | Three completed bookings of the same customer-worker pair within 7 days raise a review-farming flag. | Pass |
| TC-44 | dashboard | High worker cancellation rate and repeated upheld complaints are flagged; a clean worker is not. | Pass |
| TC-45 | dashboard | Public pages and read-only JSON endpoints respond 200 and never expose private fields. | Pass |
| TC-46 | dashboard | The worker dashboard shows profile completion and the availability toggle switches the worker off. | Pass |
| TC-EX-01 | trust_engine | Exactly 3 completed jobs give a score with low confidence. | Pass |
| TC-EX-02 | trust_engine | Confidence is none below 3 jobs, low for 3-5, medium for 6-14 and high from 15. | Pass |
| TC-EX-03 | trust_engine | A worker who cancels far more accepted jobs than they complete gets cancellation 0 and a low score. | Pass |
| TC-EX-04 | trust_engine | Many upheld complaints floor the complaint component at 0, never negative. | Pass |
| TC-EX-05 | trust_engine | Price consistency is 1 within ±10%, falls linearly to 0 at 50% deviation and is None without a quote. | Pass |
| TC-EX-06 | trust_engine | The Bayesian average pulls a single 5-star review towards 3.5. | Pass |
| TC-EX-07 | trust_engine | Best and worst evidence keep the score within 0-100. | Pass |
| TC-EX-08 | acceptance | python manage.py seed_demo runs and creates listed demo workers with Trust Scores. | Pass |
| TC-SEC-01 | security | A worker's private verification document cannot be fetched by non-administrators. | Pass |
| TC-SEC-02 | security | The status change view does not redirect to an external "next" URL (no open redirect). | Pass |
| TC-SEC-03 | security | State-changing endpoints refuse GET requests (405). | Pass |

## 5. Coverage by module

Line coverage from `coverage run --source=apps manage.py test tests`, migrations excluded.

| Module | Coverage |
|---|---|
| `apps/accounts/admin.py` | 88% |
| `apps/accounts/context_processors.py` | 100% |
| `apps/accounts/decorators.py` | 100% |
| `apps/accounts/forms.py` | 94% |
| `apps/accounts/models.py` | 90% |
| `apps/accounts/notifications.py` | 90% |
| `apps/accounts/views.py` | 71% |
| `apps/bookings/admin.py` | 95% |
| `apps/bookings/forms.py` | 89% |
| `apps/bookings/models.py` | 91% |
| `apps/bookings/services.py` | 94% |
| `apps/bookings/transitions.py` | 95% |
| `apps/bookings/views.py` | 71% |
| `apps/complaints/admin.py` | 68% |
| `apps/complaints/forms.py` | 100% |
| `apps/complaints/models.py` | 93% |
| `apps/complaints/services.py` | 94% |
| `apps/complaints/views.py` | 85% |
| `apps/dashboard/api.py` | 93% |
| `apps/dashboard/flags.py` | 96% |
| `apps/dashboard/management/commands/seed_demo.py` | 94% |
| `apps/dashboard/templatetags/servisure.py` | 76% |
| `apps/dashboard/views.py` | 79% |
| `apps/recommendations/engine.py` | 97% |
| `apps/recommendations/explain.py` | 89% |
| `apps/reviews/admin.py` | 64% |
| `apps/reviews/forms.py` | 100% |
| `apps/reviews/models.py` | 95% |
| `apps/reviews/services.py` | 92% |
| `apps/reviews/views.py` | 69% |
| `apps/services/admin.py` | 100% |
| `apps/services/models.py` | 100% |
| `apps/services/views.py` | 100% |
| `apps/trust_engine/admin.py` | 90% |
| `apps/trust_engine/calculator.py` | 99% |
| `apps/trust_engine/management/commands/recalculate_trust.py` | 0% |
| `apps/trust_engine/models.py` | 93% |
| `apps/trust_engine/services.py` | 96% |
| `apps/workers/admin.py` | 67% |
| `apps/workers/forms.py` | 94% |
| `apps/workers/models.py` | 95% |
| `apps/workers/views.py` | 63% |
| **Total** | **87%** |

Lower figures are mostly Django-admin action code and error branches of views (for example a missing object, or a form posted with errors). `recalculate_trust` is a maintenance command that calls the same `recalculate()` function the tests exercise, but the command itself is not run by any test.

## 6. Manual acceptance test (browser)

The final acceptance scenario was also carried out by hand in a browser against the seeded demo database, on the development server (`python manage.py runserver`).

| Step | Action | Observed result |
|---|---|---|
| 1 | Log in as `customer1@servisure.demo` | Customer dashboard opens |
| 2 | Search Plumbing in Alpha 1, Greater Noida | 3 providers listed, each with a plain-language reason |
| 3 | View the result list | Ramesh Kumar first, Trust Score 93 |
| 4 | Open Ramesh Kumar's profile | Profile, reviews and booking form shown |
| 5 | View the Trust Score breakdown | Six components with weights and explanations |
| 6 | Send a booking request | Booking SS-00223 created as Pending |
| 7 | Log in as `worker1@servisure.demo` and accept | Status Accepted; customer's phone and address now visible to the worker |
| 8 | Start the job | Status In Progress |
| 9 | Complete with final price ₹380 (quote ₹350) | Status Completed; final price shown |
| 10 | Log back in as the customer and review (5 stars, on time, price as agreed) | "Your review has been published and the provider's Trust Score updated." |
| 11 | Trust Score recalculated | 93.0 → 93.7 (shown as 94); completed jobs 8 → 9; rating 4.1 (7 reviews) → 4.3 (8 reviews) |
| 12 | Updated score shown | On the public profile, in search results and on the worker's dashboard |

The administrator dashboard (totals, four charts, verification queue, complaints, activity flags) and a 375 px phone width were also checked.

The same journey is automated as TC-39. (The demo database was re-seeded after this walkthrough, so booking SS-00223 no longer exists there.)

## 7. How to repeat the tests

```bash
python manage.py test tests -v 2
coverage run --source=apps manage.py test tests
coverage report --omit="*/migrations/*"
```

Tests build their own data with `tests/factories.py` and never touch the demo database.

## 8. Known limitations of this testing

- MySQL was tested only in CI, on MySQL 8.0 (see section 1); MySQL 8.4 and the manual browser checks on MySQL were not done.
- No automated browser tests (Selenium or Playwright); pages were checked by hand.
- No load or performance testing.
- Only one browser engine (Chromium) was used for the manual checks.

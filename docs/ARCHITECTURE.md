# Architecture decisions

`STUDYMATE_SRS.md` is the source of truth. This file records decisions the SRS leaves open.

## Approved

- Users log in with a unique email. There is no username.
- The email must be verified before the first login.
- Django 5.2 LTS and MySQL 8.4.
- One administrator role, stored as `User.is_staff`.
- English and Hindi from the start. The user chooses, and the choice is saved in the profile.
- Each weekday has its own study start time, 18:00 by default.
- `LearningGoal.subject` is free text, so any subject is possible. Phase 3 adds an optional link to the shared `Subject` table.
- Profile pictures are private and served only by a view to their owner. Nginx must not serve the `media` folder publicly.

## Rules for every app

- Writes and business rules live in `services.py`. Views validate input, call a service and respond.
- Reads of private data go through `selectors.py` and always take the user. Another user's record returns 404.
- The user comes from the session, never from submitted data.
- Every private view and endpoint has a test with two users.
- Datetimes are stored in UTC and shown in the user's timezone.
- MySQL has no conditional unique constraints, so duplicates are prevented with plain unique keys.
- Apps depend on each other in one direction: accounts, syllabus, goals, then planner and learning_studio, then progress.

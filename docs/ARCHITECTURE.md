# Architecture decisions

`STUDYMATE_SRS.md` is the source of truth. This file records decisions the SRS leaves open.

## Approved

- Users log in with a unique email. There is no username.
- The email must be verified before the first login.
- Django 5.2 LTS and MySQL 8.4.
- One administrator role, stored as `User.is_staff`.
- English and Hindi from the start. The user chooses, and the choice is saved in the profile.
- Each weekday has its own study start time, 18:00 by default.
- `LearningGoal.subject` is free text, so any subject is possible. When it matches a shared `Subject`, the goal is linked to it.
- Applying a syllabus copies its topics into the goal. Learners change their copy; the shared syllabus stays the same.
- Exam syllabi share topics such as Percentage, so one lesson will serve several exams.
- Starter syllabi load unpublished. Exam and school lists cannot be published in bulk until an administrator marks them as checked.
- Sessions last at most 15 minutes, with a 5-minute break. Breaks do not count as study time.
- 15 minutes is a suggestion. The timer runs as long as the learner likes, and the minutes really studied count.
- Any topic can be repeated at any time, also after it is finished.
- A missed session stays as a record. A new time creates a new session, only after the learner agrees.
- A finished topic is revised after 2 and 7 days, for 15 minutes each, but not after the target date.
- The scheduling rules are plain Python in `planner/scheduler.py`, without Django.
- The generator never exceeds the daily limit. A manual change may, after a warning.
- A lesson counts as completed when all its checks are answered correctly, in any language. Opening it is not enough.
- The learner decides when a topic is done; finishing all lessons only suggests it.
- `progress.record_activity()` is the one place that logs finished activities. Its event key prevents double counting.
- AI-written syllabi are postponed. The Gemini API terms exclude services that people under 18 are likely to use.
- `SyllabusRequest` counts searches without a result. It stores no user.
- Profile pictures are private and served only by a view to their owner. Nginx must not serve the `media` folder publicly.

## Rules for every app

- Writes and business rules live in `services.py`. Views validate input, call a service and respond.
- Reads of private data go through `selectors.py` and always take the user. Another user's record returns 404.
- The user comes from the session, never from submitted data.
- Every private view and endpoint has a test with two users.
- Datetimes are stored in UTC and shown in the user's timezone.
- MySQL has no conditional unique constraints, so duplicates are prevented with plain unique keys.
- Apps depend on each other in one direction: accounts, syllabus, goals, then planner and learning_studio, then progress.

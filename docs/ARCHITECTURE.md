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
- A topic is finished automatically when all its lessons are done and one quiz reached 60 percent. The learner can also mark it, or open it again, at any time.
- Quiz scores are kept apart from progress. If the latest quiz of a topic is below 60 percent, the dashboard suggests revising it.
- The server measures the time for a quiz question. Reloading the page does not start it again.
- A flashcard that is known comes back after 1, 3, 7, 14 and 30 days; "need revision" brings it back the same day.
- `progress.record_activity()` is the one place that logs finished activities. Its event key prevents double counting.
- Code from a learner is never run. Exercises compare the answer with the stored one. Only the tests run code, and only our own from the library.
- The level in games counts different solved exercises, so repeating one exercise does not raise it.
- `UserNote` is never registered in the admin site, and its text form shows only ids. A test checks both.
- Reports name the content by kind and id and keep its title, so they stay readable when the content is deleted.
- `gamification` depends on `progress` and `accounts`. `planner` and `learning_studio` call it; `goals` only sends the signal `topic_completed`.
- `TopicProgress` and `GoalProgress` from the SRS are not tables: progress is worked out from topics and the activity log, so it can never disagree with them.
- Point keys use the shared topic, so adding the same topic again gives no new points. There is no ranking between learners.
- The progress page collects its numbers in `dashboard/progress.py`.
- Reminders run through one command, `send_reminders`, instead of Celery and Redis. It may run at any time and as often as you like: every event has a key and is announced once. If the load grows, a Celery task can call the same functions in `notifications/services.py`.
- The `Reminder` table from the SRS is not needed, because reminders follow from the timetable, the goals and the profile.
- Notifications store values, not text, so they appear in the language chosen now.
- One email holds all reminders of a run. Its link turns the emails off without a login.
- The admin dashboard shows only totals. It never shows what one learner did.
- Publishing a topic needs the version of the content that was read. If something changed in the meantime, nothing is published.
- `config/middleware.py` sends a content security policy. Scripts are allowed only from this site and from two exact packages on the CDN. Inline scripts are blocked, and a test looks for them.
- Private pages are sent with `no-store`, so nobody sees them with the back button on a shared computer.
- `tests/test_security.py` calls every address without a login. A new address fails this test until it asks for a login or is added to the list of public ones.
- The API allows 300 requests a minute for each user.
- `tests/test_speed.py` checks that lists need the same number of queries for more data.
- StudyMate is for people of 18 or older, because the Gemini API terms exclude services that younger people are likely to use. Registration asks for it, and school lists are not offered.
- `tutor` makes a course from one name. A published syllabus with that name comes first, then a saved AI course, then a new one.
- Only `tutor/ai.py` knows Gemini. Everything it returns passes the checks in `tutor/content.py` and is shown as escaped text.
- AI courses and notes are saved without the user and used for everybody. Questions and their answers are private, like `UserNote`.
- AI texts are always marked as unchecked. How often a topic was asked in past exams is never taken from the AI; it needs counted question papers.
- Opening a notes page changes nothing. The page itself then sends the form that asks for the notes.
- Finishing a topic marks today's session as done and makes the timetable again.
- `tutor` has pages but no API yet.
- `SyllabusRequest` counts searches without a result. It stores no user.
- Profile pictures are private and served only by a view to their owner. Nginx must not serve the `media` folder publicly.

## Rules for every app

- Writes and business rules live in `services.py`. Views validate input, call a service and respond.
- Reads of private data go through `selectors.py` and always take the user. Another user's record returns 404.
- The user comes from the session, never from submitted data.
- Every private view and endpoint has a test with two users.
- Datetimes are stored in UTC and shown in the user's timezone.
- MySQL has no conditional unique constraints, so duplicates are prevented with plain unique keys.
- Apps depend on each other in one direction: accounts, syllabus, goals, progress, gamification, planner, learning_studio, tutor, notifications, dashboard. Each one imports only from those before it.

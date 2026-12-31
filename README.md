# StudyMate

A personal learning and growth platform, built with Django, Django REST Framework, MySQL and Bootstrap 5.

- Requirements: [STUDYMATE_SRS.md](STUDYMATE_SRS.md)
- Architecture decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

**Status:** Phase 13 of 14, plus the AI teacher. A learner writes or says one name and gets the topics, notes, a timetable and reminders.

## Run it locally

You need Python 3.12 or newer, MySQL 8.4 and Git.

1. Create a virtual environment and install the packages.

   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements/dev.txt
   ```

   On Ubuntu, `mysqlclient` first needs `sudo apt install python3-dev default-libmysqlclient-dev build-essential pkg-config`.

2. Create the database. Run this in MySQL as an administrator, with your own password:

   ```sql
   CREATE DATABASE studymate CHARACTER SET utf8mb4;
   CREATE USER 'studymate'@'localhost' IDENTIFIED BY 'your-password';
   GRANT ALL PRIVILEGES ON studymate.* TO 'studymate'@'localhost';
   GRANT ALL PRIVILEGES ON test_studymate.* TO 'studymate'@'localhost';
   ```

   The second grant lets the tests create their own temporary database.

3. Load the MySQL timezone tables (see below).

4. Copy `.env.example` to `.env`, then set `DJANGO_SECRET_KEY` and `DB_PASSWORD`.

5. Create the tables and an administrator, then start the site.

   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```

On Windows, a double click on `start_studymate.bat` starts the site and the reminders.

Open <http://localhost:8000>. In development, emails such as the verification link are printed in the `runserver` terminal.

### MySQL timezone tables

Grouping by date in a user's timezone needs these tables. `migrate` warns with `studymate.W001` if they are missing.

- Linux and macOS: `mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root -p mysql`
- Windows: download the POSIX timezone SQL file from <https://dev.mysql.com/downloads/timezones.html> and load it into the `mysql` database.

### The AI teacher

1. Get a free key at <https://aistudio.google.com/apikey> and put it into `.env` as `GEMINI_API_KEY`.
2. Run `python manage.py check_ai`. If a model is no longer offered, the command lists those that are; set `GEMINI_MODELS` in `.env`, separated by commas.

Without a key everything else works. Courses and notes are saved and shared, so each one is asked for once per language. On the free tier Google may use the texts, so only the subject and the question are sent, never who asks. The API terms do not allow apps for people under 18, so an account needs a confirmation of the age.

Speaker and microphone are parts of the browser. In some browsers, speech is sent to the browser's maker to be recognised.

### Ready syllabi

```bash
python manage.py load_starter_syllabus             # adds them unpublished
python manage.py load_starter_syllabus --publish   # local development only
```

The library has 162 syllabi in seven categories, stored as text files in `syllabus/library/` and in `syllabus/starter.py`.

Learners see only published syllabi. Exam and school lists are marked **Needs check**: compare each one with the official notification or textbook in the admin site under **Syllabus templates**, then run **Mark selected syllabi as checked** and **Publish selected syllabi**. Publishing skips lists that are not checked. Running the command again adds only what is missing. **Syllabus requests** shows what people searched for and did not find.

### Lessons

```bash
python manage.py load_starter_lessons             # after load_starter_syllabus
python manage.py load_starter_lessons --publish   # local development only
```

The first course is Python for beginners, in English and Hindi: 10 lessons, 60 quiz questions, 40 flashcards and 50 exercises. Four SQL topics have 16 exercises. AI wrote them, so they load as drafts. In the menu under **Admin**, **Review content**, read a topic and publish it. New content goes into the text files in `learning_studio/library/` and its folders `practice` and `exercises`; each `__init__.py` explains the format.

## Test

```bash
python manage.py test --settings=config.settings.test
ruff check .
python manage.py makemigrations --check --dry-run
```

GitHub Actions runs the same checks on every pull request and on every push to `main`.

## Languages

The site is in English and Hindi. Visitors get their browser's language and can switch in the menu; a logged-in user's choice is saved in the profile.

After adding a text, add its Hindi version to `locale/hi/LC_MESSAGES/django.po` and run `python manage.py compilemessages` (this needs the GNU gettext tools). A test fails if a translation is missing.

## Settings

| Module | Used for |
| --- | --- |
| `config.settings.dev` | Local development (default for `manage.py`) |
| `config.settings.test` | Automated tests |
| `config.settings.prod` | Production (default for Gunicorn) |

All secrets come from environment variables or `.env`. Production also needs `python manage.py createcachetable` once, because login limits are stored in the database cache.

## Auth API

All paths start with `/api/v1/auth/`. Login uses the session cookie. Every POST needs an `X-CSRFToken` header; get the token from `csrf/`, and get a new one after logging in.

| Method | Path | Body |
| --- | --- | --- |
| GET | `csrf/` | |
| POST | `register/` | `email`, `password`, `first_name`, `last_name` (optional) |
| POST | `verify-email/` | `uid`, `token` |
| POST | `resend-verification/` | `email` |
| POST | `login/` | `email`, `password` |
| POST | `logout/` | |
| GET | `me/` | |
| GET, PATCH | `profile/` | Any of `first_name`, `last_name`, `language`, `timezone`, `level`, `daily_minutes`, `reminder_time`, `study_days` |
| POST | `password-reset/` | `email` |
| POST | `password-reset/confirm/` | `uid`, `token`, `new_password` |

## Goals API

All paths start with `/api/v1/goals/` and need a login.

| Method | Path | Body |
| --- | --- | --- |
| GET | `?status=active` (filter optional) | |
| POST | | `title`, `subject`, `start_date`, `target_date`; optional `description`, `level`, `daily_minutes`, `planning_mode`, `template` (adds the topics of a syllabus) |
| GET, PATCH, DELETE | `<id>/` | For PATCH, any of the fields above |
| POST | `<id>/status/` | `action`: `pause`, `resume`, `complete` or `reopen` |
| POST | `<id>/syllabus/` | `template` |
| GET, POST | `<id>/topics/` | `title`; optional `description`, `estimated_minutes`, `priority` (1 to 3), `prerequisites` (topic ids) |
| GET, PATCH, DELETE | `<id>/topics/<topic>/` | For PATCH, any of the fields above |
| POST | `<id>/topics/<topic>/status/` | `status`: `pending`, `in_progress` or `completed` |
| POST | `<id>/topics/<topic>/move/` | `direction`: `up` or `down` |

`GET /api/v1/syllabus/templates/?q=python&category=coding` lists the published syllabi that match. Both filters are optional.

## Timetable API

All paths start with `/api/v1/timetable/` and need a login. Dates and times you send are in the user's timezone; answers use UTC offsets.

| Method | Path | Body |
| --- | --- | --- |
| GET | `?first=2027-01-04&days=7` (both optional) | |
| POST | `generate/` | |
| POST | `sessions/` | `topic`, `date`, `start_time`, `minutes` |
| GET, PUT, DELETE | `sessions/<id>/` | For PUT, `date`, `start_time`, `minutes` |
| POST | `sessions/<id>/start/` | Starts the timer |
| POST | `sessions/<id>/done/` | `done`: true or false; optional `minutes` really studied |
| POST | `study-now/` | `topic`: starts an extra session at once |
| GET | `missed/` | Missed sessions with a suggested new time |
| POST | `missed/accept-all/` | |
| POST | `missed/<id>/accept/` | `start`: the suggested time |
| POST | `missed/<id>/reschedule/` | `date`, `start_time`, `minutes` |
| POST | `missed/<id>/reject/` | |

## Lessons API

| Method | Path | Body |
| --- | --- | --- |
| GET | `/api/v1/learn/<goal>/<topic>/` | |
| GET, POST | `/api/v1/learn/<goal>/<topic>/<slug>/` | For POST, `answers`: `{"<section id>": <option index>}` |
| GET, POST | `/api/v1/learn/<goal>/<topic>/quiz/` | For POST: `level`, `is_timed` |
| GET, POST | `/api/v1/learn/<goal>/<topic>/quiz/<id>/` | For POST: `question`, `option` |
| GET, POST | `/api/v1/learn/<goal>/<topic>/cards/` | For POST: `card`, `is_known` |
| GET, POST | `/api/v1/learn/<goal>/<topic>/games/` | For POST: `game` |
| GET, POST | `/api/v1/learn/<goal>/<topic>/games/<id>/` | For POST: `submission` and `text`, `choices` or `line` |
| GET | `/api/v1/learn/<goal>/<topic>/practice/` | |
| POST | `/api/v1/learn/<goal>/<topic>/practice/<slug>/` | `text`, `choices` or `line` |
| GET, POST | `/api/v1/learn/notes/` | For GET: `?q=`. For POST: `title`, `body`, `topic` |
| GET, PATCH, DELETE | `/api/v1/learn/notes/<id>/` | Any of `title`, `body`, `topic` |
| POST | `/api/v1/learn/notes/<id>/revision/` | `days`: 0, 1, 7 or 30 |
| POST | `/api/v1/learn/reports/` | `kind`, `object_id`, `reason`, `message` |
| GET | `/api/v1/progress/` | |
| GET | `/api/v1/manage/` (administrators only) | |
| GET | `/api/v1/notifications/` | |
| POST | `/api/v1/notifications/read/` | `id`, or nothing for all |
| GET, PATCH | `/api/v1/notifications/preferences/` | A list of `kind`, `in_app`, `email` |

## Points, streaks and badges

| For | Points |
| --- | --- |
| Study session | 5 for every full 15 minutes, at most 40 a day |
| Lesson finished | 20 |
| Quiz passed, once for each topic | 30 |
| Flashcards, once a day for each topic | 5 |
| Exercise solved for the first time | 5 |
| Topic finished | 50 |

A daily streak counts days with any activity. Only a planned study day without activity ends it. Administrators change badges in the admin site under **Achievements**. The points are in `gamification/services.py`.

## Reminders

```bash
python manage.py send_reminders              # once, for cron every 5 minutes
python manage.py send_reminders --every 60   # keeps running, for local use
```

| Reminder | When |
| --- | --- |
| Daily study reminder | At the reminder time in the profile, on study days, if nothing was done yet |
| A session starts soon | 15 minutes before the first session of a block |
| Missed sessions | At 21:00, if a session was missed since the evening before |
| Revision | At the reminder time, or at 9:00: flashcards and notes that are due |
| A goal ends soon | 7, 3 and 1 days before the target date, and on the day |
| Quiz suggestions | At most once a week, for a topic with a difficult quiz |

All times are in the learner's timezone. Everyone chooses in the notification settings what they get in the app and by email. At first only the daily and the goal reminder come by email.

## Browser test

GitHub opens the pages in a real browser after every push: at the width of a phone and of a computer, in English and Hindi. It looks for script errors, pages that are too wide, and fields without a label. The pictures of all pages are on the page of the run under **Artifacts**.

To run it on your own computer:

```bash
pip install -r requirements/browser.txt
playwright install chromium
python manage.py test browser_tests --pattern "smoke*.py" --settings=config.settings.test
```

On Windows, first run `$env:DJANGO_ALLOW_ASYNC_UNSAFE = "true"` in PowerShell.

## Managing content

Administrators see **Admin** in the menu. The admin dashboard at `/manage/` shows totals and the open reports. Under **Review content**, open a topic, read everything in it, and publish it in one step.

Single items are changed in the admin site:

- **Syllabus:** categories, subjects, topics and syllabus templates.
- **Learning_Studio:** topic contents (lessons), quiz questions, flashcards and practice exercises. Review an item before you publish it.
- **Game settings:** switch a game off, or change the size and time of a round. Without a row, the defaults apply.
- **Content reports:** mistakes that learners reported. Open the content, correct or unpublish it, then close the report.

Do not copy text from paid books or courses. Write down where the content comes from in **Source**. Private notes are not in the admin site, on purpose.

## Known limitations

- Sessions are marked as missed when the user opens the dashboard or timetable, and by `send_reminders`.
- A timetable covers up to one year. For longer goals, make it again later.

- Ready syllabi cover the subjects in the starter library. For anything else, users add their own topics.
- Some messages that come from Django REST Framework or the admin site may stay in English.

- Emails for the account, such as the verification link, are sent during the request, so that they arrive at once. A slow mail server slows these pages.
- For the same reason, response time could hint whether an address has an account, although the answer is the same.
- Bootstrap loads from a CDN, so styling needs an internet connection.

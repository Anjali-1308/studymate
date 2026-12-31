# StudyMate

A personal learning and growth platform, built with Django, Django REST Framework, MySQL and Bootstrap 5.

- Requirements: [STUDYMATE_SRS.md](STUDYMATE_SRS.md)
- Architecture decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

**Status:** Phase 1 of 14 (project setup and authentication).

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

Open <http://localhost:8000>. In development, emails such as the verification link are printed in the `runserver` terminal.

### MySQL timezone tables

Grouping by date in a user's timezone needs these tables. `migrate` warns with `studymate.W001` if they are missing.

- Linux and macOS: `mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root -p mysql`
- Windows: download the POSIX timezone SQL file from <https://dev.mysql.com/downloads/timezones.html> and load it into the `mysql` database.

## Test

```bash
python manage.py test --settings=config.settings.test
ruff check .
python manage.py makemigrations --check --dry-run
```

GitHub Actions runs the same checks on every pull request and on every push to `main`.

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
| POST | `password-reset/` | `email` |
| POST | `password-reset/confirm/` | `uid`, `token`, `new_password` |

## Known limitations

- Emails are sent during the request until background tasks arrive in Phase 11, so a slow mail server slows the page.
- For the same reason, response time could hint whether an address has an account, although the answer is the same.
- Bootstrap loads from a CDN, so styling needs an internet connection.

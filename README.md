# Study Studio

Study app with account-based course storage and a database-backed authoring flow.

## What changed

- The app still runs as a small `server.py` service, but it now supports PostgreSQL through `STUDY_STUDIO_DATABASE_URL`.
- SQLite remains available as a local fallback through `STUDY_STUDIO_DB_PATH`.
- Built-in Benedict material still seeds from [data/library.json](/home/aemilia/PycharmProjects/study-thing/data/library.json).
- Non-technical users no longer need JSON files to add material: signed-in users can create courses directly in the web UI.

## Data model

The schema is still normalized into:

- `users`
- `sessions`
- `courses`
- `decks`
- `questions`

Built-in courses are shared rows. Authored courses are stored per user via `owner_user_id`.

## Local run

Install dependencies:

```bash
pip install .
```

Run:

```bash
python3 server.py
```

Then open:

```text
http://127.0.0.1:8000
```

By default, local runs use SQLite at `study_studio.sqlite3`.

## PostgreSQL run

Set a database URL before starting the server:

```bash
export STUDY_STUDIO_DATABASE_URL=postgresql://study_studio:study_studio@localhost:5432/study_studio
python3 server.py
```

If `STUDY_STUDIO_DATABASE_URL` is set, it takes precedence over `STUDY_STUDIO_DB_PATH`.

## Docker Compose

Start the app and PostgreSQL together:

```bash
docker compose up --build
```

The Compose setup now uses PostgreSQL by default.

## Authoring flow

1. Create an account or sign in.
2. Use the in-app course builder.
3. Enter course details, one deck, and as many questions as needed.
4. Save the course directly to your account.

Supported question types:

- Multiple choice: prompt, category, choices, correct option number, optional explanation
- Open response: prompt, category, model answer, optional hint and think prompt

## Notes

- The legacy `/api/import` JSON path still exists for compatibility, but the UI now pushes users toward the builder.
- For production, set `STUDY_STUDIO_SECURE_COOKIES=true` behind HTTPS.
- If you switch from SQLite to PostgreSQL, there is no automatic data migration in this repo yet.

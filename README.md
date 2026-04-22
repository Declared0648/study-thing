# Study Studio

Static study app with a local SQLite backend.

## What changed

- `server.py` serves the site and exposes a small JSON API backed by SQLite.
- `study_studio.sqlite3` is created automatically the first time the server starts.
- `data/library.json` contains the built-in seed content used to populate the database.
- Imported classes are now saved in SQLite instead of browser `localStorage`.
- Users can create accounts, sign in, and keep their imported courses scoped to their own account.

## Data model

The SQLite schema is normalized into:

- `users`
- `sessions`
- `courses`
- `decks`
- `questions`

Built-in Benedict material is inserted as seeded rows on first launch. Imported courses are stored as user-owned rows and can be cleared per user without deleting the seeded content.

## Start the app

Run:

```bash
python3 server.py
```

Then open:

```text
http://127.0.0.1:8000
```

## Run with Docker

Build the image:

```bash
docker build -t study-studio .
```

Run the container:

```bash
docker run --rm -p 8000:8000 -v study_studio_data:/app/runtime study-studio
```

Then open:

```text
http://127.0.0.1:8000
```

Notes:

- The SQLite file is stored at `/app/runtime/study_studio.sqlite3` inside the container.
- The named volume `study_studio_data` preserves users, sessions, and imported courses across container restarts.
- You can override the DB path, host, or port with `STUDY_STUDIO_DB_PATH`, `STUDY_STUDIO_HOST`, and `STUDY_STUDIO_PORT`.

## Run with Docker Compose

Start the app:

```bash
docker compose up --build
```

Run in the background:

```bash
docker compose up --build -d
```

Stop it:

```bash
docker compose down
```

The Compose setup uses the same persistent volume, `study_studio_data`, for the SQLite database.

## Import format

Use [question-library-template.json](/home/aemilia/projects/quiz_platform/question-library-template.json) as the starting format.

Each file should contain:

```json
{
  "courses": [
    {
      "id": "course-id",
      "title": "Course title",
      "subject": "Subject label",
      "description": "Optional summary",
      "decks": [
        {
          "id": "deck-id",
          "title": "Deck title",
          "description": "Optional summary",
          "mode": "mixed",
          "questions": []
        }
      ]
    }
  ]
}
```

Supported question types:

- Multiple choice: `type: "mc"`, `options`, `answerIndex`, optional `explanation`
- Open response: `type: "open"`, `answerText`, optional `hint`, optional `thinkPrompt`

## Notes

- The original Benedict HTML files are still in the project and were not removed.
- If you delete `study_studio.sqlite3`, the next server start will recreate it and re-seed the built-in material.
- Session state is cookie-based and stays local to this app on this machine.
- The Docker image does not bake in your local `study_studio.sqlite3`; it starts with a fresh database unless you mount a volume.

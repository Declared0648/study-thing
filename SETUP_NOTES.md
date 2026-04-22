# Study Studio Setup Notes

## What this project is

Study Studio is a small study web app with:

- reusable course and deck structure
- mixed multiple-choice and open-response questions
- SQLite-backed storage
- user accounts with cookie sessions
- Docker and Docker Compose support

## Main files

- [index.html](/home/aemilia/projects/quiz_platform/index.html): main UI shell
- [app.js](/home/aemilia/projects/quiz_platform/app.js): frontend app logic
- [styles.css](/home/aemilia/projects/quiz_platform/styles.css): styling
- [server.py](/home/aemilia/projects/quiz_platform/server.py): Python HTTP server and SQLite API
- [data/library.json](/home/aemilia/projects/quiz_platform/data/library.json): built-in seeded course data
- [question-library-template.json](/home/aemilia/projects/quiz_platform/question-library-template.json): import template for new classes
- [Dockerfile](/home/aemilia/projects/quiz_platform/Dockerfile): Docker image definition
- [compose.yaml](/home/aemilia/projects/quiz_platform/compose.yaml): Docker Compose setup

## Backend structure

SQLite tables:

- `users`
- `sessions`
- `courses`
- `decks`
- `questions`

Behavior:

- built-in Benedict material is seeded automatically
- imported courses belong to the signed-in user
- sessions are cookie-based
- passwords are hashed with PBKDF2

## Local run

```bash
python3 server.py
```

Open:

```text
http://127.0.0.1:8000
```

## Docker

Build:

```bash
docker build -t study-studio .
```

Run:

```bash
docker run --rm -p 8000:8000 -v study_studio_data:/app/runtime study-studio
```

The SQLite database in Docker lives at:

```text
/app/runtime/study_studio.sqlite3
```

## Docker Compose

Start:

```bash
docker compose up --build
```

Background:

```bash
docker compose up --build -d
```

Stop:

```bash
docker compose down
```

## GitHub setup

Initialize the repo locally:

```bash
git init
git add .
git commit -m "Initial Study Studio app"
git branch -M main
```

Add the GitHub remote:

```bash
git remote add origin https://github.com/Declared0648/study-thing.git
```

Push:

```bash
git push -u origin main
```

## GitHub errors that came up

### 1. Misspelled remote name

This failed:

```text
orgin
```

Correct remote name:

```text
origin
```

Fix:

```bash
git remote remove orgin
git remote add origin https://github.com/Declared0648/study-thing.git
```

### 2. GitHub rejected password auth

Error:

```text
Invalid username or token. Password authentication is not supported for Git operations.
```

Meaning:

- GitHub no longer allows account passwords for git push over HTTPS
- use a personal access token or SSH instead

### HTTPS with token

Keep remote as:

```bash
git remote set-url origin https://github.com/Declared0648/study-thing.git
```

Push:

```bash
git push -u origin main
```

When prompted:

- username: your GitHub username
- password: paste your GitHub personal access token

### SSH option

Generate key:

```bash
ssh-keygen -t ed25519 -C "your_email@example.com"
cat ~/.ssh/id_ed25519.pub
```

Then:

1. Add the public key to GitHub under `Settings > SSH and GPG keys`
2. Change remote:

```bash
git remote set-url origin git@github.com:Declared0648/study-thing.git
```

3. Test:

```bash
ssh -T git@github.com
```

4. Push:

```bash
git push -u origin main
```

## What to remember

- `.gitignore` excludes `study_studio.sqlite3`
- Docker/Compose persist app data in a volume
- guests can view shared built-in courses
- signed-in users can import and own their own courses

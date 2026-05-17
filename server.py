#!/usr/bin/env python3
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DATABASE_URL = os.environ.get("STUDY_STUDIO_DATABASE_URL", "").strip()
DB_PATH = Path(os.environ.get("STUDY_STUDIO_DB_PATH", ROOT / "study_studio.sqlite3"))
BUILTIN_LIBRARY_PATH = ROOT / "data" / "library.json"
SESSION_COOKIE = "study_studio_session"
SESSION_TTL_DAYS = 30
HOST = os.environ.get("STUDY_STUDIO_HOST", "127.0.0.1")
PORT = int(os.environ.get("STUDY_STUDIO_PORT", "8000"))
SECURE_COOKIES = os.environ.get("STUDY_STUDIO_SECURE_COOKIES", "").lower() in {"1", "true", "yes"}


def now_utc():
    return datetime.now(UTC)


def slugify(value, fallback):
    normalized = "".join(ch.lower() if ch.isalnum() else "-" for ch in str(value or ""))
    normalized = "-".join(part for part in normalized.split("-") if part)
    return normalized or fallback


def normalize_question(question, index):
    question_type = "mc" if question.get("type") == "mc" else "open"
    normalized = {
        "id": question.get("id") or f"question-{index + 1}",
        "category": question.get("category") or question.get("cat") or "general",
        "type": question_type,
        "prompt": question.get("prompt") or question.get("q") or f"Question {index + 1}",
        "hint": question.get("hint") or "",
        "thinkPrompt": question.get("thinkPrompt") or question.get("think") or "",
        "options": None,
        "answerIndex": None,
        "answerText": None,
        "explanation": "",
    }

    if question_type == "mc":
        options = question.get("options") or question.get("opts")
        answer_index = question.get("answerIndex")
        if answer_index is None:
            answer_index = question.get("ans")
        if not isinstance(options, list) or len(options) < 2:
            raise ValueError(f'Multiple-choice question "{normalized["prompt"]}" needs at least two options.')
        if not isinstance(answer_index, int) or answer_index < 0 or answer_index >= len(options):
            raise ValueError(f'Multiple-choice question "{normalized["prompt"]}" has an invalid answer index.')
        normalized["options"] = options
        normalized["answerIndex"] = answer_index
        normalized["explanation"] = question.get("explanation") or question.get("exp") or ""
    else:
        answer_text = question.get("answerText") or question.get("ans") or ""
        if not answer_text:
            raise ValueError(f'Open question "{normalized["prompt"]}" needs answerText.')
        normalized["answerText"] = answer_text

    return normalized


def normalize_deck(deck, index):
    raw_questions = deck.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise ValueError(f'Deck "{deck.get("title") or f"Deck {index + 1}"}" has no questions.')

    return {
        "id": deck.get("id") or slugify(deck.get("title"), f"deck-{index + 1}"),
        "title": deck.get("title") or f"Deck {index + 1}",
        "description": deck.get("description") or "",
        "mode": deck.get("mode") or "mixed",
        "questions": [normalize_question(question, question_index) for question_index, question in enumerate(raw_questions)],
    }


def normalize_course(course, index):
    raw_decks = course.get("decks")
    if not isinstance(raw_decks, list) or not raw_decks:
        raise ValueError(f'Course "{course.get("title") or f"Course {index + 1}"}" has no decks.')

    return {
        "id": course.get("id") or slugify(course.get("title"), f"course-{index + 1}"),
        "title": course.get("title") or f"Course {index + 1}",
        "subject": course.get("subject") or "General",
        "description": course.get("description") or "",
        "accent": course.get("accent") or "ember",
        "decks": [normalize_deck(deck, deck_index) for deck_index, deck in enumerate(raw_decks)],
    }


def normalize_library_payload(payload):
    raw_courses = payload if isinstance(payload, list) else payload.get("courses")
    if not isinstance(raw_courses, list) or not raw_courses:
        raise ValueError("JSON body must contain a non-empty courses array.")
    return [normalize_course(course, index) for index, course in enumerate(raw_courses)]


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}${derived.hex()}"


def verify_password(password, stored_value):
    try:
        salt_hex, digest_hex = stored_value.split("$", 1)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000)
    return hmac.compare_digest(candidate.hex(), digest_hex)


def hash_session_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Database:
    def __init__(self, database_url, sqlite_path):
        self.database_url = database_url
        self.sqlite_path = sqlite_path
        self.engine = "postgres" if database_url.startswith(("postgres://", "postgresql://")) else "sqlite"
        self._psycopg = None
        if self.engine == "postgres":
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as error:
                raise RuntimeError(
                    "PostgreSQL requested via STUDY_STUDIO_DATABASE_URL, but psycopg is not installed."
                ) from error
            self._psycopg = psycopg
            self._dict_row = dict_row

    def _adapt_sql(self, sql_text):
        return sql_text.replace("?", "%s") if self.engine == "postgres" else sql_text

    @contextmanager
    def connect(self):
        if self.engine == "sqlite":
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.sqlite_path)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
        else:
            connection = self._psycopg.connect(self.database_url, row_factory=self._dict_row)

        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def execute(self, connection, sql_text, params=()):
        return connection.execute(self._adapt_sql(sql_text), params)

    def fetchone(self, connection, sql_text, params=()):
        return self.execute(connection, sql_text, params).fetchone()

    def fetchall(self, connection, sql_text, params=()):
        return self.execute(connection, sql_text, params).fetchall()

    def script(self, connection, statements):
        if self.engine == "sqlite":
            connection.executescript(statements)
            return

        for statement in statements.split(";"):
            stripped = statement.strip()
            if stripped:
                connection.execute(stripped)

    def column_exists(self, connection, table_name, column_name):
        if self.engine == "sqlite":
            columns = self.fetchall(connection, f"PRAGMA table_info({table_name})")
            return any(column["name"] == column_name for column in columns)

        row = self.fetchone(
            connection,
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = ? AND column_name = ?
            """,
            (table_name, column_name),
        )
        return row is not None


DB = Database(DATABASE_URL, DB_PATH)


def initialize_database():
    with DB.connect() as connection:
        schema = """
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY,
          username TEXT NOT NULL UNIQUE,
          display_name TEXT NOT NULL,
          password_hash TEXT NOT NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY,
          user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          token_hash TEXT NOT NULL UNIQUE,
          created_at TEXT NOT NULL,
          expires_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS courses (
          id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          subject TEXT NOT NULL,
          description TEXT NOT NULL,
          accent TEXT NOT NULL,
          is_builtin BOOLEAN NOT NULL DEFAULT FALSE,
          owner_user_id TEXT REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS decks (
          id TEXT PRIMARY KEY,
          course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
          title TEXT NOT NULL,
          description TEXT NOT NULL,
          mode TEXT NOT NULL,
          sort_order INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questions (
          id TEXT PRIMARY KEY,
          deck_id TEXT NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
          category TEXT NOT NULL,
          type TEXT NOT NULL,
          prompt TEXT NOT NULL,
          hint TEXT NOT NULL,
          think_prompt TEXT NOT NULL,
          options_json TEXT,
          answer_index INTEGER,
          answer_text TEXT,
          explanation TEXT NOT NULL,
          sort_order INTEGER NOT NULL
        );
        """
        DB.script(connection, schema)

        if not DB.column_exists(connection, "courses", "owner_user_id"):
            DB.execute(connection, "ALTER TABLE courses ADD COLUMN owner_user_id TEXT REFERENCES users(id) ON DELETE CASCADE")
        if not DB.column_exists(connection, "courses", "is_builtin"):
            DB.execute(connection, "ALTER TABLE courses ADD COLUMN is_builtin BOOLEAN NOT NULL DEFAULT FALSE")

        DB.execute(connection, "DELETE FROM questions WHERE deck_id NOT IN (SELECT id FROM decks)")
        DB.execute(connection, "DELETE FROM decks WHERE course_id NOT IN (SELECT id FROM courses)")
        DB.execute(connection, "DELETE FROM sessions WHERE expires_at <= ?", (now_utc().isoformat(),))

        builtin_exists = DB.fetchone(connection, "SELECT COUNT(*) AS count FROM courses WHERE is_builtin = ?", (True,))["count"]
        if not builtin_exists:
            seed_builtin_courses(connection)


def seed_builtin_courses(connection):
    library = json.loads(BUILTIN_LIBRARY_PATH.read_text())
    courses = normalize_library_payload(library)
    insert_courses(connection, courses, is_builtin=True, owner_user_id=None)


def unique_id(connection, table_name, base_id):
    value = base_id
    suffix = 1
    while DB.fetchone(connection, f"SELECT 1 FROM {table_name} WHERE id = ?", (value,)):
        value = f"{base_id}-{suffix}"
        suffix += 1
    return value


def insert_courses(connection, courses, is_builtin, owner_user_id):
    inserted = []

    for course in courses:
        course_id = unique_id(connection, "courses", course["id"])
        DB.execute(
            connection,
            """
            INSERT INTO courses (id, title, subject, description, accent, is_builtin, owner_user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_id,
                course["title"],
                course["subject"],
                course["description"],
                course["accent"],
                is_builtin,
                owner_user_id,
            ),
        )

        for deck_index, deck in enumerate(course["decks"]):
            deck_id = unique_id(connection, "decks", deck["id"])
            DB.execute(
                connection,
                """
                INSERT INTO decks (id, course_id, title, description, mode, sort_order)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (deck_id, course_id, deck["title"], deck["description"], deck["mode"], deck_index),
            )

            for question_index, question in enumerate(deck["questions"]):
                question_id = unique_id(connection, "questions", question["id"])
                DB.execute(
                    connection,
                    """
                    INSERT INTO questions (
                      id, deck_id, category, type, prompt, hint, think_prompt,
                      options_json, answer_index, answer_text, explanation, sort_order
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        question_id,
                        deck_id,
                        question["category"],
                        question["type"],
                        question["prompt"],
                        question["hint"],
                        question["thinkPrompt"],
                        json.dumps(question["options"]) if question["options"] is not None else None,
                        question["answerIndex"],
                        question["answerText"],
                        question["explanation"],
                        question_index,
                    ),
                )

        inserted.append({"id": course_id, "title": course["title"]})

    return inserted


def fetch_library(current_user_id):
    with DB.connect() as connection:
        if current_user_id:
            course_rows = DB.fetchall(
                connection,
                """
                SELECT id, title, subject, description, accent, is_builtin, owner_user_id
                FROM courses
                WHERE is_builtin = ? OR owner_user_id IS NULL OR owner_user_id = ?
                ORDER BY is_builtin DESC, title ASC
                """,
                (True, current_user_id),
            )
        else:
            course_rows = DB.fetchall(
                connection,
                """
                SELECT id, title, subject, description, accent, is_builtin, owner_user_id
                FROM courses
                WHERE is_builtin = ? OR owner_user_id IS NULL
                ORDER BY is_builtin DESC, title ASC
                """,
                (True,),
            )

        courses = []
        for course_row in course_rows:
            deck_rows = DB.fetchall(
                connection,
                """
                SELECT id, title, description, mode
                FROM decks
                WHERE course_id = ?
                ORDER BY sort_order ASC
                """,
                (course_row["id"],),
            )

            decks = []
            for deck_row in deck_rows:
                question_rows = DB.fetchall(
                    connection,
                    """
                    SELECT id, category, type, prompt, hint, think_prompt, options_json,
                           answer_index, answer_text, explanation
                    FROM questions
                    WHERE deck_id = ?
                    ORDER BY sort_order ASC
                    """,
                    (deck_row["id"],),
                )

                questions = []
                for question_row in question_rows:
                    question = {
                        "id": question_row["id"],
                        "category": question_row["category"],
                        "type": question_row["type"],
                        "prompt": question_row["prompt"],
                        "hint": question_row["hint"],
                        "thinkPrompt": question_row["think_prompt"],
                    }
                    if question_row["type"] == "mc":
                        question["options"] = json.loads(question_row["options_json"] or "[]")
                        question["answerIndex"] = question_row["answer_index"]
                        question["explanation"] = question_row["explanation"]
                    else:
                        question["answerText"] = question_row["answer_text"]
                    questions.append(question)

                decks.append(
                    {
                        "id": deck_row["id"],
                        "title": deck_row["title"],
                        "description": deck_row["description"],
                        "mode": deck_row["mode"],
                        "questions": questions,
                    }
                )

            courses.append(
                {
                    "id": course_row["id"],
                    "title": course_row["title"],
                    "subject": course_row["subject"],
                    "description": course_row["description"],
                    "accent": course_row["accent"],
                    "isBuiltin": bool(course_row["is_builtin"]),
                    "isOwned": current_user_id is not None and course_row["owner_user_id"] == current_user_id,
                    "decks": decks,
                }
            )

        return {"courses": courses}


def create_user(username, password, display_name):
    cleaned_username = (username or "").strip().lower()
    cleaned_display_name = (display_name or "").strip() or cleaned_username
    if len(cleaned_username) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters.")

    user_id = f"user-{secrets.token_hex(8)}"
    with DB.connect() as connection:
        try:
            DB.execute(
                connection,
                """
                INSERT INTO users (id, username, display_name, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, cleaned_username, cleaned_display_name, hash_password(password), now_utc().isoformat()),
            )
        except Exception as error:
            if "unique" in str(error).lower():
                raise ValueError("That username is already taken.") from error
            raise

        return {
            "id": user_id,
            "username": cleaned_username,
            "displayName": cleaned_display_name,
        }


def authenticate_user(username, password):
    cleaned_username = (username or "").strip().lower()
    with DB.connect() as connection:
        row = DB.fetchone(
            connection,
            """
            SELECT id, username, display_name, password_hash
            FROM users
            WHERE username = ?
            """,
            (cleaned_username,),
        )

    if row is None or not verify_password(password or "", row["password_hash"]):
        raise ValueError("Invalid username or password.")

    return {
        "id": row["id"],
        "username": row["username"],
        "displayName": row["display_name"],
    }


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    session_id = f"session-{secrets.token_hex(8)}"
    created_at = now_utc()
    expires_at = created_at + timedelta(days=SESSION_TTL_DAYS)
    with DB.connect() as connection:
        DB.execute(
            connection,
            """
            INSERT INTO sessions (id, user_id, token_hash, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, user_id, hash_session_token(token), created_at.isoformat(), expires_at.isoformat()),
        )
    return token, expires_at


def delete_session_by_token(token):
    if not token:
        return
    with DB.connect() as connection:
        DB.execute(connection, "DELETE FROM sessions WHERE token_hash = ?", (hash_session_token(token),))


def create_course_for_user(current_user, payload):
    normalized_course = normalize_course(payload, 0)
    normalized_course["id"] = slugify(normalized_course["title"], "course")
    for deck_index, deck in enumerate(normalized_course["decks"]):
        deck["id"] = slugify(deck["title"], f"deck-{deck_index + 1}")
        for question_index, question in enumerate(deck["questions"]):
            question["id"] = slugify(question["prompt"][:48], f"question-{question_index + 1}")

    with DB.connect() as connection:
        inserted = insert_courses(connection, [normalized_course], is_builtin=False, owner_user_id=current_user["id"])

    return {"id": inserted[0]["id"], "title": inserted[0]["title"]}


def parse_cookie(header_value):
    if not header_value:
        return {}
    cookie = SimpleCookie()
    cookie.load(header_value)
    return {key: morsel.value for key, morsel in cookie.items()}


def get_current_user_from_request(headers):
    token = parse_cookie(headers.get("Cookie")).get(SESSION_COOKIE)
    if not token:
        return None

    with DB.connect() as connection:
        row = DB.fetchone(
            connection,
            """
            SELECT users.id, users.username, users.display_name, sessions.expires_at
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = ?
            """,
            (hash_session_token(token),),
        )

        if row is None:
            return None

        if row["expires_at"] <= now_utc().isoformat():
            DB.execute(connection, "DELETE FROM sessions WHERE token_hash = ?", (hash_session_token(token),))
            return None

        return {
            "id": row["id"],
            "username": row["username"],
            "displayName": row["display_name"],
        }


class StudyStudioHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        current_user = get_current_user_from_request(self.headers)

        if parsed.path == "/api/session":
            self.send_json({"user": current_user})
            return

        if parsed.path == "/api/library":
            self.send_json(fetch_library(current_user["id"] if current_user else None))
            return

        self.serve_static(parsed.path)

    def do_POST(self):
        parsed = urlparse(self.path)
        current_user = get_current_user_from_request(self.headers)

        if parsed.path == "/api/signup":
            self.handle_signup()
            return

        if parsed.path == "/api/login":
            self.handle_login()
            return

        if parsed.path == "/api/logout":
            self.handle_logout()
            return

        if parsed.path == "/api/import":
            if current_user is None:
                self.send_json({"error": "Sign in to import courses."}, status=HTTPStatus.UNAUTHORIZED)
                return
            self.handle_import(current_user)
            return

        if parsed.path == "/api/courses":
            if current_user is None:
                self.send_json({"error": "Sign in to create courses."}, status=HTTPStatus.UNAUTHORIZED)
                return
            self.handle_create_course(current_user)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_DELETE(self):
        parsed = urlparse(self.path)
        current_user = get_current_user_from_request(self.headers)

        if parsed.path == "/api/imported-courses":
            if current_user is None:
                self.send_json({"error": "Sign in to clear your authored courses."}, status=HTTPStatus.UNAUTHORIZED)
                return
            with DB.connect() as connection:
                DB.execute(connection, "DELETE FROM courses WHERE is_builtin = ? AND owner_user_id = ?", (False, current_user["id"]))
            self.send_json({"ok": True})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def handle_signup(self):
        try:
            payload = self.read_json_body()
            user = create_user(payload.get("username"), payload.get("password"), payload.get("displayName"))
            token, expires_at = create_session(user["id"])
            self.send_json({"user": user}, cookies=[self.make_session_cookie(token, expires_at)])
        except ValueError as error:
            self.send_json({"error": str(error)}, status=HTTPStatus.BAD_REQUEST)
        except json.JSONDecodeError:
            self.send_json({"error": "Request body must be valid JSON."}, status=HTTPStatus.BAD_REQUEST)

    def handle_login(self):
        try:
            payload = self.read_json_body()
            user = authenticate_user(payload.get("username"), payload.get("password"))
            token, expires_at = create_session(user["id"])
            self.send_json({"user": user}, cookies=[self.make_session_cookie(token, expires_at)])
        except ValueError as error:
            self.send_json({"error": str(error)}, status=HTTPStatus.UNAUTHORIZED)
        except json.JSONDecodeError:
            self.send_json({"error": "Request body must be valid JSON."}, status=HTTPStatus.BAD_REQUEST)

    def handle_logout(self):
        token = parse_cookie(self.headers.get("Cookie")).get(SESSION_COOKIE)
        delete_session_by_token(token)
        self.send_json({"ok": True}, cookies=[self.clear_session_cookie()])

    def handle_import(self, current_user):
        try:
            payload = self.read_json_body()
            courses = normalize_library_payload(payload)
            with DB.connect() as connection:
                insert_courses(connection, courses, is_builtin=False, owner_user_id=current_user["id"])
            self.send_json({"ok": True, "importedCourses": len(courses)})
        except ValueError as error:
            self.send_json({"error": str(error)}, status=HTTPStatus.BAD_REQUEST)
        except json.JSONDecodeError:
            self.send_json({"error": "Request body must be valid JSON."}, status=HTTPStatus.BAD_REQUEST)

    def handle_create_course(self, current_user):
        try:
            payload = self.read_json_body()
            course = create_course_for_user(current_user, payload)
            self.send_json({"ok": True, "course": course}, status=HTTPStatus.CREATED)
        except ValueError as error:
            self.send_json({"error": str(error)}, status=HTTPStatus.BAD_REQUEST)
        except json.JSONDecodeError:
            self.send_json({"error": "Request body must be valid JSON."}, status=HTTPStatus.BAD_REQUEST)

    def read_json_body(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length).decode("utf-8")
        return json.loads(raw or "{}")

    def make_session_cookie(self, token, expires_at):
        expires = expires_at.strftime("%a, %d %b %Y %H:%M:%S GMT")
        secure = "; Secure" if SECURE_COOKIES else ""
        return f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Expires={expires}{secure}"

    def clear_session_cookie(self):
        secure = "; Secure" if SECURE_COOKIES else ""
        return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0{secure}"

    def serve_static(self, raw_path):
        path = raw_path or "/"
        if path == "/":
            path = "/index.html"

        relative_path = path.lstrip("/")
        file_path = (ROOT / relative_path).resolve()
        try:
            file_path.relative_to(ROOT)
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        content_type, _ = mimetypes.guess_type(str(file_path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(file_path.read_bytes())

    def send_json(self, payload, status=HTTPStatus.OK, cookies=None):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format_string, *args):
        return


def main():
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), StudyStudioHandler)
    db_target = DATABASE_URL or str(DB_PATH)
    print(f"Study Studio server running at http://{HOST}:{PORT} using {db_target}")
    server.serve_forever()


if __name__ == "__main__":
    main()

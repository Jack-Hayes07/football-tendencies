"""
database.py - Data tier for Football Tendencies.

Everything that talks to SQLite lives in this file. Each function opens a
connection, runs one parameterized query, and closes the connection. Keeping
the SQL in one place makes it easy to explain and easy to test.

Security note: every query uses "?" placeholders. Values are passed separately
so user input can never change the structure of the SQL (prevents SQL injection).
"""

import os
import sqlite3

# Path to the database file. Tests replace this with a temporary file.
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "football_tendencies.db")


def get_connection():
    """Open a connection with foreign keys enabled and rows that act like dictionaries."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row            # lets us use row["opponent"] instead of row[1]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite does not enforce foreign keys unless asked
    return conn


def init_db():
    """Create the tables if they do not exist yet. Called every time the app starts."""
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS games (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            opponent    TEXT    NOT NULL,
            game_date   TEXT    NOT NULL,
            location    TEXT    NOT NULL,
            home_away   TEXT    NOT NULL CHECK (home_away IN ('Home', 'Away')),
            created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS plays (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id         INTEGER NOT NULL,
            quarter         TEXT    NOT NULL,
            down            INTEGER NOT NULL CHECK (down BETWEEN 1 AND 4),
            distance        INTEGER NOT NULL,
            yard_line       INTEGER NOT NULL,
            field_boundary  TEXT,
            formation       TEXT,
            motion          TEXT,
            play_name       TEXT,
            band_number     TEXT,
            play_type       TEXT    NOT NULL CHECK (play_type IN ('Run', 'Pass')),
            yards           INTEGER NOT NULL,
            rushers         INTEGER,
            completed       INTEGER,            -- 1 = complete, 0 = incomplete, NULL for runs
            touchdown       INTEGER NOT NULL DEFAULT 0,
            turnover        INTEGER NOT NULL DEFAULT 0,
            exclude_yards   INTEGER NOT NULL DEFAULT 0,
            clip_number     TEXT,
            created_at      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            -- Deleting a game automatically deletes its plays
            FOREIGN KEY (game_id) REFERENCES games (id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------- games (CRUD)

def create_game(opponent, game_date, location, home_away):
    """CREATE: insert a new game and return its id."""
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO games (opponent, game_date, location, home_away) VALUES (?, ?, ?, ?)",
        (opponent, game_date, location, home_away),
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return new_id


def get_all_games():
    """READ: every game, newest game date first, with a play count for each."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT games.*, COUNT(plays.id) AS play_count
        FROM games LEFT JOIN plays ON plays.game_id = games.id
        GROUP BY games.id
        ORDER BY games.game_date DESC, games.id DESC
        """
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_game(game_id):
    """READ: one game, or None if the id does not exist."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_game(game_id, opponent, game_date, location, home_away):
    """UPDATE: change a game's details."""
    conn = get_connection()
    conn.execute(
        "UPDATE games SET opponent = ?, game_date = ?, location = ?, home_away = ? WHERE id = ?",
        (opponent, game_date, location, home_away, game_id),
    )
    conn.commit()
    conn.close()


def delete_game(game_id):
    """DELETE: remove a game. ON DELETE CASCADE removes its plays too."""
    conn = get_connection()
    conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------- plays (CRUD)

PLAY_FIELDS = [
    "quarter", "down", "distance", "yard_line", "field_boundary", "formation",
    "motion", "play_name", "band_number", "play_type", "yards", "rushers",
    "completed", "touchdown", "turnover", "exclude_yards", "clip_number",
]


def create_play(game_id, play):
    """CREATE: insert a play. `play` is a dictionary of already validated values."""
    columns = ", ".join(["game_id"] + PLAY_FIELDS)
    placeholders = ", ".join(["?"] * (len(PLAY_FIELDS) + 1))
    values = [game_id] + [play[field] for field in PLAY_FIELDS]

    conn = get_connection()
    cursor = conn.execute(f"INSERT INTO plays ({columns}) VALUES ({placeholders})", values)
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return new_id


def get_plays(game_id=None):
    """READ: plays for one game (or every game when game_id is None), in the order recorded."""
    conn = get_connection()
    if game_id is None:
        rows = conn.execute("SELECT * FROM plays ORDER BY game_id, id").fetchall()
    else:
        rows = conn.execute("SELECT * FROM plays WHERE game_id = ? ORDER BY id", (game_id,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_recent_plays(game_id, limit=10):
    """READ: the most recently recorded plays for the live entry page."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM plays WHERE game_id = ? ORDER BY id DESC LIMIT ?", (game_id, limit)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_play(play_id):
    """READ: one play, or None if it does not exist."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM plays WHERE id = ?", (play_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_play(play_id, play):
    """UPDATE: overwrite a play's fields with new validated values."""
    assignments = ", ".join(f"{field} = ?" for field in PLAY_FIELDS)
    values = [play[field] for field in PLAY_FIELDS] + [play_id]

    conn = get_connection()
    conn.execute(f"UPDATE plays SET {assignments} WHERE id = ?", values)
    conn.commit()
    conn.close()


def delete_play(play_id):
    """DELETE: remove one play."""
    conn = get_connection()
    conn.execute("DELETE FROM plays WHERE id = ?", (play_id,))
    conn.commit()
    conn.close()


def get_distinct_values(column):
    """READ: every distinct non-empty value used in a text column (for dropdown options)."""
    # Column names cannot be parameterized, so only allow a fixed list of names.
    if column not in ("formation", "motion", "play_name"):
        raise ValueError("Unsupported column")
    conn = get_connection()
    rows = conn.execute(
        f"SELECT DISTINCT {column} FROM plays WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column}"
    ).fetchall()
    conn.close()
    return [row[0] for row in rows]

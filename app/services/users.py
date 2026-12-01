"""SQL for user accounts."""
from mysql.connector import IntegrityError

from ..errors import Conflict
from .common import DUPLICATE_ENTRY, cursor, duplicate_column, offset, transaction

PUBLIC = "id, email, username, role, created_at"
EDITABLE = {"email", "username", "password_hash", "role"}


def _fetch_one(db, sql, params):
    with cursor(db, dictionary=True) as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def get_by_id(db, user_id):
    return _fetch_one(db, f"SELECT {PUBLIC} FROM users WHERE id = %s", (user_id,))


def get_with_hash(db, user_id):
    return _fetch_one(db, f"SELECT {PUBLIC}, password_hash FROM users WHERE id = %s", (user_id,))


def get_by_email(db, email):
    return _fetch_one(db, f"SELECT {PUBLIC}, password_hash FROM users WHERE email = %s", (email,))


def _as_conflict(error):
    """Turn a duplicate-entry database error into a 409; anything else is returned unchanged."""
    if error.errno != DUPLICATE_ENTRY:
        return error
    column = duplicate_column(error) or "value"
    return Conflict(f"That {column} is already taken.", code="already_exists", details={column: "Already taken."})


def create(db, email, username, password_hash, role="user"):
    """Insert a user and return the new id. Raises Conflict if the email or username is taken."""
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute(
                "INSERT INTO users (email, username, password_hash, role) VALUES (%s, %s, %s, %s)",
                (email, username, password_hash, role),
            )
            return cur.lastrowid
    except IntegrityError as error:
        raise _as_conflict(error)


def list_users(db, page, per_page, role=None):
    where, params = ("WHERE role = %s", [role]) if role else ("", [])
    with cursor(db, dictionary=True) as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM users {where}", params)
        total = cur.fetchone()["n"]
        cur.execute(
            f"SELECT {PUBLIC} FROM users {where} ORDER BY id LIMIT %s OFFSET %s",
            (*params, per_page, offset(page, per_page)),
        )
        return cur.fetchall(), total


def update(db, user_id, changes):
    """Change some columns of one user. `changes` maps column name -> new value."""
    if not changes or set(changes) - EDITABLE:
        raise ValueError("changes must name one or more editable columns")
    assignments = ", ".join(f"{column} = %s" for column in changes)  # names come from EDITABLE
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute(f"UPDATE users SET {assignments} WHERE id = %s", (*changes.values(), user_id))
    except IntegrityError as error:
        raise _as_conflict(error)


def delete(db, user_id):
    """Delete a user. Their recipes, pantry and meal history go with them."""
    with transaction(db), cursor(db) as cur:
        cur.execute("DELETE FROM users WHERE id = %s", (user_id,))

"""SQL for the shared ingredient catalogue."""

from mysql.connector import IntegrityError

from ..errors import Conflict
from .common import DUPLICATE_ENTRY, ROW_IS_REFERENCED, cursor, escape_like, offset, transaction

EDITABLE = {"name", "unit"}


def list_ingredients(db, page, per_page, q=None):
    where, params = ("WHERE name LIKE %s", [f"%{escape_like(q)}%"]) if q else ("", [])
    with cursor(db, dictionary=True) as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM ingredients {where}", params)
        total = cur.fetchone()["n"]
        cur.execute(
            f"SELECT id, name, unit FROM ingredients {where} ORDER BY name LIMIT %s OFFSET %s",
            (*params, per_page, offset(page, per_page)),
        )
        return cur.fetchall(), total


def get_ingredient(db, ingredient_id):
    with cursor(db, dictionary=True) as cur:
        cur.execute("SELECT id, name, unit FROM ingredients WHERE id = %s", (ingredient_id,))
        return cur.fetchone()


def existing_ids(db, ids):
    """The subset of these ingredient ids that exist."""
    ids = list(ids)
    if not ids:
        return set()
    placeholders = ", ".join(["%s"] * len(ids))
    with cursor(db) as cur:
        cur.execute(f"SELECT id FROM ingredients WHERE id IN ({placeholders})", ids)
        return {row[0] for row in cur.fetchall()}


def _duplicate_name(error, name):
    if error.errno != DUPLICATE_ENTRY:
        return error
    return Conflict(f"An ingredient named '{name}' already exists.", code="already_exists", details={"name": "Already exists."})


def create_ingredient(db, name, unit):
    """Insert an ingredient and return its id. Raises Conflict if the name already exists."""
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute("INSERT INTO ingredients (name, unit) VALUES (%s, %s)", (name, unit))
            return cur.lastrowid
    except IntegrityError as error:
        raise _duplicate_name(error, name)


def update_ingredient(db, ingredient_id, changes):
    if not changes or set(changes) - EDITABLE:
        raise ValueError("changes must name one or more editable columns")
    assignments = ", ".join(f"{column} = %s" for column in changes)  # names come from EDITABLE
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute(f"UPDATE ingredients SET {assignments} WHERE id = %s", (*changes.values(), ingredient_id))
    except IntegrityError as error:
        raise _duplicate_name(error, changes.get("name", ""))


def delete_ingredient(db, ingredient_id):
    """Delete an ingredient. Raises Conflict if a recipe or pantry still uses it."""
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute("DELETE FROM ingredients WHERE id = %s", (ingredient_id,))
    except IntegrityError as error:
        if error.errno == ROW_IS_REFERENCED:
            raise Conflict(
                "This ingredient is used by a recipe or a pantry, so it can't be deleted.",
                code="ingredient_in_use",
            )
        raise

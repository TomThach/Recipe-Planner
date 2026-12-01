"""SQL for a user's pantry."""
from mysql.connector import IntegrityError

from ..errors import Conflict, ValidationError
from .common import DUPLICATE_ENTRY, PARENT_ROW_MISSING, cursor, offset, transaction


def list_items(db, user_id, page, per_page):
    with cursor(db, dictionary=True) as cur:
        cur.execute("SELECT COUNT(*) AS n FROM pantry_items WHERE user_id = %s", (user_id,))
        total = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT p.ingredient_id, i.name, i.unit, p.quantity
              FROM pantry_items p
              JOIN ingredients i ON i.id = p.ingredient_id
             WHERE p.user_id = %s
             ORDER BY i.name
             LIMIT %s OFFSET %s
            """,
            (user_id, per_page, offset(page, per_page)),
        )
        return cur.fetchall(), total


def get_item(db, user_id, ingredient_id):
    with cursor(db, dictionary=True) as cur:
        cur.execute(
            """
            SELECT p.ingredient_id, i.name, i.unit, p.quantity
              FROM pantry_items p
              JOIN ingredients i ON i.id = p.ingredient_id
             WHERE p.user_id = %s AND p.ingredient_id = %s
            """,
            (user_id, ingredient_id),
        )
        return cur.fetchone()


def add_item(db, user_id, ingredient_id, quantity):
    """Add an ingredient to the pantry. Raises Conflict if it is already there."""
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute(
                "INSERT INTO pantry_items (user_id, ingredient_id, quantity) VALUES (%s, %s, %s)",
                (user_id, ingredient_id, quantity),
            )
    except IntegrityError as error:
        if error.errno == DUPLICATE_ENTRY:
            raise Conflict(
                "That ingredient is already in your pantry. Use PUT to change its quantity.",
                code="already_exists",
            )
        if error.errno == PARENT_ROW_MISSING:
            raise ValidationError({"ingredient_id": f"Ingredient {ingredient_id} does not exist."})
        raise


def set_quantity(db, user_id, ingredient_id, quantity):
    with transaction(db), cursor(db) as cur:
        cur.execute(
            "UPDATE pantry_items SET quantity = %s WHERE user_id = %s AND ingredient_id = %s",
            (quantity, user_id, ingredient_id),
        )


def remove_item(db, user_id, ingredient_id):
    with transaction(db), cursor(db) as cur:
        cur.execute(
            "DELETE FROM pantry_items WHERE user_id = %s AND ingredient_id = %s",
            (user_id, ingredient_id),
        )

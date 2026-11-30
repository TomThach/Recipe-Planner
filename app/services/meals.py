"""Meal logging: subtract a recipe's ingredients from the pantry as one transaction."""
from .common import cursor, offset


def log_meal(db, user_id, recipe_id):
    """Log that `user_id` cooked `recipe_id`.

    Returns the new meal log's id when the meal was logged and the pantry was reduced, or None
    when the pantry doesn't hold enough of some ingredient (nothing is changed in that case; the
    route should answer 409). Check that the recipe exists and that the user may use it before
    calling: an unknown recipe_id raises a foreign-key error.

    Relies on autocommit being off (the connector's default), so everything below is one
    transaction.
    """
    cur = db.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT ingredient_id, quantity FROM recipe_ingredients "
            "WHERE recipe_id = %s ORDER BY ingredient_id",
            (recipe_id,),
        )
        for need in cur.fetchall():
            cur.execute(
                "UPDATE pantry_items SET quantity = quantity - %s "
                "WHERE user_id = %s AND ingredient_id = %s AND quantity >= %s",
                (need["quantity"], user_id, need["ingredient_id"], need["quantity"]),
            )
            if cur.rowcount == 0:
                db.rollback()  
                return None
        cur.execute(
            "INSERT INTO meal_logs (user_id, recipe_id) VALUES (%s, %s)",
            (user_id, recipe_id),
        )
        meal_log_id = cur.lastrowid
        db.commit()
        return meal_log_id
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()


_LOG_COLUMNS = """
    SELECT m.id, m.recipe_id, r.title AS recipe_title, m.logged_at
      FROM meal_logs m
      LEFT JOIN recipes r ON r.id = m.recipe_id
"""


def list_logs(db, user_id, page, per_page):
    """A user's meal history, newest first."""
    with cursor(db, dictionary=True) as cur:
        cur.execute("SELECT COUNT(*) AS n FROM meal_logs WHERE user_id = %s", (user_id,))
        total = cur.fetchone()["n"]
        cur.execute(
            _LOG_COLUMNS + " WHERE m.user_id = %s ORDER BY m.logged_at DESC, m.id DESC LIMIT %s OFFSET %s",
            (user_id, per_page, offset(page, per_page)),
        )
        return cur.fetchall(), total


def get_log(db, user_id, meal_log_id):
    """One of the user's own meal logs, or None."""
    with cursor(db, dictionary=True) as cur:
        cur.execute(_LOG_COLUMNS + " WHERE m.id = %s AND m.user_id = %s", (meal_log_id, user_id))
        return cur.fetchone()

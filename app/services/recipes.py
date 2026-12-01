"""SQL for recipes and their ingredient lines.

Who may see or change a recipe is decided by the API layer; these functions only run the queries.
"""
from mysql.connector import IntegrityError

from ..errors import ValidationError
from . import ingredients
from .common import PARENT_ROW_MISSING, cursor, escape_like, offset, transaction

EDITABLE = {"title", "instructions", "is_public"}


def list_recipes(db, viewer_id, *, page, per_page, q=None, mine=False):
    """Recipes the viewer may see (public ones plus their own), newest first."""
    # Only fixed SQL fragments are joined together here. Every value goes through a %s placeholder.
    conditions, params = ["(r.is_public = TRUE OR r.owner_id = %s)"], [viewer_id]
    if mine:
        conditions.append("r.owner_id = %s")
        params.append(viewer_id)
    if q:
        conditions.append("r.title LIKE %s")
        params.append(f"%{escape_like(q)}%")
    where = " AND ".join(conditions)
    with cursor(db, dictionary=True) as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM recipes r WHERE {where}", params)
        total = cur.fetchone()["n"]
        cur.execute(
            f"""
            SELECT r.id, r.title, r.is_public, r.owner_id, u.username AS owner_username, r.created_at,
                   (SELECT COUNT(*) FROM recipe_ingredients ri WHERE ri.recipe_id = r.id) AS ingredient_count
              FROM recipes r
              JOIN users u ON u.id = r.owner_id
             WHERE {where}
             ORDER BY r.id DESC
             LIMIT %s OFFSET %s
            """,
            (*params, per_page, offset(page, per_page)),
        )
        return cur.fetchall(), total


def get_recipe(db, recipe_id):
    """One recipe with its ingredient lines, or None."""
    with cursor(db, dictionary=True) as cur:
        cur.execute(
            """
            SELECT r.id, r.title, r.instructions, r.is_public, r.owner_id,
                   u.username AS owner_username, r.created_at
              FROM recipes r
              JOIN users u ON u.id = r.owner_id
             WHERE r.id = %s
            """,
            (recipe_id,),
        )
        recipe = cur.fetchone()
        if recipe is None:
            return None
        cur.execute(
            """
            SELECT ri.ingredient_id, i.name, i.unit, ri.quantity
              FROM recipe_ingredients ri
              JOIN ingredients i ON i.id = ri.ingredient_id
             WHERE ri.recipe_id = %s
             ORDER BY i.name
            """,
            (recipe_id,),
        )
        recipe["ingredients"] = cur.fetchall()
        return recipe


def visible_ids(db, viewer_id, ids):
    """Which of these recipe ids the viewer may see."""
    ids = list(ids)
    if not ids:
        return set()
    placeholders = ", ".join(["%s"] * len(ids))
    with cursor(db) as cur:
        cur.execute(
            f"SELECT id FROM recipes WHERE id IN ({placeholders}) AND (is_public = TRUE OR owner_id = %s)",
            (*ids, viewer_id),
        )
        return {row[0] for row in cur.fetchall()}


def _check_ingredients(db, lines):
    found = ingredients.existing_ids(db, [line["ingredient_id"] for line in lines])
    missing = {
        f"ingredients[{index}].ingredient_id": f"Ingredient {line['ingredient_id']} does not exist."
        for index, line in enumerate(lines)
        if line["ingredient_id"] not in found
    }
    if missing:
        raise ValidationError(missing)


def _insert_lines(cur, recipe_id, lines):
    cur.executemany(
        "INSERT INTO recipe_ingredients (recipe_id, ingredient_id, quantity) VALUES (%s, %s, %s)",
        [(recipe_id, line["ingredient_id"], line["quantity"]) for line in lines],
    )


def _ingredient_vanished(error):
    if error.errno == PARENT_ROW_MISSING:  # an ingredient was deleted a moment ago
        return ValidationError({"ingredients": "An ingredient no longer exists. Try again."})
    return error


def create_recipe(db, owner_id, title, instructions, is_public, lines):
    """Insert a recipe and its ingredient lines in one transaction. Returns the new id."""
    _check_ingredients(db, lines)
    try:
        with transaction(db), cursor(db) as cur:
            cur.execute(
                "INSERT INTO recipes (owner_id, title, instructions, is_public) VALUES (%s, %s, %s, %s)",
                (owner_id, title, instructions, is_public),
            )
            recipe_id = cur.lastrowid
            _insert_lines(cur, recipe_id, lines)
            return recipe_id
    except IntegrityError as error:
        raise _ingredient_vanished(error)


def update_recipe(db, recipe_id, changes, lines=None):
    """Change a recipe's columns and, when `lines` is given, replace its ingredient list.

    Both happen in one transaction, so a failed update never leaves half a recipe behind.
    """
    if set(changes) - EDITABLE:
        raise ValueError("changes names a column that can't be edited")
    if lines is not None:
        _check_ingredients(db, lines)
    try:
        with transaction(db), cursor(db) as cur:
            if changes:
                assignments = ", ".join(f"{column} = %s" for column in changes)  # names come from EDITABLE
                cur.execute(f"UPDATE recipes SET {assignments} WHERE id = %s", (*changes.values(), recipe_id))
            if lines is not None:
                cur.execute("DELETE FROM recipe_ingredients WHERE recipe_id = %s", (recipe_id,))
                _insert_lines(cur, recipe_id, lines)
    except IntegrityError as error:
        raise _ingredient_vanished(error)


def delete_recipe(db, recipe_id):
    """Delete a recipe. Its ingredient lines go too; meal logs keep their row with recipe_id NULL."""
    with transaction(db), cursor(db) as cur:
        cur.execute("DELETE FROM recipes WHERE id = %s", (recipe_id,))

"""Shopping list: what a user still has to buy to cook some recipes."""


def shopping_list(db, user_id, recipe_ids):
    """Return one row per ingredient the user is short of, for all the given recipes together.

    Each row has ingredient_id, name, unit, needed (summed over the recipes), on_hand (from the
    user's pantry) and to_buy. Ingredients the pantry already covers are left out. Quantities are
    Decimal values; Flask's jsonify turns them into strings. The caller decides which recipes the
    user may use.
    """
    if not recipe_ids:
        return []
    # Only "%s" placeholders are built into the SQL here, never the ids themselves.
    placeholders = ", ".join(["%s"] * len(recipe_ids))
    cur = db.cursor(dictionary=True)
    try:
        cur.execute(
            f"""
            SELECT i.id AS ingredient_id, i.name, i.unit,
                   SUM(ri.quantity)                           AS needed,
                   COALESCE(p.quantity, 0)                    AS on_hand,
                   SUM(ri.quantity) - COALESCE(p.quantity, 0) AS to_buy
              FROM recipe_ingredients ri
              JOIN ingredients i       ON i.id = ri.ingredient_id
              LEFT JOIN pantry_items p ON p.ingredient_id = i.id AND p.user_id = %s
             WHERE ri.recipe_id IN ({placeholders})
             GROUP BY i.id, i.name, i.unit, p.quantity
            HAVING to_buy > 0
             ORDER BY i.name
            """,
            (user_id, *recipe_ids),
        )
        return cur.fetchall()
    finally:
        cur.close()

"""/api/v1/shopping-list: what to buy to cook some recipes, given what is already in the pantry."""
from flask import Blueprint, g, jsonify

from app.api.validation import query_ids
from app.authentication import token_required
from app.database import get_db
from app.errors import NotFound
from app.services import recipes, shopping

shopping_bp = Blueprint("shopping", __name__)


# GET /shopping-list?recipe_ids=1,4,9
# A GET because it only reads: nothing is saved or changed.
@shopping_bp.get("")
@token_required
def shopping_list():
    recipe_ids = query_ids("recipe_ids")
    db = get_db()

    visible = recipes.visible_ids(db, g.user_id, recipe_ids)
    hidden = [recipe_id for recipe_id in recipe_ids if recipe_id not in visible]
    if hidden:
        raise NotFound(
            f"Recipe(s) not found: {', '.join(map(str, hidden))}.",
            details={"recipe_ids": hidden},
        )

    return jsonify(recipe_ids=recipe_ids, items=shopping.shopping_list(db, g.user_id, recipe_ids))

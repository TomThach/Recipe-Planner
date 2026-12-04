"""/api/v1/meals: log that you cooked a recipe (which uses up pantry ingredients), and see your history."""
from flask import Blueprint, g, jsonify

from app.api.validation import Body, page_response, pagination
from app.authentication import token_required
from app.database import get_db
from app.errors import Conflict, NotFound
from app.services import meals, recipes, shopping

meals_bp = Blueprint("meals", __name__)


# Body: {"recipe_id": 3}
# Subtracts every ingredient of the recipe from the pantry. If anything is short, nothing changes
# and the 409 response lists what is missing.
@meals_bp.post("")
@token_required
def log_meal():
    body = Body()
    recipe_id = body.id("recipe_id")
    body.check()

    db = get_db()
    if not recipes.visible_ids(db, g.user_id, [recipe_id]):
        raise NotFound(f"Recipe {recipe_id} not found.")

    meal_log_id = meals.log_meal(db, g.user_id, recipe_id)
    if meal_log_id is None:
        missing = shopping.shopping_list(db, g.user_id, [recipe_id])
        raise Conflict(
            "Your pantry doesn't have enough ingredients for this recipe.",
            code="not_enough_ingredients",
            details={"missing": missing},
        )
    return jsonify(meal=meals.get_log(db, g.user_id, meal_log_id)), 201


# Newest first.
@meals_bp.get("")
@token_required
def list_meals():
    page, per_page = pagination()
    items, total = meals.list_logs(get_db(), g.user_id, page, per_page)
    return page_response(items, total, page, per_page)


@meals_bp.get("/<int:meal_log_id>")
@token_required
def get_meal(meal_log_id):
    meal = meals.get_log(get_db(), g.user_id, meal_log_id)
    if meal is None:
        raise NotFound(f"Meal log {meal_log_id} not found.")
    return jsonify(meal=meal)

"""/api/v1/recipes

Who can do what:
- See a recipe: anyone if it is public; otherwise only its owner (and admins).
  A private recipe someone else owns answers 404, so its existence isn't revealed.
- Change or delete a recipe: its owner, or an admin.
"""
from flask import Blueprint, g, jsonify

from app.api.validation import Body, page_response, pagination, query_bool, query_text
from app.authentication import token_required
from app.database import get_db
from app.errors import Forbidden, NotFound
from app.services import recipes

recipes_bp = Blueprint("recipes", __name__)

INSTRUCTIONS_MAX = 10_000


def _out(recipe):
    # MySQL BOOLEAN columns come back as 0/1.
    recipe["is_public"] = bool(recipe["is_public"])
    return recipe


def _visible(db, recipe_id):
    recipe = recipes.get_recipe(db, recipe_id)
    if recipe is None or not (recipe["is_public"] or recipe["owner_id"] == g.user_id or g.role == "admin"):
        raise NotFound(f"Recipe {recipe_id} not found.")
    return recipe


def _editable(db, recipe_id):
    recipe = _visible(db, recipe_id)
    if recipe["owner_id"] != g.user_id and g.role != "admin":
        raise Forbidden("Only the recipe's owner can change it.", code="not_owner")
    return recipe


def _instructions(body):
    # Optional: null or "" means no instructions.
    if body.data.get("instructions") is None:
        return None
    return body.text("instructions", max_length=INSTRUCTIONS_MAX, allow_empty=True) or None


# GET /recipes?q=pasta&mine=true&page=1&per_page=20
# Public recipes plus the caller's own. mine=true shows only the caller's own.
@recipes_bp.get("")
@token_required
def list_recipes():
    page, per_page = pagination()
    items, total = recipes.list_recipes(
        get_db(), g.user_id, page=page, per_page=per_page, q=query_text("q"), mine=query_bool("mine")
    )
    return page_response([_out(r) for r in items], total, page, per_page)


@recipes_bp.get("/<int:recipe_id>")
@token_required
def get_recipe(recipe_id):
    return jsonify(recipe=_out(_visible(get_db(), recipe_id)))


# Body: {"title": "Pancakes", "instructions": "...", "is_public": true,
#        "ingredients": [{"ingredient_id": 1, "quantity": 200}, ...]}
@recipes_bp.post("")
@token_required
def create_recipe():
    body = Body()
    title = body.text("title", max_length=150)
    instructions = _instructions(body)
    is_public = body.boolean("is_public", required=False)
    lines = body.ingredient_lines("ingredients")
    body.check()

    db = get_db()
    # 400 if an ingredient id doesn't exist.
    recipe_id = recipes.create_recipe(db, g.user_id, title, instructions, bool(is_public), lines)
    return jsonify(recipe=_out(recipes.get_recipe(db, recipe_id))), 201


# Body: any of title, instructions, is_public, ingredients. Sending "ingredients" replaces the whole list.
@recipes_bp.patch("/<int:recipe_id>")
@token_required
def update_recipe(recipe_id):
    db = get_db()
    _editable(db, recipe_id)

    body = Body()
    body.require_any("title", "instructions", "is_public", "ingredients")
    changes = {}
    if "title" in body:
        changes["title"] = body.text("title", max_length=150)
    if "instructions" in body:
        changes["instructions"] = _instructions(body)
    if "is_public" in body:
        changes["is_public"] = body.boolean("is_public")
    lines = body.ingredient_lines("ingredients") if "ingredients" in body else None
    body.check()

    recipes.update_recipe(db, recipe_id, changes, lines)
    return jsonify(recipe=_out(recipes.get_recipe(db, recipe_id)))


# Meal logs that pointed at this recipe are kept, with recipe_id set to null.
@recipes_bp.delete("/<int:recipe_id>")
@token_required
def delete_recipe(recipe_id):
    db = get_db()
    _editable(db, recipe_id)
    recipes.delete_recipe(db, recipe_id)
    return "", 204

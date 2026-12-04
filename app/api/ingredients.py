"""/api/v1/ingredients: the shared ingredient catalogue. Anyone logged in can read it; only admins change it."""
from flask import Blueprint, jsonify

from app.api.validation import Body, page_response, pagination, query_text
from app.authentication import admin_required, token_required
from app.database import get_db
from app.errors import NotFound
from app.services import ingredients

ingredients_bp = Blueprint("ingredients", __name__)


def _find(db, ingredient_id):
    ingredient = ingredients.get_ingredient(db, ingredient_id)
    if ingredient is None:
        raise NotFound(f"Ingredient {ingredient_id} not found.")
    return ingredient


# GET /ingredients?q=flour&page=1&per_page=20
@ingredients_bp.get("")
@token_required
def list_ingredients():
    page, per_page = pagination()
    items, total = ingredients.list_ingredients(get_db(), page, per_page, q=query_text("q"))
    return page_response(items, total, page, per_page)


@ingredients_bp.get("/<int:ingredient_id>")
@token_required
def get_ingredient(ingredient_id):
    return jsonify(ingredient=_find(get_db(), ingredient_id))


# Body: {"name": "Flour", "unit": "g"}
@ingredients_bp.post("")
@admin_required
def create_ingredient():
    body = Body()
    name = body.text("name", max_length=100)
    unit = body.text("unit", max_length=20)
    body.check()

    db = get_db()
    ingredient_id = ingredients.create_ingredient(db, name, unit)  # 409 if the name exists
    return jsonify(ingredient=_find(db, ingredient_id)), 201


# Body: any of {"name": ..., "unit": ...}
@ingredients_bp.patch("/<int:ingredient_id>")
@admin_required
def update_ingredient(ingredient_id):
    db = get_db()
    _find(db, ingredient_id)

    body = Body()
    body.require_any("name", "unit")
    changes = {}
    if "name" in body:
        changes["name"] = body.text("name", max_length=100)
    if "unit" in body:
        changes["unit"] = body.text("unit", max_length=20)
    body.check()

    ingredients.update_ingredient(db, ingredient_id, changes)  # 409 if the new name exists
    return jsonify(ingredient=_find(db, ingredient_id))


@ingredients_bp.delete("/<int:ingredient_id>")
@admin_required
def delete_ingredient(ingredient_id):
    db = get_db()
    _find(db, ingredient_id)
    ingredients.delete_ingredient(db, ingredient_id)  # 409 if a recipe or pantry still uses it
    return "", 204

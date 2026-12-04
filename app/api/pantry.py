"""/api/v1/pantry: the logged-in user's own pantry. Items are addressed by ingredient id."""
from flask import Blueprint, g, jsonify

from app.api.validation import Body, page_response, pagination
from app.authentication import token_required
from app.database import get_db
from app.errors import NotFound
from app.services import pantry

pantry_bp = Blueprint("pantry", __name__)


def _find(db, ingredient_id):
    item = pantry.get_item(db, g.user_id, ingredient_id)
    if item is None:
        raise NotFound(f"Ingredient {ingredient_id} is not in your pantry.")
    return item


@pantry_bp.get("")
@token_required
def list_items():
    page, per_page = pagination()
    items, total = pantry.list_items(get_db(), g.user_id, page, per_page)
    return page_response(items, total, page, per_page)


@pantry_bp.get("/<int:ingredient_id>")
@token_required
def get_item(ingredient_id):
    return jsonify(item=_find(get_db(), ingredient_id))


# Body: {"ingredient_id": 1, "quantity": 500}
@pantry_bp.post("")
@token_required
def add_item():
    body = Body()
    ingredient_id = body.id("ingredient_id")
    quantity = body.quantity("quantity", allow_zero=True)
    body.check()

    db = get_db()
    # 409 if it's already in the pantry, 400 if the ingredient doesn't exist.
    pantry.add_item(db, g.user_id, ingredient_id, quantity)
    return jsonify(item=_find(db, ingredient_id)), 201


# Body: {"quantity": 750}. Sets the amount on hand (it does not add to it).
@pantry_bp.put("/<int:ingredient_id>")
@token_required
def set_quantity(ingredient_id):
    db = get_db()
    _find(db, ingredient_id)

    body = Body()
    quantity = body.quantity("quantity", allow_zero=True)
    body.check()

    pantry.set_quantity(db, g.user_id, ingredient_id, quantity)
    return jsonify(item=_find(db, ingredient_id))


@pantry_bp.delete("/<int:ingredient_id>")
@token_required
def remove_item(ingredient_id):
    db = get_db()
    _find(db, ingredient_id)
    pantry.remove_item(db, g.user_id, ingredient_id)
    return "", 204

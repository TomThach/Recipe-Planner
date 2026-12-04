"""/api/v1/users: account management for admins."""
from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash

from app.api.validation import Body, page_response, pagination
from app.authentication import admin_required
from app.database import get_db
from app.errors import Conflict, NotFound, ValidationError
from app.services import users

users_bp = Blueprint("users", __name__)

ROLES = ("user", "admin")


def _find(db, user_id):
    user = users.get_by_id(db, user_id)
    if user is None:
        raise NotFound(f"User {user_id} not found.")
    return user


# GET /users?role=admin&page=1&per_page=20
@users_bp.get("")
@admin_required
def list_users():
    page, per_page = pagination()
    role = request.args.get("role") or None
    if role is not None and role not in ROLES:
        raise ValidationError({"role": f"Must be one of: {', '.join(ROLES)}."})
    items, total = users.list_users(get_db(), page, per_page, role=role)
    return page_response(items, total, page, per_page)


@users_bp.get("/<int:user_id>")
@admin_required
def get_user(user_id):
    return jsonify(user=_find(get_db(), user_id))


# Body: any of email, username, password, role.
@users_bp.patch("/<int:user_id>")
@admin_required
def update_user(user_id):
    db = get_db()
    user = _find(db, user_id)

    body = Body()
    body.require_any("email", "username", "password", "role")
    changes = {}
    if "email" in body:
        changes["email"] = body.email()
    if "username" in body:
        changes["username"] = body.username()
    if "password" in body:
        password = body.password()
        changes["password_hash"] = generate_password_hash(password) if password else None
    if "role" in body:
        changes["role"] = body.choice("role", ROLES)
    body.check()

    # Stops an admin from locking themselves out by accident.
    if user_id == g.user_id and changes.get("role", user["role"]) != "admin":
        raise Conflict("You can't remove your own admin role.", code="own_admin_role")

    users.update(db, user_id, changes)  # 409 if the new email or username is taken
    return jsonify(user=_find(db, user_id))


# Deletes the user's recipes, pantry and meal history too.
@users_bp.delete("/<int:user_id>")
@admin_required
def delete_user(user_id):
    if user_id == g.user_id:
        raise Conflict("You can't delete your own account.", code="own_account")
    db = get_db()
    _find(db, user_id)
    users.delete(db, user_id)
    return "", 204

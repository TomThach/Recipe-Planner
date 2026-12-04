from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from app.api.validation import Body
from app.authentication import token_required
from app.database import create_token, get_db
from app.errors import NotFound, Unauthorized, ValidationError
from app.services import users

auth_bp = Blueprint("auth", __name__)

TOKEN_LIFETIME_SECONDS = 3600  # matches the 1 hour expiry set in create_token()


# Create a new account. New accounts are always regular users: the role is never taken from the request.
@auth_bp.post("/register")
def register():
    # Body collects every problem at once so the client can show them all together.
    body = Body()
    email = body.email()
    username = body.username()
    password = body.password()
    body.check()

    # Only the hash is stored, never the password itself.
    # users.create() raises a 409 Conflict if the email or username is already taken.
    db = get_db()
    user_id = users.create(db, email, username, generate_password_hash(password))
    return jsonify(user=users.get_by_id(db, user_id)), 201


# Check an email and password and hand back a token that lasts one hour.
@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    problems = {}
    if not email:
        problems["email"] = "Required."
    if not password:
        problems["password"] = "Required."
    if problems:
        raise ValidationError(problems)

    user = users.get_by_email(get_db(), email)
    # The same message for an unknown email and a wrong password,
    # so the response doesn't reveal which emails have accounts.
    if user is None or not check_password_hash(user.pop("password_hash"), password):
        raise Unauthorized("Invalid email or password.", code="invalid_credentials")

    return jsonify(
        token=create_token(user["id"], user["role"]),
        token_type="Bearer",
        expires_in=TOKEN_LIFETIME_SECONDS,
        user=user,
    )


# Who the token belongs to. Useful for a client to check that its token still works.
@auth_bp.get("/me")
@token_required
def me():
    user = users.get_by_id(get_db(), g.user_id)
    if user is None:  # the account was deleted after the token was issued
        raise NotFound("This account no longer exists.")
    return jsonify(user=user)

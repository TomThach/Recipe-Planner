from functools import wraps
from flask import request, g

from app.database import verify_token
from app.errors import Forbidden, Unauthorized

# This function wraps around a passed function and performs a token validity check each time the function is called
def token_required(f):
    @wraps(f)
    def authentication_check(*args, **kwargs):
        # Check if the token follows Bearer token format
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise Unauthorized("Authentication token required.", code="token_required")

        # Removes bearer from the header for the verify_token function
        token = auth_header.split(" ", 1)[1].strip()

        if not token:
            raise Unauthorized("Authentication token required.", code="token_required")

        # Calls the verify_token function from database.py to verify if the token is valid
        payload = verify_token(token)
        if payload is None:
            raise Unauthorized("Invalid or expired token.", code="invalid_token")

        # User's id and role are stored in temporary objects to be accessed by routes.
        # The id is an int so routes can compare it with owner_id / user_id columns from the database.
        g.user_id = int(payload["user_id"])
        g.role = payload["role"]
        return f(*args, **kwargs)

    return authentication_check

# This function checks if a user has a valid token and is assigned the "admin" role
def admin_required(f):
    @wraps(f)
    @token_required
    def authentication_check(*args, **kwargs):
        if g.role != "admin":
            raise Forbidden("Administrator access required.", code="admin_required")
        return f(*args, **kwargs)
    return authentication_check

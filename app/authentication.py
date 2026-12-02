from functools import wraps
from flask import jsonify, request, g

from app.database import verify_token

# This function wraps around a passed function and performs a token validity check each time the function is called
def token_required(f):
    @wraps(f)
    def authentication_check(*args, **kwargs):
        # Check if the token follows Bearer token format
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return jsonify({"error": "Authenication token required."}), 401

        # Removes bearer from the header for the verify_token function
        token = auth_header.split(" ", 1)[1].strip()

        if not token:
            return jsonify({"error": "Authenication token required."}), 401

        # Calls the verify_token function from database.py to verify if the token is valid
        payload = verify_token(token)
        if payload is None:
            return jsonify({"error": "Invalid or expired token."}), 401

        # User's id and role are stored in temporary objects to be accessed by routes
        g.user_id = payload["user_id"]
        g.role = payload["role"]
        return f(*args, **kwargs)
    
    return authentication_check
    
# This function checks if a user has a valid token and is assigned the "admin" role
def admin_required(f):
    @wraps(f)
    @token_required
    def authentication_check(*args, **kwargs):
        if g.role != "admin":
            return jsonify({"error": "Administrator access required."}), 403
        return f(*args, **kwargs)
    return authentication_check
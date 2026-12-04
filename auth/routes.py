from flask import Blueprint, jsonify, request

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/ping")
def ping():
    return jsonify(message="auth works")

@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not email or not username or not password:
        return jsonify({"error": "email, username and password are required."}), 400
    if "@" not in email:
        return jsonify({"error": "email must be a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "password must be at least 8 characters."}), 400

    return jsonify({"ok": True}), 200
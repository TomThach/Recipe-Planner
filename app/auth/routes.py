from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash

from app.database import get_db

auth_bp = Blueprint("auth", __name__)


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






@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"error": "email and password are required."}), 400

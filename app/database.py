import mysql.connector
import os
import jwt

from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
from flask import g

load_dotenv()
# Load and read the .env file to get user's login credentials.

# One connection per request: the first call opens it and stores it on `g`,
# later calls in the same request reuse it, and close_db() closes it when the request ends.
def get_db():
    if "db" not in g:
        g.db = mysql.connector.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME")
        )
    return g.db


# Registered with app.teardown_appcontext, so it runs after every request, even one that failed.
# Closing a connection rolls back anything that was not committed.
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# Create a token lasting for 60 minutes, tied to the user's id and role.
def create_token(user_id, role):
    payload = {
        "user_id": int(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    return jwt.encode(payload, os.getenv("JWT_SECRET"), algorithm="HS256")


# Verify the user's token, returning None if the token is invalid or has expired.
def verify_token(token):
    try:
        return jwt.decode(token, os.getenv("JWT_SECRET"), algorithms=["HS256"])
    except jwt.InvalidTokenError:
        return None
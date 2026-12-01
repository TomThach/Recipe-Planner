import mysql.connector
import os
import jwt

from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone

load_dotenv()
# Load and read the .env file to get user's login credentials.

def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )

# Create a token lasting for 60 minutes, tied to the user's id and role.
def create_token(user_id, role):
    payload = {"user_id": user_id, "role": role, "expires": datetime.now(timezone.utc) + timedelta(hours=1)}
    token = jwt.encode(payload, os.getenv("JWT_SECRET", algorithm = "HS256"))
    return token

# Verify the user's token, returning None if the token is invalid or has expired.
def verify_token(token):
    try:
        payload = jwt.decode(payload, os.getenv("JWT_SECRET", algorithm = "HS256"))
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
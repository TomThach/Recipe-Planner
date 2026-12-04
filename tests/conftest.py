"""Shared test setup.

Tests that use the `client` fixture run against a real MySQL database named TEST_DB_NAME
(default: recipe_planner_test), using DB_HOST / DB_USER / DB_PASSWORD from .env.
- The test database is created (from sql/schema.sql) when the first such test starts, and dropped at the end.
- Every table is emptied before each test, so tests never depend on each other.
- If MySQL can't be reached, those tests are skipped; the tests that don't need a database still run.
"""
import os
from types import SimpleNamespace

import mysql.connector
import pytest
from dotenv import load_dotenv

load_dotenv()

TEST_DB = os.getenv("TEST_DB_NAME", "recipe_planner_test")
if not TEST_DB.endswith("_test"):
    # This database is emptied before every test and dropped afterwards, so never point it at real data.
    raise pytest.UsageError(f"TEST_DB_NAME must end with '_test' (got '{TEST_DB}').")

os.environ["DB_NAME"] = TEST_DB  # the app reads DB_NAME on every connection, so it now uses the test database
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-used-anywhere-real-0123456789")

from app import create_app  # noqa: E402  (must come after DB_NAME is set)
from app.services import users  # noqa: E402
from app.database import get_db  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

TABLES = ["meal_logs", "pantry_items", "recipe_ingredients", "recipes", "ingredients", "users"]


def _connect(database=None):
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"), user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"), database=database
    )


@pytest.fixture(scope="session")
def database():
    """Create the test database for this run, and drop it when the run ends."""
    try:
        _connect().close()
    except mysql.connector.Error as error:
        pytest.skip(f"MySQL not reachable with the settings in .env ({error.msg}); database tests skipped.")

    from seed import create_database_and_tables  # creates DB_NAME and runs sql/schema.sql

    conn = _connect()
    conn.cursor().execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")  # start fresh if a previous run crashed
    conn.close()
    create_database_and_tables()
    yield TEST_DB
    conn = _connect()
    conn.cursor().execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    conn.close()


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture
def clean_db(database):
    conn = _connect(database)
    cur = conn.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in TABLES:
        cur.execute(f"TRUNCATE TABLE `{table}`")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.close()


@pytest.fixture
def client(app, clean_db):
    return app.test_client()


# ---- users ----

@pytest.fixture
def make_user(app, client):
    """make_user("ann") registers ann and logs her in. role="admin" creates an admin directly in the database.

    Returns an object with id, email, password, user (the JSON user) and headers (with the Bearer token).
    """
    def make(username, role="user"):
        email, password = f"{username}@test.local", f"{username}-pass-123"
        if role == "admin":
            with app.app_context():
                users.create(get_db(), email, username, generate_password_hash(password), role="admin")
        else:
            response = client.post("/api/v1/auth/register", json={"email": email, "username": username, "password": password})
            assert response.status_code == 201, response.get_json()
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password}).get_json()
        return SimpleNamespace(
            id=login["user"]["id"], email=email, password=password, user=login["user"],
            headers={"Authorization": f"Bearer {login['token']}"},
        )
    return make


@pytest.fixture
def admin(make_user):
    return make_user("admin", role="admin")


@pytest.fixture
def ann(make_user):
    return make_user("ann")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


# ---- data ----

@pytest.fixture
def ingredients(client, admin):
    """A few catalogue ingredients, as {name: id}."""
    ids = {}
    for name, unit in [("Flour", "g"), ("Butter", "g"), ("Egg", "pcs"), ("Milk", "ml"), ("Sugar", "g")]:
        response = client.post("/api/v1/ingredients", headers=admin.headers, json={"name": name, "unit": unit})
        assert response.status_code == 201, response.get_json()
        ids[name] = response.get_json()["ingredient"]["id"]
    return ids


@pytest.fixture
def make_recipe(client, ingredients):
    """make_recipe(ann, "Toast", {"Flour": 50}, public=True) -> the created recipe's JSON."""
    def make(owner, title, amounts, public=False):
        lines = [{"ingredient_id": ingredients[name], "quantity": quantity} for name, quantity in amounts.items()]
        response = client.post(
            "/api/v1/recipes", headers=owner.headers,
            json={"title": title, "is_public": public, "ingredients": lines},
        )
        assert response.status_code == 201, response.get_json()
        return response.get_json()["recipe"]
    return make

"""Set up the database and fill it with a starting admin account and sample data.

    python seed.py                 # create the database + tables, an admin, sample ingredients and recipes
    python seed.py --no-samples    # same, but only the admin (no sample ingredients or recipes)

Uses DB_HOST, DB_USER, DB_PASSWORD and DB_NAME from .env. Safe to run more than once: the database and
tables are only created if missing, and existing ingredients or users are left as they are.

The admin's details are asked for when the script runs. To run it without prompts (for example in a
test script), set ADMIN_EMAIL, ADMIN_USERNAME and ADMIN_PASSWORD in the environment.
"""
import argparse
import getpass
import os
import re
import sys
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from app import create_app
from app.api.validation import _Invalid, _as_email, _as_password, _as_username
from app.database import get_db
from app.errors import Conflict
from app.services import ingredients, recipes, users

SCHEMA = Path(__file__).parent / "sql" / "schema.sql"

SAMPLE_INGREDIENTS = [
    ("Flour", "g"), ("Sugar", "g"), ("Butter", "g"), ("Egg", "pcs"), ("Milk", "ml"),
    ("Salt", "g"), ("Olive oil", "ml"), ("Garlic", "pcs"), ("Onion", "pcs"), ("Tomato", "pcs"),
    ("Spaghetti", "g"), ("Rice", "g"), ("Chicken breast", "g"), ("Parmesan", "g"), ("Basil", "g"),
]

# (title, instructions, [(ingredient name, quantity), ...])
SAMPLE_RECIPES = [
    ("Pancakes", "Whisk everything together and cook spoonfuls in a hot buttered pan.",
     [("Flour", 200), ("Milk", 300), ("Egg", 2), ("Sugar", 25), ("Butter", 20), ("Salt", 2)]),
    ("Tomato spaghetti", "Fry garlic and onion in oil, add chopped tomatoes, simmer, toss with spaghetti.",
     [("Spaghetti", 200), ("Tomato", 4), ("Garlic", 2), ("Onion", 1), ("Olive oil", 30), ("Basil", 5), ("Parmesan", 30)]),
    ("Chicken and rice", "Brown the chicken in oil with onion and garlic, add rice and water, cover and cook 20 minutes.",
     [("Chicken breast", 300), ("Rice", 150), ("Onion", 1), ("Garlic", 2), ("Olive oil", 15), ("Salt", 3)]),
]


def create_database_and_tables():
    """Create DB_NAME if it doesn't exist, then run sql/schema.sql (every statement is CREATE ... IF NOT EXISTS)."""
    name = os.getenv("DB_NAME") or ""
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        sys.exit("DB_NAME in .env must be set and contain only letters, digits and underscores.")

    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST"), user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD")
    )
    try:
        cur = conn.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{name}`")  # name checked above, so safe to insert
        cur.execute(f"USE `{name}`")
        # Drop "--" comments, then run the file one statement at a time.
        sql = "\n".join(line.split("--", 1)[0] for line in SCHEMA.read_text(encoding="utf-8").splitlines())
        for statement in sql.split(";"):
            if statement.strip():
                cur.execute(statement)
        conn.commit()
        cur.close()
    finally:
        conn.close()
    print(f"Database '{name}' and its tables are ready.")


def _ask(env_name, prompt, parse, secret=False):
    """Read a value from the environment, or prompt until it's valid."""
    value = os.getenv(env_name)
    while True:
        if value is None:
            value = getpass.getpass(prompt) if secret else input(prompt)
        try:
            return parse(value)
        except _Invalid as problem:
            if os.getenv(env_name) is not None:
                sys.exit(f"{env_name}: {problem}")
            print(f"  {problem}")
            value = None


def ensure_admin(db):
    """Create the admin account, or make an existing account with that email an admin. Returns its id."""
    email = _ask("ADMIN_EMAIL", "Admin email: ", _as_email)
    existing = users.get_by_email(db, email)
    if existing:
        if existing["role"] != "admin":
            users.update(db, existing["id"], {"role": "admin"})
            print(f"Existing user {email} is now an admin.")
        else:
            print(f"Admin {email} already exists.")
        return existing["id"]

    username = _ask("ADMIN_USERNAME", "Admin username: ", _as_username)
    password = _ask("ADMIN_PASSWORD", "Admin password (8+ characters, not shown): ", _as_password, secret=True)
    admin_id = users.create(db, email, username, generate_password_hash(password), role="admin")
    print(f"Created admin {email}.")
    return admin_id


def add_samples(db, admin_id):
    added = 0
    for name, unit in SAMPLE_INGREDIENTS:
        try:
            ingredients.create_ingredient(db, name, unit)
            added += 1
        except Conflict:
            pass  # already there
    print(f"Added {added} sample ingredient(s); {len(SAMPLE_INGREDIENTS) - added} were already there.")

    _, own_recipes = recipes.list_recipes(db, admin_id, page=1, per_page=1, mine=True)
    if own_recipes:
        print("The admin already has recipes, so no sample recipes were added.")
        return

    catalogue, _ = ingredients.list_ingredients(db, 1, 10_000)
    ids = {row["name"].lower(): row["id"] for row in catalogue}
    for title, instructions, lines in SAMPLE_RECIPES:
        recipe_lines = [{"ingredient_id": ids[n.lower()], "quantity": q} for n, q in lines if n.lower() in ids]
        recipes.create_recipe(db, admin_id, title, instructions, True, recipe_lines)
    print(f"Added {len(SAMPLE_RECIPES)} public sample recipes owned by the admin.")


def main():
    parser = argparse.ArgumentParser(description="Create the database, an admin account and sample data.")
    parser.add_argument("--no-samples", action="store_true", help="only create the admin, no sample data")
    args = parser.parse_args()

    load_dotenv()
    create_database_and_tables()

    app = create_app()
    with app.app_context():
        db = get_db()
        admin_id = ensure_admin(db)
        if not args.no_samples:
            add_samples(db, admin_id)
    print("Done. Start the API with: python run.py")


if __name__ == "__main__":
    main()

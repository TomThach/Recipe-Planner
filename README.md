# Recipe Planner

A REST API for planning meals. Users keep a pantry of ingredients, save recipes, get a shopping list of what they
still need to buy, and log meals, which takes the ingredients out of their pantry.

Built with Python, Flask and MySQL. There is no front end: you use it by sending JSON requests (curl, Postman, etc.).

## Setup

You need Python 3.12+ and a running MySQL 8 server.

```powershell
# 1. Create and activate a virtual environment, then install the packages
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

# 2. Create your .env file and fill in your MySQL login and a JWT secret
copy .env.example .env           # macOS/Linux: cp .env.example .env

# 3. Create the database and tables, an admin account, and sample data (asks for the admin's details)
python seed.py                   # or: python seed.py --no-samples

# 4. Start the API on http://127.0.0.1:5000
python run.py
```

Check it is running: `GET http://127.0.0.1:5000/health` returns `{"status": "ok"}`.

### .env settings

| Name | What it is |
|---|---|
| `DB_HOST`, `DB_USER`, `DB_PASSWORD` | Your MySQL server and login |
| `DB_NAME` | Database to use; `seed.py` creates it if it doesn't exist |
| `JWT_SECRET` | Secret used to sign login tokens. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"` |

## Using the API

All endpoints except `/health`, register and login need a token. Log in, then send the token in the
`Authorization` header:

```bash
curl -X POST http://127.0.0.1:5000/api/v1/auth/register -H "Content-Type: application/json" \
     -d '{"email": "ann@example.com", "username": "ann", "password": "a-good-password"}'

curl -X POST http://127.0.0.1:5000/api/v1/auth/login -H "Content-Type: application/json" \
     -d '{"email": "ann@example.com", "password": "a-good-password"}'
# -> {"token": "eyJ...", "token_type": "Bearer", "expires_in": 3600, "user": {...}}

curl http://127.0.0.1:5000/api/v1/recipes -H "Authorization: Bearer eyJ..."
```

Tokens last one hour. New accounts are always regular users; admins are created with `seed.py` or by
another admin (`PATCH /api/v1/users/<id>` with `{"role": "admin"}`).

## Endpoints

All paths start with `/api/v1`. "User" means any logged-in user.

| Method | Path | Who | What it does |
|---|---|---|---|
| POST | `/auth/register` | anyone | Create an account. Body: `email`, `username`, `password` (8+ characters) |
| POST | `/auth/login` | anyone | Get a token. Body: `email`, `password` |
| GET | `/auth/me` | user | The logged-in user |
| GET | `/ingredients?q=` | user | List or search the shared ingredient catalogue |
| GET | `/ingredients/<id>` | user | One ingredient |
| POST | `/ingredients` | admin | Add an ingredient. Body: `name`, `unit` (e.g. `g`, `ml`, `pcs`) |
| PATCH | `/ingredients/<id>` | admin | Change `name` and/or `unit` |
| DELETE | `/ingredients/<id>` | admin | Delete; refused (409) while a recipe or pantry uses it |
| GET | `/recipes?q=&mine=true` | user | Public recipes plus your own; `mine=true` shows only yours |
| GET | `/recipes/<id>` | user | A recipe with its ingredients (public ones, or your own) |
| POST | `/recipes` | user | Create. Body: `title`, `instructions`, `is_public`, `ingredients: [{ingredient_id, quantity}]` |
| PATCH | `/recipes/<id>` | owner or admin | Change any field; sending `ingredients` replaces the whole list |
| DELETE | `/recipes/<id>` | owner or admin | Delete (meal logs that used it are kept) |
| GET | `/pantry` | user | Your pantry |
| GET | `/pantry/<ingredient_id>` | user | One pantry item |
| POST | `/pantry` | user | Add an item. Body: `ingredient_id`, `quantity` |
| PUT | `/pantry/<ingredient_id>` | user | Set the amount you have. Body: `quantity` |
| DELETE | `/pantry/<ingredient_id>` | user | Remove an item |
| GET | `/shopping-list?recipe_ids=1,4,9` | user | What to buy to cook those recipes, after what's in your pantry |
| POST | `/meals` | user | Log that you cooked a recipe; subtracts its ingredients from your pantry. Body: `recipe_id` |
| GET | `/meals` | user | Your meal history, newest first |
| GET | `/meals/<id>` | user | One meal log |
| GET | `/users?role=` | admin | List users |
| GET | `/users/<id>` | admin | One user |
| PATCH | `/users/<id>` | admin | Change `email`, `username`, `password` and/or `role` |
| DELETE | `/users/<id>` | admin | Delete a user and all their recipes, pantry and meals |

### Responses

**Lists** are paginated with `?page=` (default 1) and `?per_page=` (default 20, max 100):

```json
{"items": [...], "page": 1, "per_page": 20, "total": 42, "pages": 3}
```

**Quantities** are sent back as strings with two decimals (e.g. `"250.00"`) so no precision is lost. You can send
them as numbers or strings. **Dates** are ISO 8601 (e.g. `"2026-12-03T14:05:00"`).

**Errors** all have the same shape; `details` lists problems per field when there are any:

```json
{"error": "Some fields are invalid.", "code": "validation_error",
 "details": {"title": "Required.", "ingredients[1].quantity": "Must be greater than 0."}}
```

| Status | Meaning |
|---|---|
| 400 | Invalid input (see `details`) |
| 401 | No token, an expired token, or a wrong email/password |
| 403 | Logged in but not allowed (e.g. not an admin, not the recipe's owner) |
| 404 | Not found, or a private recipe that isn't yours |
| 409 | Conflicts with existing data: a name or email already taken, an ingredient still in use, or not enough in your pantry to log a meal (`details.missing` lists what's short) |

## Running the tests

```powershell
pytest
```

The tests use a separate database, `recipe_planner_test`, which they create at the start and drop at the end, so
your real data is never touched. They log in to MySQL with the settings in `.env`. Every table is emptied before each
test, so tests don't depend on each other. If MySQL can't be reached, the database tests are skipped and only the
input-checking tests run.

| File | What it covers |
|---|---|
| `tests/test_validation.py` | Input checking, token checks (missing, expired, forged), JSON errors. No database needed |
| `tests/test_auth.py` | Register, login, `/me`, password hashing, duplicate accounts |
| `tests/test_ingredients.py` | Catalogue reads, admin-only changes, duplicate names, deleting an ingredient in use |
| `tests/test_recipes.py` | Private/public visibility, owner and admin permissions, editing, search and paging |
| `tests/test_pantry_meals_shopping.py` | Pantry, shopping list math, logging meals (all-or-nothing when the pantry is short) |
| `tests/test_users.py` | Admin user management and its safeguards |

## Project layout

```
run.py                  starts the app
seed.py                 creates the database, an admin and sample data
sql/schema.sql          the 6 tables
app/__init__.py         app factory: registers routes and error handlers
app/database.py         MySQL connection (one per request) and JWT tokens
app/authentication.py   @token_required and @admin_required
app/errors.py           error types and the JSON error handlers
app/auth/routes.py      register, login, me
app/api/                routes for ingredients, recipes, pantry, meals, shopping list, users
app/api/validation.py   input checking and pagination shared by the routes
app/services/           all the SQL, one module per table group
tests/                  pytest tests (see "Running the tests")
```

Routes handle HTTP (reading input, checking permissions, choosing status codes); services only run SQL.

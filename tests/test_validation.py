"""Input checking and error handling. These tests don't need a database."""
import datetime

import jwt
import pytest

from app.database import create_token, verify_token


@pytest.fixture(scope="module")
def plain_client(app):
    return app.test_client()


@pytest.fixture
def token_headers():
    return {"Authorization": f"Bearer {create_token(1, 'user')}"}


def test_health(plain_client):
    response = plain_client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_unknown_url_is_json_404(plain_client):
    response = plain_client.get("/no-such-page")
    assert response.status_code == 404
    assert response.get_json()["code"] == "not_found"


def test_wrong_method_is_json_405(plain_client):
    response = plain_client.delete("/health")
    assert response.status_code == 405
    assert response.get_json()["code"] == "method_not_allowed"


# ---- tokens ----

def test_token_round_trip():
    payload = verify_token(create_token(7, "admin"))
    assert payload["user_id"] == 7
    assert payload["role"] == "admin"


@pytest.mark.parametrize("header", [None, "Token abc", "Bearer ", "Bearer not-a-jwt"])
def test_missing_or_bad_token_is_401(plain_client, header):
    headers = {"Authorization": header} if header else {}
    response = plain_client.get("/api/v1/recipes", headers=headers)
    assert response.status_code == 401


def test_expired_token_is_401(plain_client):
    import os
    expired = jwt.encode(
        {"user_id": 1, "role": "user", "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1)},
        os.environ["JWT_SECRET"], algorithm="HS256",
    )
    response = plain_client.get("/api/v1/recipes", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert response.get_json()["code"] == "invalid_token"


def test_token_signed_with_another_secret_is_401(plain_client):
    forged = jwt.encode({"user_id": 1, "role": "admin", "exp": 9999999999}, "some-other-secret-of-sufficient-length", algorithm="HS256")
    response = plain_client.get("/api/v1/users", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_admin_route_as_user_is_403(plain_client, token_headers):
    response = plain_client.post("/api/v1/ingredients", headers=token_headers, json={"name": "x", "unit": "g"})
    assert response.status_code == 403
    assert response.get_json()["code"] == "admin_required"


# ---- request bodies ----

def test_body_must_be_json_object(plain_client, token_headers):
    response = plain_client.post("/api/v1/recipes", headers=token_headers, data="not json")
    assert response.status_code == 400
    assert response.get_json()["details"] == {"body": "Must be a JSON object."}


def test_register_reports_every_problem(plain_client):
    response = plain_client.post("/api/v1/auth/register", json={"email": "not-an-email", "username": "x" * 51, "password": "short"})
    assert response.status_code == 400
    assert set(response.get_json()["details"]) == {"email", "username", "password"}


def test_recipe_lines_are_checked_one_by_one(plain_client, token_headers):
    response = plain_client.post("/api/v1/recipes", headers=token_headers, json={
        "title": "  ",
        "is_public": "yes",
        "ingredients": [
            {"ingredient_id": 1, "quantity": 0},
            {"ingredient_id": 1, "quantity": 1.234},
            "oops",
            {"quantity": True},
        ],
    })
    assert response.status_code == 400
    details = response.get_json()["details"]
    assert details["title"] == "Must not be empty."
    assert details["is_public"] == "Must be true or false."
    assert details["ingredients[0].quantity"] == "Must be greater than 0."
    assert details["ingredients[1].ingredient_id"] == "This ingredient is listed more than once."
    assert details["ingredients[1].quantity"] == "Can have at most 2 decimal places."
    assert "ingredients[2]" in details
    assert details["ingredients[3].ingredient_id"] == "Required."
    assert details["ingredients[3].quantity"] == "Must be a number."


@pytest.mark.parametrize("quantity, problem", [
    (-1, "Must be 0 or more."),
    ("abc", "Must be a number."),
    ("NaN", "Must be a number."),
    (100_000_000, "Must be at most 99999999.99."),
])
def test_pantry_quantity_limits(plain_client, token_headers, quantity, problem):
    response = plain_client.post("/api/v1/pantry", headers=token_headers, json={"ingredient_id": 1, "quantity": quantity})
    assert response.status_code == 400
    assert response.get_json()["details"]["quantity"] == problem


def test_patch_needs_at_least_one_field(plain_client):
    # Every PATCH route looks the record up first (which needs a database), so test the shared helper directly.
    from app.api.validation import Body
    from app.errors import ValidationError
    with plain_client.application.test_request_context(json={}):
        with pytest.raises(ValidationError) as caught:
            Body().require_any("title", "is_public")
    assert "title" in caught.value.details["body"]


# ---- query strings ----

@pytest.mark.parametrize("query, field", [
    ("page=0", "page"),
    ("page=abc", "page"),
    ("per_page=101", "per_page"),
])
def test_bad_paging_is_400(plain_client, token_headers, query, field):
    response = plain_client.get(f"/api/v1/pantry?{query}", headers=token_headers)
    assert response.status_code == 400
    assert field in response.get_json()["details"]


@pytest.mark.parametrize("query", ["", "recipe_ids=", "recipe_ids=1,abc", "recipe_ids=0"])
def test_shopping_list_needs_valid_ids(plain_client, token_headers, query):
    response = plain_client.get(f"/api/v1/shopping-list?{query}", headers=token_headers)
    assert response.status_code == 400
    assert "recipe_ids" in response.get_json()["details"]

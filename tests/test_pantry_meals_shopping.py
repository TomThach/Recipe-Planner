"""The pantry, the shopping list and meal logging, and how they work together."""
import pytest


def pantry_add(client, user, ingredient_id, quantity):
    response = client.post("/api/v1/pantry", headers=user.headers, json={"ingredient_id": ingredient_id, "quantity": quantity})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["item"]


def on_hand(client, user, ingredient_id):
    return client.get(f"/api/v1/pantry/{ingredient_id}", headers=user.headers).get_json()["item"]["quantity"]


# ---- pantry ----

def test_pantry_add_set_and_remove(client, ann, ingredients):
    flour = ingredients["Flour"]
    item = pantry_add(client, ann, flour, 30)
    assert item == {"ingredient_id": flour, "name": "Flour", "unit": "g", "quantity": "30.00"}

    updated = client.put(f"/api/v1/pantry/{flour}", headers=ann.headers, json={"quantity": 75.5})
    assert updated.get_json()["item"]["quantity"] == "75.50"

    assert client.delete(f"/api/v1/pantry/{flour}", headers=ann.headers).status_code == 204
    assert client.get(f"/api/v1/pantry/{flour}", headers=ann.headers).status_code == 404


def test_pantry_rejects_duplicates_and_unknown_ingredients(client, ann, ingredients):
    pantry_add(client, ann, ingredients["Flour"], 30)
    again = client.post("/api/v1/pantry", headers=ann.headers, json={"ingredient_id": ingredients["Flour"], "quantity": 5})
    assert again.status_code == 409
    unknown = client.post("/api/v1/pantry", headers=ann.headers, json={"ingredient_id": 99999, "quantity": 5})
    assert unknown.status_code == 400


def test_pantries_are_private(client, ann, bob, ingredients):
    pantry_add(client, ann, ingredients["Flour"], 30)
    assert client.get("/api/v1/pantry", headers=bob.headers).get_json()["total"] == 0
    assert client.get(f"/api/v1/pantry/{ingredients['Flour']}", headers=bob.headers).status_code == 404


# ---- shopping list ----

def test_shopping_list_subtracts_pantry(client, ann, ingredients, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 50, "Butter": 10})
    pantry_add(client, ann, ingredients["Flour"], 30)
    pantry_add(client, ann, ingredients["Butter"], 100)  # more than enough: left off the list

    response = client.get(f"/api/v1/shopping-list?recipe_ids={recipe['id']}", headers=ann.headers)
    assert response.status_code == 200
    assert response.get_json()["items"] == [
        {"ingredient_id": ingredients["Flour"], "name": "Flour", "unit": "g", "needed": "50.00", "on_hand": "30.00", "to_buy": "20.00"},
    ]


def test_shopping_list_adds_up_several_recipes(client, ann, bob, ingredients, make_recipe):
    toast = make_recipe(ann, "Toast", {"Flour": 50, "Butter": 10})
    pancakes = make_recipe(bob, "Pancakes", {"Flour": 200, "Milk": 300}, public=True)
    pantry_add(client, ann, ingredients["Flour"], 100)

    items = client.get(f"/api/v1/shopping-list?recipe_ids={toast['id']},{pancakes['id']}", headers=ann.headers).get_json()["items"]
    to_buy = {i["name"]: i["to_buy"] for i in items}
    assert to_buy == {"Butter": "10.00", "Flour": "150.00", "Milk": "300.00"}


def test_shopping_list_rejects_recipes_you_cannot_see(client, ann, bob, make_recipe):
    mine = make_recipe(ann, "Toast", {"Flour": 50})
    secret = make_recipe(bob, "Secret", {"Flour": 50})
    response = client.get(f"/api/v1/shopping-list?recipe_ids={mine['id']},{secret['id']},99999", headers=ann.headers)
    assert response.status_code == 404
    assert response.get_json()["details"]["recipe_ids"] == [secret["id"], 99999]


# ---- meals ----

def test_logging_a_meal_uses_up_the_pantry(client, ann, ingredients, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 50, "Egg": 2})
    pantry_add(client, ann, ingredients["Flour"], 80)
    pantry_add(client, ann, ingredients["Egg"], 6)

    response = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": recipe["id"]})
    assert response.status_code == 201
    meal = response.get_json()["meal"]
    assert meal["recipe_title"] == "Toast"
    assert "T" in meal["logged_at"]

    assert on_hand(client, ann, ingredients["Flour"]) == "30.00"
    assert on_hand(client, ann, ingredients["Egg"]) == "4.00"


def test_not_enough_in_pantry_is_409_and_changes_nothing(client, ann, ingredients, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 50, "Egg": 2})
    pantry_add(client, ann, ingredients["Flour"], 80)  # enough flour...
    pantry_add(client, ann, ingredients["Egg"], 1)     # ...but one egg short

    response = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": recipe["id"]})
    assert response.status_code == 409
    body = response.get_json()
    assert body["code"] == "not_enough_ingredients"
    assert [(i["name"], i["to_buy"]) for i in body["details"]["missing"]] == [("Egg", "1.00")]

    # All or nothing: the flour was not taken either, and no meal was logged.
    assert on_hand(client, ann, ingredients["Flour"]) == "80.00"
    assert on_hand(client, ann, ingredients["Egg"]) == "1.00"
    assert client.get("/api/v1/meals", headers=ann.headers).get_json()["total"] == 0


def test_missing_pantry_item_counts_as_not_enough(client, ann, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 50})
    response = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": recipe["id"]})
    assert response.status_code == 409


def test_cannot_log_a_recipe_you_cannot_see(client, ann, bob, make_recipe):
    secret = make_recipe(bob, "Secret", {"Flour": 50})
    assert client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": secret["id"]}).status_code == 404
    assert client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": 99999}).status_code == 404


def test_meal_history_is_private_and_newest_first(client, ann, bob, ingredients, make_recipe):
    first = make_recipe(ann, "First", {"Flour": 1})
    second = make_recipe(ann, "Second", {"Flour": 1})
    pantry_add(client, ann, ingredients["Flour"], 10)
    client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": first["id"]})
    logged = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": second["id"]}).get_json()["meal"]

    history = client.get("/api/v1/meals", headers=ann.headers).get_json()
    assert [m["recipe_title"] for m in history["items"]] == ["Second", "First"]

    assert client.get(f"/api/v1/meals/{logged['id']}", headers=ann.headers).status_code == 200
    assert client.get(f"/api/v1/meals/{logged['id']}", headers=bob.headers).status_code == 404
    assert client.get("/api/v1/meals", headers=bob.headers).get_json()["total"] == 0


def test_deleting_a_recipe_keeps_its_meal_logs(client, ann, ingredients, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 1})
    pantry_add(client, ann, ingredients["Flour"], 10)
    meal = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": recipe["id"]}).get_json()["meal"]

    client.delete(f"/api/v1/recipes/{recipe['id']}", headers=ann.headers)
    kept = client.get(f"/api/v1/meals/{meal['id']}", headers=ann.headers).get_json()["meal"]
    assert kept["recipe_id"] is None
    assert kept["recipe_title"] is None


@pytest.mark.parametrize("stock, expected_status", [("50.00", 201), ("49.99", 409)])
def test_exact_amount_is_enough(client, ann, ingredients, make_recipe, stock, expected_status):
    recipe = make_recipe(ann, "Toast", {"Flour": 50})
    pantry_add(client, ann, ingredients["Flour"], stock)
    response = client.post("/api/v1/meals", headers=ann.headers, json={"recipe_id": recipe["id"]})
    assert response.status_code == expected_status

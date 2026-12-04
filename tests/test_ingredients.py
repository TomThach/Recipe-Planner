"""The shared ingredient catalogue: everyone reads it, only admins change it."""


def test_list_and_search(client, ann, ingredients):
    response = client.get("/api/v1/ingredients", headers=ann.headers)
    assert response.status_code == 200
    body = response.get_json()
    assert body["total"] == 5
    assert [i["name"] for i in body["items"]] == sorted(ingredients)  # alphabetical

    search = client.get("/api/v1/ingredients?q=fl", headers=ann.headers).get_json()
    assert [i["name"] for i in search["items"]] == ["Flour"]


def test_search_wildcards_are_literal(client, ann, ingredients):
    response = client.get("/api/v1/ingredients?q=%25", headers=ann.headers)  # q=%
    assert response.get_json()["total"] == 0


def test_get_one_and_missing(client, ann, ingredients):
    response = client.get(f"/api/v1/ingredients/{ingredients['Egg']}", headers=ann.headers)
    assert response.get_json()["ingredient"] == {"id": ingredients["Egg"], "name": "Egg", "unit": "pcs"}
    assert client.get("/api/v1/ingredients/99999", headers=ann.headers).status_code == 404


def test_regular_user_cannot_change_catalogue(client, ann, ingredients):
    flour = ingredients["Flour"]
    assert client.post("/api/v1/ingredients", headers=ann.headers, json={"name": "Salt", "unit": "g"}).status_code == 403
    assert client.patch(f"/api/v1/ingredients/{flour}", headers=ann.headers, json={"unit": "kg"}).status_code == 403
    assert client.delete(f"/api/v1/ingredients/{flour}", headers=ann.headers).status_code == 403


def test_admin_creates_edits_and_deletes(client, admin):
    created = client.post("/api/v1/ingredients", headers=admin.headers, json={"name": "Salt", "unit": "g"})
    assert created.status_code == 201
    salt = created.get_json()["ingredient"]["id"]

    edited = client.patch(f"/api/v1/ingredients/{salt}", headers=admin.headers, json={"unit": "tsp"})
    assert edited.get_json()["ingredient"] == {"id": salt, "name": "Salt", "unit": "tsp"}

    assert client.delete(f"/api/v1/ingredients/{salt}", headers=admin.headers).status_code == 204
    assert client.get(f"/api/v1/ingredients/{salt}", headers=admin.headers).status_code == 404


def test_duplicate_names_are_409_in_any_case(client, admin, ingredients):
    assert client.post("/api/v1/ingredients", headers=admin.headers, json={"name": "FLOUR", "unit": "g"}).status_code == 409
    rename = client.patch(f"/api/v1/ingredients/{ingredients['Egg']}", headers=admin.headers, json={"name": "Milk"})
    assert rename.status_code == 409


def test_ingredient_in_use_cannot_be_deleted(client, admin, ann, ingredients, make_recipe):
    make_recipe(ann, "Toast", {"Flour": 50})
    response = client.delete(f"/api/v1/ingredients/{ingredients['Flour']}", headers=admin.headers)
    assert response.status_code == 409
    assert response.get_json()["code"] == "ingredient_in_use"

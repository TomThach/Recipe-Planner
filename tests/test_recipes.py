"""Recipes: who can see them, who can change them, and what they contain."""


def test_create_recipe(client, ann, ingredients):
    response = client.post("/api/v1/recipes", headers=ann.headers, json={
        "title": "Pancakes",
        "instructions": "Mix and fry.",
        "ingredients": [
            {"ingredient_id": ingredients["Flour"], "quantity": 200},
            {"ingredient_id": ingredients["Milk"], "quantity": "300.5"},
        ],
    })
    assert response.status_code == 201
    recipe = response.get_json()["recipe"]
    assert recipe["is_public"] is False  # private unless asked
    assert recipe["owner_username"] == "ann"
    assert "T" in recipe["created_at"]  # ISO 8601 date
    assert [(i["name"], i["quantity"]) for i in recipe["ingredients"]] == [("Flour", "200.00"), ("Milk", "300.50")]


def test_unknown_ingredient_is_400_on_that_line(client, ann, ingredients):
    response = client.post("/api/v1/recipes", headers=ann.headers, json={
        "title": "X",
        "ingredients": [{"ingredient_id": ingredients["Flour"], "quantity": 1}, {"ingredient_id": 99999, "quantity": 1}],
    })
    assert response.status_code == 400
    assert list(response.get_json()["details"]) == ["ingredients[1].ingredient_id"]


def test_private_recipe_is_hidden_from_others(client, ann, bob, make_recipe):
    recipe = make_recipe(ann, "Secret", {"Flour": 50})
    assert client.get(f"/api/v1/recipes/{recipe['id']}", headers=bob.headers).status_code == 404
    assert client.get("/api/v1/recipes", headers=bob.headers).get_json()["total"] == 0
    assert client.get("/api/v1/recipes", headers=ann.headers).get_json()["total"] == 1


def test_public_recipe_is_visible_but_not_editable_by_others(client, ann, bob, make_recipe):
    recipe = make_recipe(ann, "Shared", {"Flour": 50}, public=True)
    path = f"/api/v1/recipes/{recipe['id']}"
    assert client.get(path, headers=bob.headers).status_code == 200
    assert client.patch(path, headers=bob.headers, json={"title": "Mine now"}).status_code == 403
    assert client.delete(path, headers=bob.headers).status_code == 403


def test_editing_someone_elses_private_recipe_is_404(client, ann, bob, make_recipe):
    recipe = make_recipe(ann, "Secret", {"Flour": 50})
    response = client.patch(f"/api/v1/recipes/{recipe['id']}", headers=bob.headers, json={"title": "x"})
    assert response.status_code == 404  # not 403: don't reveal that it exists


def test_admin_can_see_and_edit_any_recipe(client, admin, ann, make_recipe):
    recipe = make_recipe(ann, "Secret", {"Flour": 50})
    path = f"/api/v1/recipes/{recipe['id']}"
    assert client.get(path, headers=admin.headers).status_code == 200
    assert client.patch(path, headers=admin.headers, json={"title": "Moderated"}).get_json()["recipe"]["title"] == "Moderated"


def test_owner_updates_fields_and_replaces_ingredients(client, ann, ingredients, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 100, "Butter": 10})
    path = f"/api/v1/recipes/{recipe['id']}"

    response = client.patch(path, headers=ann.headers, json={
        "title": "Better toast",
        "is_public": True,
        "instructions": None,
        "ingredients": [{"ingredient_id": ingredients["Egg"], "quantity": 2}],
    })
    assert response.status_code == 200
    updated = response.get_json()["recipe"]
    assert updated["title"] == "Better toast"
    assert updated["is_public"] is True
    assert updated["instructions"] is None
    assert [(i["name"], i["quantity"]) for i in updated["ingredients"]] == [("Egg", "2.00")]


def test_patch_with_no_fields_is_400(client, ann, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 100})
    response = client.patch(f"/api/v1/recipes/{recipe['id']}", headers=ann.headers, json={})
    assert response.status_code == 400


def test_failed_update_changes_nothing(client, ann, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 100})
    path = f"/api/v1/recipes/{recipe['id']}"
    response = client.patch(path, headers=ann.headers, json={
        "title": "Changed", "ingredients": [{"ingredient_id": 99999, "quantity": 1}],
    })
    assert response.status_code == 400
    unchanged = client.get(path, headers=ann.headers).get_json()["recipe"]
    assert unchanged["title"] == "Toast"
    assert [i["name"] for i in unchanged["ingredients"]] == ["Flour"]


def test_list_filters_search_and_paging(client, ann, bob, make_recipe):
    make_recipe(bob, "Bob's public pie", {"Flour": 1}, public=True)
    make_recipe(bob, "Bob's private pie", {"Flour": 1})
    for title in ["Pancakes", "Pasta", "Porridge"]:
        make_recipe(ann, title, {"Flour": 1})

    everything = client.get("/api/v1/recipes", headers=ann.headers).get_json()
    assert everything["total"] == 4  # her 3 + Bob's public one

    mine = client.get("/api/v1/recipes?mine=true", headers=ann.headers).get_json()
    assert {r["title"] for r in mine["items"]} == {"Pancakes", "Pasta", "Porridge"}

    search = client.get("/api/v1/recipes?q=pie", headers=ann.headers).get_json()
    assert [r["title"] for r in search["items"]] == ["Bob's public pie"]

    page2 = client.get("/api/v1/recipes?per_page=3&page=2", headers=ann.headers).get_json()
    assert (len(page2["items"]), page2["pages"], page2["total"]) == (1, 2, 4)


def test_owner_deletes_recipe(client, ann, make_recipe):
    recipe = make_recipe(ann, "Toast", {"Flour": 100})
    path = f"/api/v1/recipes/{recipe['id']}"
    assert client.delete(path, headers=ann.headers).status_code == 204
    assert client.get(path, headers=ann.headers).status_code == 404

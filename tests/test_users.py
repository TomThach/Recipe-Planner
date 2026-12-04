"""Admin account management."""


def test_only_admins_can_manage_users(client, ann, bob):
    assert client.get("/api/v1/users", headers=ann.headers).status_code == 403
    assert client.get(f"/api/v1/users/{bob.id}", headers=ann.headers).status_code == 403
    assert client.patch(f"/api/v1/users/{bob.id}", headers=ann.headers, json={"role": "admin"}).status_code == 403
    assert client.delete(f"/api/v1/users/{bob.id}", headers=ann.headers).status_code == 403


def test_admin_lists_users_without_password_hashes(client, admin, ann, bob):
    body = client.get("/api/v1/users", headers=admin.headers).get_json()
    assert body["total"] == 3
    assert all("password_hash" not in user for user in body["items"])

    admins = client.get("/api/v1/users?role=admin", headers=admin.headers).get_json()
    assert [u["username"] for u in admins["items"]] == ["admin"]

    assert client.get("/api/v1/users?role=wizard", headers=admin.headers).status_code == 400


def test_admin_changes_role_and_details(client, admin, ann):
    path = f"/api/v1/users/{ann.id}"
    promoted = client.patch(path, headers=admin.headers, json={"role": "admin", "username": "annie"})
    assert promoted.get_json()["user"]["role"] == "admin"
    assert promoted.get_json()["user"]["username"] == "annie"


def test_admin_resets_a_password(client, admin, ann):
    client.patch(f"/api/v1/users/{ann.id}", headers=admin.headers, json={"password": "brand-new-pass"})
    old = client.post("/api/v1/auth/login", json={"email": ann.email, "password": ann.password})
    new = client.post("/api/v1/auth/login", json={"email": ann.email, "password": "brand-new-pass"})
    assert (old.status_code, new.status_code) == (401, 200)


def test_taken_username_is_409(client, admin, ann, bob):
    response = client.patch(f"/api/v1/users/{ann.id}", headers=admin.headers, json={"username": "bob"})
    assert response.status_code == 409
    assert "username" in response.get_json()["details"]


def test_admin_cannot_lock_themselves_out(client, admin):
    path = f"/api/v1/users/{admin.id}"
    assert client.patch(path, headers=admin.headers, json={"role": "user"}).status_code == 409
    assert client.delete(path, headers=admin.headers).status_code == 409
    assert client.get(path, headers=admin.headers).get_json()["user"]["role"] == "admin"


def test_deleting_a_user_deletes_their_data(client, admin, bob, ingredients, make_recipe):
    recipe = make_recipe(bob, "Bob's pie", {"Flour": 1}, public=True)
    client.post("/api/v1/pantry", headers=bob.headers, json={"ingredient_id": ingredients["Flour"], "quantity": 5})

    assert client.delete(f"/api/v1/users/{bob.id}", headers=admin.headers).status_code == 204
    assert client.get(f"/api/v1/users/{bob.id}", headers=admin.headers).status_code == 404
    assert client.get(f"/api/v1/recipes/{recipe['id']}", headers=admin.headers).status_code == 404
    # The catalogue ingredient itself is shared, so it stays.
    assert client.get(f"/api/v1/ingredients/{ingredients['Flour']}", headers=admin.headers).status_code == 200


def test_missing_user_is_404(client, admin):
    assert client.get("/api/v1/users/99999", headers=admin.headers).status_code == 404
    assert client.delete("/api/v1/users/99999", headers=admin.headers).status_code == 404

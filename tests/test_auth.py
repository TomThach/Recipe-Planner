"""Register, login and /me."""


def register(client, email="ann@test.local", username="ann", password="ann-pass-123"):
    return client.post("/api/v1/auth/register", json={"email": email, "username": username, "password": password})


def login(client, email="ann@test.local", password="ann-pass-123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_creates_a_regular_user(client):
    response = register(client, email="  Ann@Test.Local ")
    assert response.status_code == 201
    user = response.get_json()["user"]
    assert user["email"] == "ann@test.local"  # trimmed and lower-cased
    assert user["role"] == "user"
    assert "password_hash" not in user


def test_register_cannot_choose_admin_role(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "sneaky@test.local", "username": "sneaky", "password": "sneaky-pass-1", "role": "admin",
    })
    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "user"


def test_duplicate_email_is_409(client):
    register(client)
    response = register(client, email="ANN@test.local", username="ann2")
    assert response.status_code == 409
    assert "email" in response.get_json()["details"]


def test_duplicate_username_is_409(client):
    register(client)
    response = register(client, email="other@test.local")
    assert response.status_code == 409
    assert "username" in response.get_json()["details"]


def test_password_is_stored_hashed(client, app):
    register(client)
    from app.database import get_db
    from app.services import users
    with app.app_context():
        stored = users.get_by_email(get_db(), "ann@test.local")["password_hash"]
    assert stored != "ann-pass-123"
    assert stored.startswith("scrypt:")


def test_login_returns_a_working_token(client):
    register(client)
    response = login(client, email="ANN@test.local")
    assert response.status_code == 200
    body = response.get_json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert body["user"]["username"] == "ann"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200
    assert me.get_json()["user"]["username"] == "ann"


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)
    wrong_password = login(client, password="wrong-password")
    unknown_email = login(client, email="nobody@test.local")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.get_json() == unknown_email.get_json()


def test_me_after_account_deleted_is_404(client, admin, bob):
    assert client.delete(f"/api/v1/users/{bob.id}", headers=admin.headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=bob.headers).status_code == 404

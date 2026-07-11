from app.config import settings


async def test_login_ok(client):
    response = await client.post("/admin/login", json={"password": settings.admin_password})
    assert response.status_code == 200
    token = response.json()["token"]

    check = await client.get("/admin/sessions", headers={"Authorization": f"Bearer {token}"})
    assert check.status_code == 200


async def test_login_wrong_password(client):
    response = await client.post("/admin/login", json={"password": "wrong"})
    assert response.status_code == 401


async def test_admin_route_rejects_missing_token(client):
    response = await client.get("/admin/sessions")
    assert response.status_code == 401


async def test_admin_route_rejects_bad_token(client):
    response = await client.get("/admin/sessions", headers={"Authorization": "Bearer garbage"})
    assert response.status_code == 401

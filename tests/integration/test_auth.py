"""Sprint 1 authentication and authorization integration tests."""

from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.models.user import User


async def test_register_persists_profile_and_hashes_password(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Registration must hash password with bcrypt and persist all profile fields."""
    payload = {
        "email": "Alice@Example.com",
        "password": "StrongPassword123!",
        "full_name": "Alice Tester",
        "diet": "veg",
        "allergens": ["Peanut", "Dairy"],
        "city": "Bengaluru",
        "address": "12 MG Road, Indiranagar",
        "budget": 500,
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()

    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 20
    assert "hashed_password" not in data["user"]
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["diet"] == "veg"
    assert data["user"]["allergens"] == ["dairy", "peanut"]
    assert data["user"]["city"] == "Bengaluru"
    assert data["user"]["address"] == "12 MG Road, Indiranagar"
    assert data["user"]["budget"] == 500

    db_user = await db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert db_user is not None
    assert db_user.hashed_password != payload["password"]
    assert db_user.hashed_password.startswith("$2")
    assert verify_password(payload["password"], db_user.hashed_password)
    assert not verify_password("WrongPassword", db_user.hashed_password)


async def test_duplicate_registration_is_rejected(client: AsyncClient) -> None:
    """Duplicate email registration (even with different casing) must return 409."""
    payload = {
        "email": "dup@example.com",
        "password": "StrongPassword123!",
        "full_name": "Dup User",
        "diet": "nonveg",
        "allergens": [],
        "city": "Mumbai",
        "address": "Bandra West",
    }
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201

    payload["email"] = "DUP@example.com"
    second = await client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "email_exists"


async def test_login_and_invalid_credentials(client: AsyncClient) -> None:
    """Login succeeds with valid credentials and fails with 401 on invalid ones."""
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "login@example.com",
            "password": "CorrectPassword99!",
            "full_name": "Login User",
            "diet": "jain",
            "allergens": ["gluten"],
            "city": "Delhi",
            "address": "Connaught Place",
            "budget": 600,
        },
    )

    ok_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "CorrectPassword99!"},
    )
    assert ok_resp.status_code == 200
    token = ok_resp.json()["access_token"]

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "login@example.com"

    bad_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    unknown_email = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "CorrectPassword99!"},
    )
    assert unknown_email.status_code == 401


async def test_expired_tampered_and_missing_jwt(client: AsyncClient) -> None:
    """Expired, tampered, and missing JWT tokens must be rejected with 401."""
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "jwt@example.com",
            "password": "StrongPassword123!",
            "full_name": "JWT User",
            "diet": "veg",
            "city": "Pune",
            "address": "Koregaon Park",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]
    valid_token = reg.json()["access_token"]

    # Missing token
    missing_resp = await client.get("/api/v1/auth/me")
    assert missing_resp.status_code == 401

    # Expired token
    expired_token = create_access_token(subject=user_id, expires_delta=timedelta(seconds=-5))
    expired_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_resp.status_code == 401
    assert expired_resp.json()["error"]["code"] == "token_expired"

    # Tampered token (corrupt signature)
    tampered_token = valid_token[:-4] + "XXXX"
    tampered_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tampered_token}"},
    )
    assert tampered_resp.status_code == 401
    assert tampered_resp.json()["error"]["code"] == "invalid_token"


async def test_cross_user_access_prevention(client: AsyncClient) -> None:
    """Authenticated user A must receive 403 when requesting user B's profile."""
    user_a = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "usera@example.com",
                "password": "StrongPassword123!",
                "full_name": "User A",
                "diet": "veg",
                "city": "Bengaluru",
                "address": "HSR Layout",
            },
        )
    ).json()
    user_b = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "userb@example.com",
                "password": "StrongPassword123!",
                "full_name": "User B",
                "diet": "nonveg",
                "city": "Chennai",
                "address": "Adyar",
            },
        )
    ).json()

    own_resp = await client.get(
        f"/api/v1/auth/users/{user_a['user']['id']}",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    )
    assert own_resp.status_code == 200

    cross_resp = await client.get(
        f"/api/v1/auth/users/{user_b['user']['id']}",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    )
    assert cross_resp.status_code == 403
    assert cross_resp.json()["error"]["code"] == "forbidden"


async def test_update_my_profile_persists_preferences(client: AsyncClient) -> None:
    """PATCH /api/v1/auth/me updates diet, allergens, city, address, and budget."""
    reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "prefs@example.com",
                "password": "StrongPassword123!",
                "full_name": "Prefs User",
                "city": "Bengaluru",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    patch_resp = await client.patch(
        "/api/v1/auth/me",
        json={
            "diet": "eggetarian",
            "allergens": ["Peanut", "Dairy"],
            "city": "Mumbai",
            "address": "Bandra West",
            "budget": 650,
        },
        headers=headers,
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["diet"] == "eggetarian"
    assert updated["allergens"] == ["dairy", "peanut"]
    assert updated["city"] == "Mumbai"
    assert updated["address"] == "Bandra West"
    assert updated["budget"] == 650


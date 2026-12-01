"""Account management tests: only admins can list or create users, and a new user can sign in."""
from sqlalchemy import select

from app.db.models import AuditLog, User
from test_phase4_api import ADMIN, AGENT, EMP, client  # noqa: F401  (client fixture and auth headers)
from test_rag import env, sops  # noqa: F401  (shared fixtures)

NEW = {"employee_id": "E-4001", "name": "Nora New", "email": "Nora@CapstoneCompany.example",
       "role": "agent", "password": "Fresh-Pass-2026"}


def test_only_admins_can_list_or_create_users(client):
    assert client.get("/users").status_code == 401
    assert client.get("/users", headers=EMP).status_code == 403
    assert client.get("/users", headers=AGENT).status_code == 403
    assert client.post("/users", headers=EMP, json=NEW).status_code == 403
    assert client.post("/users", headers=AGENT, json=NEW).status_code == 403
    r = client.get("/users", headers=ADMIN)
    assert r.status_code == 200
    assert {u["employee_id"] for u in r.json()} >= {"E-1001", "E-2001", "E-3001"}
    assert all("password" not in u and "password_hash" not in u for u in r.json())


def test_admin_creates_a_user_who_can_sign_in(client, env):
    r = client.post("/users", headers=ADMIN, json=NEW)
    assert r.status_code == 201
    body = r.json()
    assert body["employee_id"] == "E-4001" and body["role"] == "agent"
    assert body["email"] == "nora@capstonecompany.example"   # stored in lower case
    assert "password" not in body and "password_hash" not in body

    login = client.post("/auth/login", json={"employee_id": "E-4001", "password": NEW["password"]})
    assert login.status_code == 200 and login.json()["user"]["role"] == "agent"

    with env.factory() as s:
        stored = s.scalar(select(User).where(User.employee_id == "E-4001"))
        assert stored.password_hash != NEW["password"] and stored.password_hash.startswith("pbkdf2_sha256$")
        entry = s.scalar(select(AuditLog).where(AuditLog.action == "user.created"))
        assert entry is not None and entry.entity_id == stored.id
        assert NEW["password"] not in repr(entry.__dict__)


def test_duplicate_id_and_email_are_409(client):
    assert client.post("/users", headers=ADMIN, json=NEW).status_code == 201
    same_id = {**NEW, "email": "other@capstonecompany.example"}
    assert client.post("/users", headers=ADMIN, json=same_id).status_code == 409
    same_email = {**NEW, "employee_id": "E-4002"}
    assert client.post("/users", headers=ADMIN, json=same_email).status_code == 409


def test_bad_input_is_400(client):
    for change in (
        {"role": "superuser"},                 # not a real role
        {"password": "short1"},                # too short
        {"password": "onlyletterspassword"},   # no number
        {"password": "Has-E-4001-inside9"},    # contains the employee ID
        {"email": "not-an-email"},
        {"employee_id": "bad id!"},
    ):
        r = client.post("/users", headers=ADMIN, json={**NEW, **change})
        assert r.status_code == 400, change
    assert client.get("/users", headers=ADMIN).json().__len__() == 3   # nothing was created


def test_admin_edits_a_user_and_only_admins_can(client):
    assert client.patch("/users/E-1001", headers=EMP, json={"name": "X"}).status_code == 403
    assert client.patch("/users/E-1001", headers=AGENT, json={"name": "X"}).status_code == 403
    r = client.patch("/users/E-1001", headers=ADMIN,
                     json={"name": "Alex Renamed", "email": "Alex.New@CapstoneCompany.example", "role": "agent"})
    assert r.status_code == 200
    assert r.json()["name"] == "Alex Renamed" and r.json()["email"] == "alex.new@capstonecompany.example"
    assert r.json()["role"] == "agent"
    assert client.patch("/users/NOPE-1", headers=ADMIN, json={"name": "X"}).status_code == 404


def test_edit_rejects_bad_input_and_duplicate_email(client):
    assert client.patch("/users/E-1001", headers=ADMIN, json={"email": "nope"}).status_code == 400
    assert client.patch("/users/E-1001", headers=ADMIN, json={"role": "boss"}).status_code == 400
    assert client.patch("/users/E-1001", headers=ADMIN, json={"name": "  "}).status_code == 400
    taken = next(u["email"] for u in client.get("/users", headers=ADMIN).json() if u["employee_id"] == "E-2001")
    assert client.patch("/users/E-1001", headers=ADMIN, json={"email": taken}).status_code == 409


def test_archived_user_cannot_sign_in_or_use_old_token_and_can_be_restored(client):
    assert client.post("/users", headers=ADMIN, json=NEW).status_code == 201
    login = client.post("/auth/login", json={"employee_id": "E-4001", "password": NEW["password"]})
    token = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/conversations", headers=token).status_code == 200

    r = client.post("/users/E-4001/archive", headers=ADMIN)
    assert r.status_code == 200 and r.json()["archived_at"]
    assert client.get("/conversations", headers=token).status_code == 401
    again = client.post("/auth/login", json={"employee_id": "E-4001", "password": NEW["password"]})
    assert again.status_code == 403
    wrong = client.post("/auth/login", json={"employee_id": "E-4001", "password": "wrong-pass-1"})
    assert wrong.status_code == 401   # a wrong password still looks like any other failure

    r = client.post("/users/E-4001/restore", headers=ADMIN)
    assert r.status_code == 200 and r.json()["archived_at"] is None
    ok = client.post("/auth/login", json={"employee_id": "E-4001", "password": NEW["password"]})
    assert ok.status_code == 200


def test_archive_guards(client):
    assert client.post("/users/E-1001/archive", headers=EMP).status_code == 403
    assert client.post("/users/E-3001/archive", headers=ADMIN).status_code == 400    # not yourself
    assert client.patch("/users/E-3001", headers=ADMIN, json={"role": "agent"}).status_code == 400   # last admin
    assert client.post("/users/NOPE-1/archive", headers=ADMIN).status_code == 404

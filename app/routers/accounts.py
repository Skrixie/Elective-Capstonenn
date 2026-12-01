"""Account management for admins: list, create, edit and archive users.

POST /users creates an account with an employee ID, name, email, role and starting password.
PATCH /users/{employee_id} edits name, email and role. POST /users/{employee_id}/archive and
/restore switch an account off and on: an archived account cannot sign in but keeps its chats and
tickets. All endpoints are admin only. The password is hashed before it is stored, and it is never
returned or written to the audit log. The new user can sign in at once through POST /auth/login."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.models import ROLES, User, utcnow
from app.db.security import hash_password
from app.db.session import get_session
from app.deps import require_roles
from app.routers.auth import password_problem
from app.tools.executor import audit

router = APIRouter(tags=["accounts"])

EMPLOYEE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{2,19}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NewUser(BaseModel):
    employee_id: str = Field(min_length=3, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    role: str
    password: str = Field(min_length=1, max_length=200)


def user_out(user: User) -> dict:
    return {
        "employee_id": user.employee_id, "name": user.name, "email": user.email, "role": user.role,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "archived_at": user.archived_at.isoformat() if user.archived_at else None,
    }


@router.get("/users")
def list_users(admin: User = Depends(require_roles("admin")), session=Depends(get_session)):
    users = session.scalars(select(User).order_by(User.employee_id)).all()
    return [user_out(u) for u in users]


@router.post("/users", status_code=201)
def create_user(body: NewUser, admin: User = Depends(require_roles("admin")), session=Depends(get_session)):
    employee_id = body.employee_id.strip()
    name = body.name.strip()
    email = body.email.strip().lower()

    if not EMPLOYEE_ID_PATTERN.match(employee_id):
        raise HTTPException(status_code=400, detail="Employee ID: use 3 to 20 letters, numbers or hyphens.")
    if not name:
        raise HTTPException(status_code=400, detail="Enter a name.")
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    if body.role not in ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of: {', '.join(ROLES)}.")
    problem = password_problem(body.password, employee_id)
    if problem:
        raise HTTPException(status_code=400, detail=problem)

    if session.scalar(select(User).where(User.employee_id == employee_id)):
        raise HTTPException(status_code=409, detail="That employee ID is already in use.")
    if session.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="That email address is already in use.")

    user = User(employee_id=employee_id, name=name, email=email, role=body.role,
                password_hash=hash_password(body.password))
    session.add(user)
    try:
        session.flush()   # assigns user.id for the audit entry
        audit(session, admin.id, "user.created", "user", user.id)
        session.commit()
    except IntegrityError:   # two admins submitted the same ID or email at the same moment
        session.rollback()
        raise HTTPException(status_code=409, detail="That employee ID or email address is already in use.")
    return user_out(user)


class UserEdit(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    role: str | None = None


def _find_user(session, employee_id: str) -> User:
    user = session.scalar(select(User).where(User.employee_id == employee_id))
    if user is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return user


def _other_active_admins(session, user: User) -> int:
    return session.scalar(select(func.count()).select_from(User).where(
        User.role == "admin", User.archived_at.is_(None), User.id != user.id)) or 0


@router.patch("/users/{employee_id}")
def edit_user(employee_id: str, body: UserEdit, admin: User = Depends(require_roles("admin")),
              session=Depends(get_session)):
    user = _find_user(session, employee_id)
    changed = []

    if body.name is not None and body.name.strip() != user.name:
        if not body.name.strip():
            raise HTTPException(status_code=400, detail="Enter a name.")
        user.name = body.name.strip()
        changed.append("name")
    if body.email is not None and body.email.strip().lower() != user.email:
        email = body.email.strip().lower()
        if not EMAIL_PATTERN.match(email):
            raise HTTPException(status_code=400, detail="Enter a valid email address.")
        if session.scalar(select(User).where(User.email == email, User.id != user.id)):
            raise HTTPException(status_code=409, detail="That email address is already in use.")
        user.email = email
        changed.append("email")
    if body.role is not None and body.role != user.role:
        if body.role not in ROLES:
            raise HTTPException(status_code=400, detail=f"Role must be one of: {', '.join(ROLES)}.")
        if user.role == "admin" and user.archived_at is None and _other_active_admins(session, user) == 0:
            raise HTTPException(status_code=400, detail="This is the only active admin. Make another admin first.")
        user.role = body.role
        changed.append("role")

    if changed:
        audit(session, admin.id, "user.edited", "user", user.id)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(status_code=409, detail="That email address is already in use.")
    return user_out(user)


@router.post("/users/{employee_id}/archive")
def archive_user(employee_id: str, admin: User = Depends(require_roles("admin")), session=Depends(get_session)):
    user = _find_user(session, employee_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot archive your own account.")
    if user.archived_at is None:
        if user.role == "admin" and _other_active_admins(session, user) == 0:
            raise HTTPException(status_code=400, detail="This is the only active admin. Make another admin first.")
        user.archived_at = utcnow()
        audit(session, admin.id, "user.archived", "user", user.id)
        session.commit()
    return user_out(user)


@router.post("/users/{employee_id}/restore")
def restore_user(employee_id: str, admin: User = Depends(require_roles("admin")), session=Depends(get_session)):
    user = _find_user(session, employee_id)
    if user.archived_at is not None:
        user.archived_at = None
        audit(session, admin.id, "user.restored", "user", user.id)
        session.commit()
    return user_out(user)

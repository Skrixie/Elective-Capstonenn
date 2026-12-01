"""A thin client for the backend API. Every call goes through request()."""
import os

import requests

API_URL = os.getenv("API_URL", "http://localhost:8080")


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def request(method: str, path: str, token: str | None = None, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    kwargs.setdefault("timeout", 180)
    try:
        response = requests.request(method, API_URL + path, headers=headers, **kwargs)
    except requests.RequestException:
        raise ApiError(f"Cannot reach the API at {API_URL}. Is the api container running?")
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ApiError(_readable(detail), response.status_code)
    return response.json()


FIELD_NAMES = {"employee_id": "Employee ID", "password": "Password", "new_password": "New password",
               "message": "Message", "token": "Reset link"}


def _readable(detail) -> str:
    """FastAPI sends validation problems as a list of dicts. Turn them into one plain sentence."""
    if not isinstance(detail, list):
        return str(detail)
    problems = []
    for item in detail:
        if not isinstance(item, dict):
            problems.append(str(item))
            continue
        field = str((item.get("loc") or ["", "input"])[-1])
        name = FIELD_NAMES.get(field, field.replace("_", " ").capitalize())
        if item.get("type") in ("string_too_short", "missing"):
            problems.append(f"{name} is required.")
        else:
            problems.append(f"{name}: {item.get('msg', 'invalid value')}.")
    return " ".join(dict.fromkeys(problems)) or "The request was not valid."


def login(employee_id, password):
    """Returns {"access_token", "user", ...}. Raises ApiError(401) for a wrong ID or password, 429 when locked."""
    return request("POST", "/auth/login", None, json={"employee_id": employee_id, "password": password})


def reset_password(reset_token, new_password):
    """Set a new password using the one-time token from the reset link."""
    return request("POST", "/auth/reset-password", None, json={"token": reset_token, "new_password": new_password})


def outbox(token):
    """Admin only: the fake email service's sent messages."""
    return request("GET", "/mock/outbox", token)


def users(token):
    """Admin only: every account (no passwords)."""
    return request("GET", "/users", token)


def create_user(token, employee_id, name, email, role, password):
    """Admin only: create an account. Raises ApiError(400) for bad input, 409 for a duplicate."""
    return request("POST", "/users", token, json={
        "employee_id": employee_id, "name": name, "email": email, "role": role, "password": password})


def edit_user(token, employee_id, **fields):
    """Admin only: change name, email or role. Raises ApiError(400/404/409)."""
    return request("PATCH", f"/users/{employee_id}", token, json=fields)


def archive_user(token, employee_id):
    """Admin only: switch an account off. It keeps its history but cannot sign in."""
    return request("POST", f"/users/{employee_id}/archive", token)


def restore_user(token, employee_id):
    """Admin only: switch an archived account back on."""
    return request("POST", f"/users/{employee_id}/restore", token)


def chat(token, message, conversation_id=None):
    # Who is asking comes from the token. The backend ignores any employee ID in the body.
    return request("POST", "/chat", token, json={"message": message, "conversation_id": conversation_id})


def conversations(token, status=None, mine=False):
    """Newest activity first. mine=True: staff get only their own chats (employees always do)."""
    params = {k: v for k, v in (("status", status), ("mine", mine)) if v}
    return request("GET", "/conversations", token, params=params or None)


def rename_conversation(token, conversation_id, title: str):
    """Give a chat your own title. An empty title goes back to the first message."""
    return request("PATCH", f"/conversations/{conversation_id}", token, json={"title": title})


def rate_answer(token, message_id, helpful: bool):
    """Thumbs up (True) or down (False) on an assistant answer. Voting again replaces the vote."""
    return request("POST", f"/messages/{message_id}/feedback", token, json={"helpful": helpful})


def conversation_messages(token, conversation_id):
    return request("GET", f"/conversations/{conversation_id}/messages", token)


def tickets(token, status=None):
    return request("GET", "/tickets", token, params={"status": status} if status else None)


def update_ticket(token, ticket_id, **changes):
    return request("PATCH", f"/tickets/{ticket_id}", token, json=changes)


def agent_reply(token, conversation_id, message):
    return request("POST", f"/conversations/{conversation_id}/agent-reply", token, json={"message": message})


def metrics(token):
    return request("GET", "/metrics/summary", token)


def audit_logs(token, limit=50):
    return request("GET", "/audit-logs", token, params={"limit": limit})


def kb_list(token):
    return request("GET", "/kb", token)


def kb_doc(token, sop_id):
    return request("GET", f"/kb/{sop_id}", token)


def kb_create(token, title, category, body, applies_to="", escalation=""):
    """Admin only: add a new SOP. The reply says whether it was indexed."""
    return request("POST", "/kb", token, json={
        "title": title, "category": category, "body": body, "applies_to": applies_to, "escalation": escalation})


def kb_update(token, sop_id, text):
    """Admin only: replace the full text of an SOP."""
    return request("PUT", f"/kb/{sop_id}", token, json={"text": text})


def kb_references(token, sop_id):
    """Admin only: which other SOPs mention this one."""
    return request("GET", f"/kb/{sop_id}/references", token)


def kb_delete(token, sop_id):
    """Admin only: archive an SOP and remove it from search."""
    return request("DELETE", f"/kb/{sop_id}", token)


def kb_reindex(token, force=False):
    return request("POST", "/kb/reindex", token, params={"force": force})


def health():
    """Used for the online indicator in the sidebar."""
    return request("GET", "/health", None, timeout=3)

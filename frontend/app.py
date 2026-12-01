import os
import time
from datetime import datetime
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

import api
import report_pdf
import ui

st.set_page_config(page_title="CapstoneCompany IT Helpdesk", page_icon=":material/support_agent:", layout="wide")
ui.inject_css()

# Shown under the login form so the demo is easy. Set SHOW_DEMO_LOGINS=0 to hide it.
SHOW_DEMO_LOGINS = os.getenv("SHOW_DEMO_LOGINS", "1") != "0"
DEMO_ACCOUNTS = [
    ("E-1001", "Demo-Employee-123", "Employee"),
    ("E-2001", "Demo-Agent-123", "Agent"),
    ("E-3001", "Demo-Admin-123", "Admin"),
]
VIEWS_BY_ROLE = {
    "employee": ["Chat"],
    "agent": ["Agent queue", "Chat"],
    "admin": ["Dashboard", "Reports", "Agent queue", "Knowledge base", "Account Management", "Chat"],
}
POLL_SECONDS = float(os.getenv("POLL_SECONDS", "3"))   # how often an open chat checks for new messages
STREAM_DELAY = float(os.getenv("STREAM_DELAY", "0.012"))   # seconds per word; 0 turns the effect off
PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}

# One-click prompts on the empty chat screen. Each matches an SOP in kb/.
SUGGESTIONS = [
    ("🔑", "I forgot my password"),
    ("🌐", "How do I set up the VPN on Windows?"),
    ("📶", "My Wi-Fi keeps disconnecting"),
    ("📧", "Outlook is not syncing my email"),
    ("🖨️", "How do I add a printer?"),
    ("🎣", "I think I clicked a phishing link"),
]
RESOLVED_TEXT = "Thanks, that worked"
UNRESOLVED_TEXT = "It still does not work"
INTENT_LABELS = report_pdf.INTENT_LABELS


def typewriter(text: str):
    for word in text.split(" "):
        yield word + " "
        time.sleep(STREAM_DELAY)


def show_error(exc: api.ApiError):
    st.error(str(exc))


def nice(name: str | None) -> str:
    return INTENT_LABELS.get(name or "", (name or "").replace("_", " ").capitalize())


# ------------------------------------------------------------------ chat
#
# A history item is one message on screen:
#   {"role": "user"|"assistant", "sender": "user"|"assistant"|"agent", "content": str,
#    "id": message id or None, "at": ISO time or None, "meta": {...} for assistant answers, "feedback": bool|None}

LIST_POLL_SECONDS = float(os.getenv("LIST_POLL_SECONDS", "10"))   # how often the chat list checks for replies


@st.cache_data(ttl=600, show_spinner=False)
def sop_text(_token: str, sop_id: str) -> str:
    """SOP text for the source preview. Cached: the same SOPs come up again and again."""
    return api.kb_doc(_token, sop_id)["text"]


def item_from_message(m: dict) -> dict:
    sender = m["sender"]
    item = {"role": "user" if sender == "user" else "assistant", "sender": sender, "content": m["content"],
            "id": m.get("id"), "at": m.get("created_at"), "feedback": m.get("feedback")}
    if sender == "agent":
        item["label"] = "Human agent"
    if sender == "assistant":
        sources = m.get("sources") or []
        item["meta"] = {"sources": sources, "latency_ms": m.get("latency_ms"), "intent": m.get("intent"),
                        "grounded": bool(sources), "message_id": m.get("id")}
    return item


def load_conversation(token: str, conversation_id: int):
    data = api.conversation_messages(token, conversation_id)
    st.session_state.history = [item_from_message(m) for m in data["messages"]]
    st.session_state.conversation_id = conversation_id
    st.session_state.conversation_status = data["status"]
    st.session_state.conversation_title = data.get("title")
    st.session_state.pending = False
    st.session_state.agent_handling = data["status"] == "escalated"
    ids = [m.get("id") or 0 for m in data["messages"]]
    st.session_state.setdefault("seen", {})[conversation_id] = max(ids, default=0)   # opening a chat reads it


def reset_chat():
    st.session_state.history, st.session_state.conversation_id = [], None
    st.session_state.pending, st.session_state.agent_handling = False, False
    st.session_state.conversation_status = None
    st.session_state.conversation_title = None


def meta_line(item: dict, answered: bool, waiting_for_agent: bool) -> str:
    """The small grey line under a message: who, when, and its state."""
    parts = []
    sender = item.get("sender", "user" if item["role"] == "user" else "assistant")
    when = ui.clock(item.get("at"))
    if sender == "user":
        parts.append("<b>You</b>")
        if when:
            parts.append(when)
        if waiting_for_agent:
            parts.append('<span class="wait">● Waiting for an agent</span>')
        elif answered:
            parts.append('<span class="ok">✓✓ Answered</span>')
        else:
            parts.append("✓ Sent")
    elif sender == "agent":
        parts.append("<b>Human agent</b>")
        if when:
            parts.append(when)
    else:
        meta = item.get("meta") or {}
        parts.append("<b>Assistant</b>")
        if when:
            parts.append(when)
        if meta.get("latency_ms"):
            parts.append(f"replied in {meta['latency_ms'] / 1000:.1f}s")
        if meta.get("intent") and meta["intent"] not in ("chitchat",):
            parts.append(escape(nice(meta["intent"])))
        if meta.get("grounded"):
            parts.append('<span class="ok">✓ From company SOPs</span>')
    return f'<div class="msg-meta">{" · ".join(parts)}</div>'


def sources_row(token: str, sources: list[dict], key: str):
    """One small button per SOP the answer came from. Clicking it shows the SOP itself."""
    st.html('<div class="label-sm">Sources</div>')
    cols = st.columns(len(sources[:4]) + 1)
    for i, s in enumerate(sources[:4]):
        with cols[i].popover(f"{s['sop_id']} · {s['title']}", icon=":material/description:"):
            st.caption(f"{s['sop_id']} · {s['title']}")
            try:
                st.markdown(sop_text(token, s["sop_id"]))
            except api.ApiError as exc:
                show_error(exc)


def answer_actions(token: str, item: dict, idx: int):
    """Thumbs up or down on one answer, saved to the backend, plus the technical details."""
    meta = item.get("meta") or {}
    mid = meta.get("message_id") or item.get("id")
    up, down, details, _ = st.columns([0.6, 0.6, 1.2, 6], gap="small")
    if mid:
        vote = item.get("feedback")
        if up.button("👍" if vote is not True else "👍 ✓", key=f"rate_up_{mid}_{idx}", type="tertiary", help="Helpful"):
            rate(token, item, mid, True)
        if down.button("👎" if vote is not False else "👎 ✓", key=f"rate_down_{mid}_{idx}", type="tertiary", help="Not helpful"):
            rate(token, item, mid, False)
    with details.popover("Details", type="tertiary"):
        st.json({k: meta[k] for k in ("intent", "confidence", "route", "tool", "tool_source", "grounded",
                                      "guardrail_flags", "latency_ms") if k in meta})


def rate(token: str, item: dict, mid: int, helpful: bool):
    try:
        api.rate_answer(token, mid, helpful)
    except api.ApiError as exc:
        show_error(exc)
        return
    item["feedback"] = helpful
    st.toast("Thanks for the feedback." if helpful else "Thanks. We'll use this to improve the answers.")
    st.rerun()


def related_row(item: dict) -> str | None:
    """Other SOPs the search found, offered as one-click follow-up questions. Returns the picked question."""
    related = (item.get("meta") or {}).get("related") or []
    if not related:
        return None
    st.html('<div class="label-sm">Related</div>')
    picked = None
    cols = st.columns(min(len(related), 3))
    for i, r in enumerate(related):
        if cols[i % len(cols)].button(r["title"], key=f"rel_{item.get('id') or 'x'}_{len(st.session_state.history)}_{i}", width="stretch"):
            picked = f"Tell me about {r['title']}"
    return picked


def render_message(token: str, item: dict, idx: int, answered: bool, waiting: bool, last: bool) -> str | None:
    picked = None
    avatar = ":material/support_agent:" if item.get("sender") == "agent" else None   # a person, not the bot
    with st.chat_message(item["role"], avatar=avatar):
        if item.get("label"):
            st.caption(item["label"])
        st.markdown(item["content"])
        st.html(meta_line(item, answered, waiting))
        meta = item.get("meta")
        if meta and item.get("sender", "assistant") == "assistant":
            if meta.get("ticket_key"):
                st.success(f"Ticket {meta['ticket_key']} created. An agent will pick it up.", icon=":material/confirmation_number:")
            if meta.get("sources"):
                sources_row(token, meta["sources"], key=str(item.get("id") or idx))
            answer_actions(token, item, idx)
            if last:
                picked = related_row(item)
    return picked


def send(token: str, text: str):
    now = datetime.now().astimezone().isoformat()
    user_item = {"role": "user", "sender": "user", "content": text, "at": now}
    st.session_state.history.append(user_item)
    with st.chat_message("user"):
        st.markdown(text)
        st.html(meta_line(user_item, answered=False, waiting_for_agent=False))
    with st.chat_message("assistant"):
        typing = st.empty()
        typing.html(ui.TYPING)
        try:
            resp = api.chat(token, text, st.session_state.conversation_id)
        except api.ApiError as exc:
            typing.empty()
            show_error(exc)
            return False
        typing.empty()
        st.session_state.conversation_id = resp["conversation_id"]
        st.session_state.pending = resp["pending_confirmation"]
        st.session_state.agent_handling = bool(resp.get("agent_handling"))
        if resp.get("escalated") or resp.get("agent_handling"):
            st.session_state.conversation_status = "escalated"
        if resp.get("agent_handling"):
            st.info("A human agent is handling this chat. They will reply here.", icon=":material/support_agent:")
            return True
        if STREAM_DELAY > 0:
            st.write_stream(typewriter(resp["reply"]))
        else:
            st.markdown(resp["reply"])
    st.session_state.history.append({
        "role": "assistant", "sender": "assistant", "content": resp["reply"], "id": resp.get("message_id"),
        "at": datetime.now().astimezone().isoformat(), "feedback": None, "meta": resp})
    if resp.get("message_id"):
        st.session_state.setdefault("seen", {})[resp["conversation_id"]] = resp["message_id"]
    return True


def transcript(user: dict) -> str:
    lines = [f"# IT Helpdesk chat", f"{user['name']} ({user['employee_id']}) · {datetime.now():%Y-%m-%d %H:%M}", ""]
    for item in st.session_state.history:
        who = "You" if item["role"] == "user" else (item.get("label") or "Assistant")
        lines.append(f"**{who}:** {item['content']}")
        sources = (item.get("meta") or {}).get("sources") or []
        if sources:
            lines.append("Sources: " + ", ".join(f"{s['sop_id']} {s['title']}" for s in sources))
        lines.append("")
    return "\n".join(lines)


def welcome() -> str | None:
    """Empty-chat screen: a greeting and one-click suggestions. Returns the picked suggestion, if any."""
    st.html(f'<div class="welcome">{ui.logo(44)}<h3>How can I help?</h3>'
            '<p>Ask about passwords, VPN, Wi-Fi, email, printers or security. Answers come from company '
            'procedures, and I can reset your password or open a ticket.</p></div>')
    picked = None
    cols = st.columns(3)
    for i, (_icon, text) in enumerate(SUGGESTIONS):
        if cols[i % 3].button(text, key=f"suggest_{i}", width="stretch"):
            picked = text
    return picked


def last_answer_meta() -> dict | None:
    if not st.session_state.history:
        return None
    last = st.session_state.history[-1]
    return last.get("meta") if last["role"] == "assistant" and last.get("sender", "assistant") == "assistant" else None


@st.fragment(run_every=POLL_SECONDS)
def agent_reply_watcher(token: str):
    """Runs on its own timer while a human agent handles the chat. When the agent has written something
    that is not on screen yet (or has closed the chat), it loads the conversation and redraws the page."""
    cid = st.session_state.get("conversation_id")
    if cid is None:
        return
    try:
        data = api.conversation_messages(token, cid)
    except api.ApiError:
        return   # try again on the next tick
    on_screen = sum(1 for item in st.session_state.history if item.get("label") == "Human agent")
    from_agent = sum(1 for m in data["messages"] if m["sender"] == "agent")
    if from_agent > on_screen or data["status"] != "escalated":
        if from_agent > on_screen:
            st.toast("A human agent replied.", icon=":material/support_agent:")
        load_conversation(token, cid)
        st.rerun()


# ---- the chat list in the sidebar

def conversation_state(c: dict) -> tuple[str, str]:
    """(label, colour) for the chat list: who answered last, or what the chat is waiting for."""
    last = c.get("last_sender")
    if c.get("status") == "resolved":
        return "Resolved", "#0a8f1f"
    if c.get("status") == "escalated":
        if last == "agent":
            return "Agent replied", "#4f46e5"
        return "Waiting for agent", "#b45309"
    if last == "assistant":
        return "AI replied", "#257de0"
    if last == "agent":
        return "Agent replied", "#4f46e5"
    if last == "user":
        return "No reply yet", "#a1a1aa"
    return "Empty", "#a1a1aa"


def is_unread(c: dict, seen: dict, current: int | None) -> bool:
    return (c["id"] != current and c.get("last_sender") in ("assistant", "agent")
            and (c.get("last_message_id") or 0) > seen.get(c["id"], 0))


@st.fragment(run_every=LIST_POLL_SECONDS)
def conversation_list(token: str, staff: bool):
    """Past chats with what happened last. Checks by itself, so a reply in another chat shows up as 'New'."""
    try:
        convs = api.conversations(token, mine=staff)
    except api.ApiError:
        convs = []
    seen = st.session_state.get("seen")
    if seen is None:   # first look this session: everything already there counts as read
        seen = st.session_state.seen = {c["id"]: c.get("last_message_id") or 0 for c in convs}
    current = st.session_state.get("conversation_id")
    notified = st.session_state.setdefault("notified", set())

    query = st.text_input("Search chats", key="conv_search", placeholder="Search chats", label_visibility="collapsed")
    shown = [c for c in convs if not query or query.lower() in (c.get("title") or c.get("preview") or "").lower()]
    unread = [c for c in convs if is_unread(c, seen, current)]
    st.caption(f"{len(unread)} new repl{'y' if len(unread) == 1 else 'ies'}" if unread else
               (f"{len(convs)} chat{'s' if len(convs) != 1 else ''}" if convs else "No chats yet"))

    for c in unread:   # one toast per new reply
        marker = (c["id"], c.get("last_message_id"))
        if marker not in notified:
            notified.add(marker)
            who = "An agent" if c.get("last_sender") == "agent" else "The assistant"
            st.toast(f"{who} replied: {c.get('preview') or 'chat'}", icon=":material/mark_chat_unread:")

    for c in shown[:30]:
        label, color = conversation_state(c)
        new = is_unread(c, seen, current)
        with st.container(key=f"convrow_{c['id']}"):
            title = c.get("title") or c.get("preview") or "New chat"
            if st.session_state.get("renaming") == c["id"]:
                with st.form(f"rename_form_{c['id']}", border=False):
                    new_title = st.text_input("Chat title", value=c.get("title") or (c.get("preview") or ""), max_chars=80,
                                              label_visibility="collapsed", placeholder="Chat title (empty = first message)")
                    save, cancel = st.columns(2)
                    do_save = save.form_submit_button("Save", type="primary", width="stretch")
                    do_cancel = cancel.form_submit_button("Cancel", width="stretch")
                if do_save or do_cancel:
                    st.session_state.renaming = None
                    if do_save:
                        try:
                            saved = api.rename_conversation(token, c["id"], new_title)
                            if c["id"] == current:
                                st.session_state.conversation_title = saved["title"]
                        except api.ApiError as exc:
                            show_error(exc)
                    st.rerun()
                continue
            name_col, menu_col = st.columns([8, 1.3], vertical_alignment="center", gap="small")
            if name_col.button(("**" + title + "**") if new else title, key=f"conv_{c['id']}", width="stretch",
                               help=f"#{c['id']} · {label}" + (f" · {c['ticket_key']}" if c.get("ticket_key") else "")):
                load_conversation(token, c["id"])
                st.rerun()
            with menu_col.popover(":material/more_horiz:", key=f"menu_{c['id']}", width="stretch"):
                if st.button("Rename", key=f"rename_{c['id']}", icon=":material/edit:", width="stretch"):
                    st.session_state.renaming = c["id"]
                    st.rerun()
            st.html(f'<div class="conv-meta{" conv-active" if c["id"] == current else ""}">'
                    f'<span class="dot" style="background:{color}"></span>{escape(label)}'
                    + (' <span class="new">New</span>' if new else "")
                    + f'<span class="when">{escape(ui.ago(c.get("last_message_at") or c.get("started_at")))}</span></div>')


def chat_header(user: dict):
    cid = st.session_state.conversation_id
    status = st.session_state.get("conversation_status")
    first = next((i["content"] for i in st.session_state.history if i["role"] == "user"), None)
    left, right = st.columns([5, 1.4], vertical_alignment="center")
    custom = st.session_state.get("conversation_title")
    if cid is None:
        left.html('<div class="chat-head">New chat</div>')
    else:
        title = escape((custom or first or "Chat")[:70])
        badge = ui.status_badge(status) if status else ""
        left.html(f'<div class="chat-head"><span>#{cid} · {title}</span>{badge}</div>')
    if st.session_state.history:
        right.download_button("Transcript", transcript(user), file_name="helpdesk-chat.md", mime="text/markdown",
                              key="download_chat", icon=":material/download:", width="stretch")


def chat_view(user: dict):
    token = user["token"]
    for key, default in (("history", []), ("conversation_id", None), ("pending", False),
                         ("agent_handling", False), ("conversation_status", None),
                         ("conversation_title", None)):
        st.session_state.setdefault(key, default)

    st.title("IT Helpdesk Assistant")

    with st.sidebar:
        st.divider()
        if st.button("New chat", key="new_chat", width="stretch", icon=":material/edit_square:"):
            reset_chat()
            st.rerun()
        conversation_list(token, staff=user["role"] != "employee")

    chat_header(user)

    quick = None
    if not st.session_state.history:
        quick = welcome()

    history = st.session_state.history
    agent_waiting = st.session_state.agent_handling and not any(i.get("sender") == "agent" for i in history)
    for idx, item in enumerate(history):
        later = history[idx + 1:]
        answered = any(i["role"] == "assistant" for i in later)
        waiting = item["role"] == "user" and not answered and st.session_state.get("conversation_status") == "escalated"
        picked = render_message(token, item, idx, answered, waiting,
                                last=idx == len(history) - 1 and st.session_state.get("conversation_status") != "escalated")
        quick = quick or picked

    escalated = st.session_state.get("conversation_status") == "escalated"
    if escalated and not st.session_state.agent_handling:
        ticket = next((i["meta"].get("ticket_key") for i in reversed(history) if (i.get("meta") or {}).get("ticket_key")), None)
        st.html('<div class="banner"><span class="live"></span>Waiting for a human agent'
                + (f" · ticket {escape(ticket)}" if ticket else "")
                + '. Their reply will appear here, and the chat list marks it as new.</div>')
    if st.session_state.agent_handling:
        st.info("A human agent is handling this chat. Their replies appear here as soon as they write."
                if not agent_waiting else
                "A human agent is handling this chat. You'll see their reply here; there's no need to refresh.",
                icon=":material/support_agent:")
        if st.button("Check for agent replies", key="refresh_chat", icon=":material/refresh:", type="tertiary"):
            load_conversation(token, st.session_state.conversation_id)
            st.rerun()
        agent_reply_watcher(token)   # also checks by itself every few seconds

    if st.session_state.pending:
        yes_col, no_col, _ = st.columns([1, 1, 4])
        if yes_col.button("Yes, go ahead", key="quick_yes", type="primary", width="stretch"):
            quick = "yes"
        if no_col.button("No, cancel", key="quick_no", width="stretch"):
            quick = "no"
    else:
        meta = last_answer_meta()
        if meta and meta.get("grounded") and not st.session_state.agent_handling and not escalated:
            st.html('<div class="label-sm">Did this solve your problem?</div>')
            good, bad, _ = st.columns([1, 1, 3])
            if good.button("Yes, it's fixed", key="fb_yes", width="stretch", icon=":material/check:"):
                quick = RESOLVED_TEXT
            if bad.button("Still not working", key="fb_no", width="stretch", icon=":material/close:"):
                quick = UNRESOLVED_TEXT

    prompt = st.chat_input("Describe your IT problem…")
    text = prompt or quick
    if text and send(token, text):
        st.rerun()   # redraw so the buttons and indicators match the new state


# ------------------------------------------------------------------ agent queue

def ticket_card(ticket: dict) -> str:
    def when(value):
        return escape(str(value or "—")[:16].replace("T", " "))

    return f"""
<div class="card" style="margin:.4rem 0 1rem">
  <div class="ticket-head">
    <span class="key">{escape(ticket['ticket_key'])}</span>
    {ui.priority_badge(ticket['priority'])} {ui.status_badge(ticket['status'])}
  </div>
  <div style="font-size:1.1rem;font-weight:700;margin-top:10px">{escape(ticket['title'])}</div>
  <div class="ticket-meta">
    <div>Requester<b>{escape(ticket.get('requester') or '—')}</b></div>
    <div>Assigned to<b>{escape(str(ticket.get('assigned_to') or 'Unassigned'))}</b></div>
    <div>Created<b>{when(ticket.get('created_at'))}</b></div>
    <div>Resolved<b>{when(ticket.get('resolved_at'))}</b></div>
  </div>
</div>"""


@st.fragment(run_every=POLL_SECONDS)
def conversation_panel(token: str, cid: int):
    """The chat transcript. It refreshes by itself, so the employee's new messages show up without a click.
    The reply form stays outside it, so text being typed is not lost when it refreshes."""
    try:
        data = api.conversation_messages(token, cid)
    except api.ApiError as exc:
        return show_error(exc)
    names = {"user": "Employee", "assistant": "Assistant", "agent": "Agent"}
    for m in data["messages"]:
        role = "user" if m["sender"] == "user" else "assistant"
        with st.chat_message(role, avatar=":material/support_agent:" if m["sender"] == "agent" else None):
            st.caption(names.get(m["sender"], m["sender"]))
            st.markdown(m["content"])
            st.html(f'<div class="msg-meta">{escape(ui.clock(m.get("created_at")))}</div>')
    if data["messages"] and data["messages"][-1]["sender"] == "user" and data["status"] == "escalated":
        st.html('<div class="banner"><span class="live"></span>The employee is waiting for your reply.</div>')


def agent_view(user: dict):
    token = user["token"]
    st.title("Agent queue")
    ui.subtitle("Tickets sorted by priority. Claim one, talk to the employee, and close it out.")

    left, right = st.columns([2, 1], vertical_alignment="bottom")
    # "active" is the default, so a ticket does not vanish from the list the moment you claim it
    status = left.selectbox("Show tickets", ["active", "open", "in_progress", "resolved", "closed", "all"],
                            key="ticket_filter")
    if right.button("Refresh", key="refresh_queue", width="stretch", icon=":material/refresh:"):
        st.rerun()

    try:
        all_rows = api.tickets(token)
    except api.ApiError as exc:
        return show_error(exc)

    try:   # who wrote last in each ticket's chat: the employee means it is the agent's turn
        chats = {c["id"]: c for c in api.conversations(token)}
    except api.ApiError:
        chats = {}
    for t in all_rows:   # only escalated chats take agent replies, so only those can wait for one
        chat = chats.get(t.get("conversation_id")) or {}
        t["needs_reply"] = (t["status"] in ("open", "in_progress") and chat.get("status") == "escalated"
                            and chat.get("last_sender") == "user")

    active = [t for t in all_rows if t["status"] in ("open", "in_progress")]
    st.html(ui.stat_cards([
        ("", "Needs a reply", sum(t["needs_reply"] for t in active)),
        ("", "Urgent (P1–P2)", sum(t["priority"] in ("P1", "P2") for t in active)),
        ("", "Unassigned", sum(not t.get("assigned_to") for t in active)),
        ("", "In progress", sum(t["status"] == "in_progress" for t in all_rows)),
    ]))

    if status == "active":
        rows = active
    elif status != "all":
        rows = [t for t in all_rows if t["status"] == status]
    else:
        rows = list(all_rows)
    rows.sort(key=lambda t: (PRIORITY_ORDER.get(t["priority"], 9), t["id"]))
    if not rows:
        st.info("No tickets with this status.")
        return

    table = pd.DataFrame(rows)[["ticket_key", "priority", "title", "requester", "status", "assigned_to", "needs_reply"]]
    table["needs_reply"] = table["needs_reply"].map({True: "● Needs reply", False: ""})
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "needs_reply": st.column_config.TextColumn("Chat", width="small"),
        "ticket_key": st.column_config.TextColumn("Ticket", width="small"),
        "priority": st.column_config.TextColumn("Priority", width="small"),
        "title": st.column_config.TextColumn("Title", width="large"),
        "requester": "Requester", "status": "Status", "assigned_to": "Assigned to",
    })

    key = st.selectbox("Open a ticket", [t["ticket_key"] for t in rows], key="ticket_pick")
    ticket = next(t for t in rows if t["ticket_key"] == key)
    st.html(ticket_card(ticket))

    buttons = st.columns(4)
    try:
        if buttons[0].button("Assign to me", key="assign_me", width="stretch"):
            api.update_ticket(token, ticket["id"], assign_to_me=True)
            st.rerun()
        if buttons[1].button("Resolve", key="resolve", width="stretch", type="primary"):
            api.update_ticket(token, ticket["id"], status="resolved")
            st.rerun()
        if buttons[2].button("Close", key="close", width="stretch"):
            api.update_ticket(token, ticket["id"], status="closed")
            st.rerun()
        if buttons[3].button("Reopen", key="reopen", width="stretch"):
            api.update_ticket(token, ticket["id"], status="in_progress")
            st.rerun()
    except api.ApiError as exc:
        show_error(exc)

    cid = ticket["conversation_id"]
    if cid is None:
        return st.caption("This ticket has no chat.")

    st.subheader("Conversation")
    conversation_panel(token, cid)

    with st.form(f"reply_{cid}", clear_on_submit=True):
        reply = st.text_area("Reply to the employee", key=f"reply_text_{cid}", placeholder="Type your reply…")
        if st.form_submit_button("Send reply", type="primary") and reply.strip():
            try:
                api.agent_reply(token, cid, reply.strip())
                st.rerun()
            except api.ApiError as exc:
                show_error(exc)


# ------------------------------------------------------------------ dashboard

def pct(value):
    return "n/a" if value is None else f"{value:.0%}"


def _chart_style(chart: alt.Chart, height: int = 240) -> alt.Chart:
    """Dark, recessive axes and grid so the data marks carry the colour."""
    return (chart.properties(height=height, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor=ui.TEXT_MUTED, titleColor=ui.TEXT_MUTED, gridColor=ui.GRID,
                            domainColor=ui.GRID, tickColor=ui.GRID, labelFont="Inter", titleFont="Inter")
            .configure_legend(labelColor=ui.TEXT, titleColor=ui.TEXT_MUTED))


def messages_chart(rows: list[dict]):
    df = pd.DataFrame(rows)
    df["day"] = pd.to_datetime(df["day"])
    base = alt.Chart(df).encode(x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", grid=False)))
    area = base.mark_area(
        line={"color": ui.SERIES, "strokeWidth": 2}, interpolate="monotone",
        color=alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                           stops=[alt.GradientStop(color="rgba(51,140,237,0.02)", offset=0),
                                  alt.GradientStop(color="rgba(51,140,237,0.45)", offset=1)]),
    ).encode(y=alt.Y("messages:Q", title=None))
    hover = alt.selection_point(fields=["day"], nearest=True, on="pointerover", empty=False)
    points = base.mark_circle(size=90, color=ui.SERIES, stroke=ui.SURFACE, strokeWidth=2).encode(
        y="messages:Q",
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("day:T", title="Day", format="%b %d"), alt.Tooltip("messages:Q", title="Messages")],
    ).add_params(hover)
    rule = base.mark_rule(color=ui.TEXT_MUTED, strokeDash=[3, 3]).encode(
        opacity=alt.condition(hover, alt.value(0.6), alt.value(0))).transform_filter(hover)
    st.altair_chart(_chart_style(area + rule + points), width="stretch")


def bar_chart(series: dict, label: str, colors: dict | None = None, sort_desc: bool = True):
    df = pd.DataFrame({"name": list(series), "count": list(series.values())})
    df["label"] = df["name"].map(nice) if not colors else df["name"]
    order = df.sort_values("count", ascending=not sort_desc)["label"].tolist() if sort_desc else df["label"].tolist()
    color = (alt.Color("name:N", scale=alt.Scale(domain=list(colors), range=list(colors.values())), legend=None)
             if colors else alt.value(ui.SERIES))
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=4, height={"band": 0.62}).encode(
        y=alt.Y("label:N", sort=order, title=None, axis=alt.Axis(grid=False, labelLimit=160)),
        x=alt.X("count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
        color=color,
        tooltip=[alt.Tooltip("label:N", title=label), alt.Tooltip("count:Q", title="Count")],
    )
    text = chart.mark_text(align="left", dx=6, fontWeight=600).encode(text="count:Q", color=alt.value(ui.TEXT))
    st.altair_chart(_chart_style(chart + text, height=max(120, 38 * len(df))), width="stretch")


def section(title: str):
    st.subheader(title, anchor=False)


def dashboard_view(user: dict):
    token = user["token"]
    st.title("Dashboard")
    ui.subtitle("How the assistant is doing: deflection, escalations, speed and safety.")
    if st.button("Refresh", key="refresh_dashboard", icon=":material/refresh:"):
        st.rerun()
    try:
        m = api.metrics(token)
    except api.ApiError as exc:
        return show_error(exc)

    fb = m.get("answer_feedback") or {}
    a, b, c, d, hf = st.columns(5)
    hf.metric("Helpful answers", pct(fb.get("helpful_rate")),
              help=f"Thumbs up on answers: {fb.get('helpful', 0)} up, {fb.get('not_helpful', 0)} down.")
    a.metric("Conversations", m["conversations"])
    b.metric("Ticket deflection", pct(m["deflection_rate"]),
             help="Chats the assistant resolved: the user said thanks and no ticket or agent was needed.")
    c.metric("Escalation rate", pct(m["escalation_rate"]))
    d.metric("MTTR (minutes)", "n/a" if m["mttr_minutes"] is None else m["mttr_minutes"],
             help="Mean time from ticket creation to resolution.")

    e, f, g, h, rated = st.columns(5)
    rated.metric("Answers rated", fb.get("helpful", 0) + fb.get("not_helpful", 0))
    lat = m["latency_ms"]
    e.metric("Avg latency (ms)", lat["avg"] if lat["avg"] is not None else "n/a")
    f.metric("p95 latency (ms)", lat["p95"] if lat["p95"] is not None else "n/a")
    g.metric("Tickets", m["tickets"]["total"])
    h.metric("Blocked messages", m["guardrail_blocks"])

    left, right = st.columns(2, gap="large")
    with left:
        with st.container(border=True):
            section("Messages per day")
            if m["messages_per_day"]:
                messages_chart(m["messages_per_day"])
            else:
                st.caption("No messages yet.")
        with st.container(border=True):
            section("Tickets by priority")
            if m["tickets"]["by_priority"]:
                by_priority = {p: m["tickets"]["by_priority"][p] for p in sorted(m["tickets"]["by_priority"])}
                bar_chart(by_priority, "Priority", colors={p: ui.PRIORITY_COLORS.get(p, ui.SERIES) for p in by_priority},
                          sort_desc=False)
            else:
                st.caption("No tickets yet.")
    with right:
        with st.container(border=True):
            section("What people ask about")
            if m["intents"]:
                bar_chart(m["intents"], "Intent")
            else:
                st.caption("No messages yet.")
        with st.container(border=True):
            section("Tool calls")
            if m["tool_calls"]:
                st.dataframe(pd.DataFrame(m["tool_calls"]), hide_index=True, width="stretch")
            else:
                st.caption("No tool calls yet.")

    section("Latest audit log")
    try:
        logs = api.audit_logs(token, 30)
        if logs:
            st.dataframe(pd.DataFrame(logs)[["created_at", "action", "entity_type", "entity_id", "user_id"]],
                         hide_index=True, width="stretch")
    except api.ApiError as exc:
        show_error(exc)

    with st.expander("Mock email outbox (demo)"):
        st.caption("The email service is mocked. Password reset links appear here instead of in a real inbox.")
        try:
            mails = api.outbox(token)
        except api.ApiError as exc:
            show_error(exc)
        else:
            if not mails:
                st.caption("No emails sent yet.")
            for mail in mails[:5]:
                st.markdown(f"**To {mail['to']}** · {mail['subject']} · {mail['sent_at']}")
                st.code(mail["link"], language=None)


# ------------------------------------------------------------------ reports

STATUS_CHOICES = {"Open": "open", "In progress": "in_progress", "Resolved": "resolved", "Closed": "closed"}


def reports_view(user: dict):
    token = user["token"]
    st.title("Reports")
    ui.subtitle("Download a PDF of the helpdesk numbers, tickets and audit log to share or print.")

    try:
        m = api.metrics(token)
        tickets = api.tickets(token)
    except api.ApiError as exc:
        return show_error(exc)

    with st.container(border=True):
        st.subheader("What to include", anchor=False)
        sections = st.multiselect("Sections", list(report_pdf.ALL_SECTIONS), default=list(report_pdf.ALL_SECTIONS),
                                  key="report_sections")
        left, right = st.columns(2)
        statuses = left.multiselect("Tickets to list", list(STATUS_CHOICES), default=["Open", "In progress"],
                                    key="report_statuses", disabled="Tickets" not in sections)
        audit_count = right.slider("Audit log entries", 10, 200, 50, step=10, key="report_audit",
                                   disabled="Audit log" not in sections)

    logs = []
    if "Audit log" in sections:
        try:
            logs = api.audit_logs(token, audit_count)
        except api.ApiError as exc:
            show_error(exc)

    chosen = [STATUS_CHOICES[s] for s in statuses]
    listed = sum(t["status"] in chosen for t in tickets)
    st.html(ui.stat_cards([
        ("", "Sections", len(sections)),
        ("", "Conversations", m["conversations"]),
        ("", "Tickets listed", listed if "Tickets" in sections else 0),
        ("", "Audit entries", len(logs)),
    ]))

    if not sections:
        st.info("Pick at least one section to build a report.")
        return

    now = datetime.now()
    try:
        pdf = report_pdf.build_report(m, tickets, logs, sections=sections, generated_by=user["name"],
                                      generated_at=now, ticket_statuses=tuple(chosen))
    except Exception as exc:   # a bad value in the data should not take the page down
        st.error(f"Could not build the PDF: {exc}")
        return

    st.download_button("Download PDF report", pdf, file_name=f"helpdesk-report-{now:%Y-%m-%d}.pdf",
                       mime="application/pdf", key="download_report", type="primary", width="stretch")
    st.caption(f"{len(pdf) / 1024:.0f} KB · sections: {', '.join(sections)}")


# ------------------------------------------------------------------ knowledge base

def kb_cards(docs: list[dict]) -> str:
    cells = []
    for i, d in enumerate(docs):
        state = (ui.badge("indexed", "#0aac23") if d.get("indexed_at") else ui.badge("not indexed", "#fbb315"))
        cells.append(
            f'<div class="card kb-card" style="animation-delay:{min(i, 12) * 0.03:.2f}s">'
            f'<div class="id">{escape(d["sop_id"])} · {escape(d.get("category") or "")}</div>'
            f'<div class="t">{escape(d["title"])}</div>{state}</div>')
    return f'<div class="kb-grid">{"".join(cells)}</div>'


NEW_CATEGORY = "New category…"
SOP_TEMPLATE = "Steps:\n1. \n2. \n\nNotes:\n- "


def show_sop_result(result: dict, verb: str):
    """Tell the admin what happened, including the case where the file was saved but not indexed."""
    if result.get("indexed"):
        st.success(f"{verb} {result['sop_id']} · {result['title']}. It is indexed, so the assistant can use it now.", icon=":material/check_circle:")
    else:
        st.warning(f"{verb} {result['sop_id']} · {result['title']}. "
                   f"{result.get('warning', 'It is not indexed yet. Click Re-index.')}", icon=":material/warning:")


def add_sop_form(token: str, categories: list[str]):
    n = st.session_state.get("sop_form_n", 0)   # a new number gives empty fields after a successful save
    notice = st.session_state.pop("sop_added", None)
    if notice:
        show_sop_result(notice, "Added")
    with st.expander("Add a new SOP", expanded=False, icon=":material/add:"):
        title = st.text_input("Title", key=f"sop_title_{n}", max_chars=150, placeholder="Zebra Badge Printer Offline")
        pick = st.selectbox("Category", categories + [NEW_CATEGORY], key=f"sop_cat_{n}")
        category = pick
        if pick == NEW_CATEGORY:
            category = st.text_input("New category name", key=f"sop_newcat_{n}", max_chars=100)
        a, b = st.columns(2)
        applies_to = a.text_input("Applies to (optional)", key=f"sop_applies_{n}", max_chars=200,
                                  placeholder="All CapstoneCompany employees")
        escalation = b.text_input("Escalation (optional)", key=f"sop_escalate_{n}", max_chars=200,
                                  placeholder="Only if the steps below fail.")
        body = st.text_area("Content (Markdown)", key=f"sop_body_{n}", height=240, value=SOP_TEMPLATE,
                            help="Write the steps as a numbered list. Do not put passwords, codes or card numbers in an SOP.")
        st.caption("The SOP gets the next free ID and is saved in the kb folder, then indexed right away.")
        if st.button("Save SOP", key=f"sop_save_{n}", type="primary"):
            if not title.strip() or not category.strip() or not body.strip() or body.strip() == SOP_TEMPLATE.strip():
                st.error("Enter a title, a category and the content.")
                return
            try:
                with st.spinner("Saving and indexing..."):
                    created = api.kb_create(token, title.strip(), category.strip(), body, applies_to.strip(),
                                            escalation.strip())
            except api.ApiError as exc:
                return show_error(exc)
            st.session_state["sop_added"] = created
            st.session_state["sop_form_n"] = n + 1
            st.rerun()


def edit_sop_box(token: str, sop_id: str, text: str):
    notice = st.session_state.pop("sop_edited", None)
    if notice:
        show_sop_result(notice, "Saved")
    with st.expander(f"Edit {sop_id}", expanded=False, icon=":material/edit:"):
        st.caption(f"Keep the first line (the title, starting with #) and the line 'SOP ID: {sop_id}'. "
                   "Saving re-indexes this SOP.")
        edited = st.text_area("SOP text", value=text, height=360, key=f"sop_edit_{sop_id}")
        if st.button("Save changes", key=f"sop_edit_save_{sop_id}", type="primary"):
            if edited.strip() == text.strip():
                st.info("Nothing changed.")
                return
            try:
                with st.spinner("Saving and indexing..."):
                    saved = api.kb_update(token, sop_id, edited)
                    sop_text.clear()   # the chat's source preview must show the new text
            except api.ApiError as exc:
                return show_error(exc)
            st.session_state["sop_edited"] = saved
            st.session_state.pop(f"sop_edit_{sop_id}", None)   # show the saved text next time
            st.rerun()


def delete_sop_box(token: str, sop_id: str):
    with st.expander(f"Delete {sop_id}", expanded=False, icon=":material/delete:"):
        try:
            refs = api.kb_references(token, sop_id)["referenced_by"]
        except api.ApiError as exc:
            return show_error(exc)
        st.caption("The file is moved to kb/.deleted/, not erased, so it can be restored. "
                   "Past chats that cited it keep their history.")
        if refs:
            st.warning("These SOPs still mention " + sop_id + ": "
                       + ", ".join(r["sop_id"] for r in refs) + ". Edit them after deleting.", icon=":material/warning:")
        st.warning("Test questions in your evaluation set that expect this SOP will fail after it is gone.", icon=":material/science:")
        sure = st.checkbox(f"I understand that the assistant will stop using {sop_id}", key=f"sop_del_ok_{sop_id}")
        if st.button("Delete SOP", key=f"sop_del_{sop_id}", disabled=not sure, type="primary"):
            try:
                with st.spinner("Deleting..."):
                    done = api.kb_delete(token, sop_id)
                    sop_text.clear()
            except api.ApiError as exc:
                return show_error(exc)
            st.session_state["sop_deleted"] = done
            st.session_state.pop("sop_pick", None)       # the preview list no longer has this SOP
            st.session_state.pop(f"sop_del_ok_{sop_id}", None)
            st.rerun()


def kb_view(user: dict):
    token = user["token"]
    st.title("Knowledge base")
    try:
        docs = api.kb_list(token)
    except api.ApiError as exc:
        return show_error(exc)

    pending = sum(1 for d in docs if not d["indexed_at"])
    gone = st.session_state.pop("sop_deleted", None)
    if gone:
        st.success(f"Deleted {gone['sop_id']} · {gone['title']}. A copy is kept as {gone['archived_as']}.", icon=":material/delete:")
        if gone.get("warning"):
            st.warning(gone["warning"], icon=":material/warning:")
    st.caption(f"{len(docs)} SOPs, {pending} not indexed yet.")
    if user["role"] == "admin":
        add_sop_form(token, sorted({d.get("category") or "Other" for d in docs}))

    search_col, cat_col = st.columns([2, 1])
    query = search_col.text_input("Search SOPs", key="kb_search", placeholder="Search by ID or title…")
    categories = sorted({d.get("category") or "Other" for d in docs})
    category = cat_col.selectbox("Category", ["All"] + categories, key="kb_category")
    shown = [d for d in docs
             if (category == "All" or (d.get("category") or "Other") == category)
             and (not query or query.lower() in f"{d['sop_id']} {d['title']}".lower())]
    if shown:
        st.html(kb_cards(shown))
    else:
        st.info("No SOP matches that search.")

    col1, col2, _ = st.columns([1, 1, 2])
    if col1.button("Re-index changed SOPs", key="reindex", width="stretch", type="primary"):
        try:
            with st.spinner("Indexing..."):
                st.success(index_summary(api.kb_reindex(token)), icon=":material/check_circle:")
        except api.ApiError as exc:
            show_error(exc)
    if col2.button("Rebuild everything", key="reindex_force", width="stretch"):
        try:
            with st.spinner("Indexing..."):
                st.success(index_summary(api.kb_reindex(token, force=True)), icon=":material/check_circle:")
        except api.ApiError as exc:
            show_error(exc)

    pool = shown or docs
    pick = st.selectbox("Preview an SOP", [f"{d['sop_id']} · {d['title']}" for d in pool], key="sop_pick")
    sop_id = pick.split(" · ")[0]
    try:
        doc = api.kb_doc(token, sop_id)
        with st.container(border=True):
            st.markdown(doc["text"])
    except api.ApiError as exc:
        return show_error(exc)
    if user["role"] == "admin":
        edit_sop_box(token, sop_id, doc["text"])
        delete_sop_box(token, sop_id)


def accounts_view(user: dict):
    token = user["token"]
    st.title("Account Management")
    ui.subtitle("Create, edit and archive accounts for employees, agents and admins.")

    notice = st.session_state.pop("account_created", None)
    if notice:
        st.success(notice, icon=":material/check_circle:")

    section("Create a new account")
    with st.form("new_account", clear_on_submit=False):
        a, b = st.columns(2)
        employee_id = a.text_input("Employee ID", placeholder="E-1002", max_chars=20)
        name = b.text_input("Full name", max_chars=100)
        c, d = st.columns(2)
        email = c.text_input("Email", placeholder="name@capstonecompany.example")
        role = d.selectbox("Role", ["employee", "agent", "admin"])
        e, f = st.columns(2)
        password = e.text_input("Password", type="password", help="At least 10 characters, with a letter and a number.")
        confirm = f.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Create account", type="primary", key="create_account")

    if submitted:
        if not all([employee_id.strip(), name.strip(), email.strip(), password]):
            st.error("Fill in every field.")
        elif password != confirm:
            st.error("The two passwords do not match.")
        else:
            try:
                created = api.create_user(token, employee_id.strip(), name.strip(), email.strip(), role, password)
            except api.ApiError as exc:
                show_error(exc)
            else:
                st.session_state["account_created"] = (
                    f"Created {created['employee_id']} ({created['name']}) as {created['role']}. "
                    "Share the password with them in person; they can sign in now.")
                st.rerun()

    section("Existing accounts")
    try:
        accounts = api.users(token)
    except api.ApiError as exc:
        return show_error(exc)
    show_archived = st.toggle("Show archived accounts", key="show_archived_accounts")
    shown = [a for a in accounts if show_archived or not a.get("archived_at")]
    st.caption(f"{len(shown)} accounts.")

    widths = [1.25, 1.6, 2.85, 0.9, 2.6]   # the last column holds Edit and Archive/Restore side by side
    with st.container(key="accounts_list"):
        head = st.columns(widths, vertical_alignment="center")
        for col, label in zip(head, ["Employee ID", "Name", "Email", "Role", ""]):
            col.markdown(f"**{label}**")
        for a in shown:
            eid = a["employee_id"]
            archived = bool(a.get("archived_at"))
            row = st.columns(widths, vertical_alignment="center")
            row[0].write(eid)
            row[1].write(a["name"] + ("  (archived)" if archived else ""))
            row[2].write(a["email"])
            row[3].write(a["role"])
            edit_col, action_col = row[4].columns(2)
            if edit_col.button("Edit", key=f"edit_{eid}", icon=":material/edit:", width="stretch"):
                edit_account_dialog(token, user["employee_id"], a)
            if archived:
                if action_col.button("Restore", key=f"restore_{eid}", icon=":material/unarchive:", width="stretch"):
                    run_account_action(api.restore_user, token, eid,
                                       f"Restored {eid}. They can sign in again.")
            elif eid != user["employee_id"]:   # you cannot archive yourself
                if action_col.button("Archive", key=f"archive_{eid}", icon=":material/archive:", width="stretch"):
                    run_account_action(api.archive_user, token, eid,
                                       f"Archived {eid}. Their chats and tickets stay, but they can no longer sign in.")


def run_account_action(call, token: str, employee_id: str, message: str):
    try:
        call(token, employee_id)
    except api.ApiError as exc:
        return show_error(exc)
    st.session_state["account_created"] = message
    st.rerun()


@st.dialog("Edit account")
def edit_account_dialog(token: str, my_employee_id: str, account: dict):
    eid = account["employee_id"]
    roles = ["employee", "agent", "admin"]
    st.caption(f"Employee ID: {eid}")
    with st.form(f"edit_account_{eid}", border=False):
        new_name = st.text_input("Full name", value=account["name"], max_chars=100)
        new_email = st.text_input("Email", value=account["email"])
        own = eid == my_employee_id
        new_role = st.selectbox("Role", roles, index=roles.index(account["role"]), disabled=own,
                                help="You cannot change your own role." if own else None)
        c1, c2 = st.columns(2)
        save = c1.form_submit_button("Save changes", type="primary", key="save_account", width="stretch")
        cancel = c2.form_submit_button("Cancel", key="cancel_account", width="stretch")
    if cancel:
        st.rerun()
    if save:
        if not new_name.strip() or not new_email.strip():
            st.error("Name and email cannot be empty.")
            return
        try:
            api.edit_user(token, eid, name=new_name.strip(), email=new_email.strip(), role=new_role)
        except api.ApiError as exc:
            return show_error(exc)
        st.session_state["account_created"] = f"Saved changes to {eid}."
        st.rerun()



def index_summary(result: dict) -> str:
    if not isinstance(result, dict):
        return f"Done: {result}"
    return (f"Done: re-indexed {result.get('indexed', 0)} SOPs, skipped {result.get('skipped', 0)}, "
            f"{result.get('chunks', 0)} chunks written, {result.get('removed', 0)} removed.")


# ------------------------------------------------------------------ sign in

SESSION_KEYS = ("token", "signed_in_as", "view", "history", "conversation_id", "pending", "agent_handling",
                "conversation_status", "conversation_title", "renaming", "seen", "notified", "conv_search")


def sign_out(notice: str | None = None):
    for key in SESSION_KEYS:
        st.session_state.pop(key, None)
    if notice:
        st.session_state["notice"] = notice


def fill_demo(employee_id: str, password: str):
    st.session_state.login_id = employee_id
    st.session_state.login_password = password


def login_view():
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid, st.container(key="centered_login"):
        st.html(f'<div class="login-mark">{ui.logo(44)}</div>')
        st.title("CapstoneCompany IT Helpdesk", anchor=False)
        st.html('<div class="hd-sub" style="text-align:center">Sign in to get help from the IT assistant.</div>')
        notice = st.session_state.pop("notice", None)
        if notice:
            st.warning(notice)
        done = st.session_state.pop("login_success", None)
        if done:
            st.success(done)

        with st.form("login"):
            employee_id = st.text_input("Employee ID", key="login_id", placeholder="e.g. E-1001")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
        if submitted and not (employee_id.strip() and password):
            st.error("Enter your Employee ID and password, or pick a demo account below.")
        elif submitted:
            try:
                result = api.login(employee_id.strip(), password)
            except api.ApiError as exc:
                show_error(exc)
            else:
                st.session_state.token = result["access_token"]
                st.rerun()

        if SHOW_DEMO_LOGINS:
            with st.container(key="demo_box"):   # outlined box around the pre-made accounts
                st.html('<div class="label-sm" style="text-align:center">Demo accounts</div>')
                cols = st.columns(len(DEMO_ACCOUNTS))
                for col, (who, pw, role) in zip(cols, DEMO_ACCOUNTS):
                    col.button(role, key=f"demo_{who}", width="stretch",
                               help=f"Fills in {who}", on_click=fill_demo, args=(who, pw))


def reset_view(reset_token: str):
    """Opened from the link in the reset email: ?reset_token=..."""
    _, mid, _ = st.columns([1, 1.6, 1])
    with mid, st.container(key="centered_reset"):
        st.html(f'<div class="login-mark">{ui.logo(44)}</div>')
        st.title("Choose a new password", anchor=False)
        with st.form("reset"):
            new_password = st.text_input("New password", type="password", key="reset_new")
            confirm = st.text_input("Repeat the new password", type="password", key="reset_confirm")
            submitted = st.form_submit_button("Change password", type="primary", width="stretch")
        st.caption("At least 10 characters, with a letter and a number. The link works once.")
        if submitted:
            if new_password != confirm:
                st.error("The two passwords do not match.")
            else:
                try:
                    api.reset_password(reset_token, new_password)
                except api.ApiError as exc:
                    show_error(exc)
                else:
                    st.query_params.clear()
                    st.session_state["reset_done"] = True   # ignore the old link even if the address bar still has it
                    st.session_state["login_success"] = "Your password was changed. Sign in with the new password."
                    st.rerun()
        if st.button("Back to sign in", key="reset_cancel", type="tertiary", icon=":material/arrow_back:"):
            st.query_params.clear()
            st.session_state["reset_done"] = True
            st.rerun()


# ------------------------------------------------------------------ main

def ai_status() -> tuple[bool, str]:
    """(online, label) for the sidebar: whether the API answers, and which model it uses."""
    try:
        health = api.health()
    except api.ApiError:
        return False, "Assistant offline"
    if not isinstance(health, dict) or health.get("status") != "ok":
        return False, "Assistant offline"
    model = health.get("model")
    return True, f"Assistant online · {model}" if model else "Assistant online"


def sidebar(user: dict, views: list[str]) -> str:
    with st.sidebar:
        st.html(f'<div class="brand">{ui.logo(28)}<div>CapstoneCompany IT<small>Helpdesk</small></div></div>')
        view = st.radio("Go to", views, key="view", label_visibility="collapsed")
    return view


def sidebar_footer(user: dict):
    """Who is signed in, whether the assistant is up, and sign out. Drawn last so it sits under the chat list."""
    with st.sidebar, st.container(key="account_box"):   # ui.py pins this box to the bottom of the sidebar
        st.html(f'<div class="profile"><div class="avatar">{escape(ui.initials(user["name"]))}</div>'
                f'<div><div class="n">{escape(user["name"])}</div><div class="role">{escape(user["role"])}</div></div></div>')
        online, label = ai_status()
        st.html(f'<div class="status{"" if online else " down"}"><span class="dot"></span>{escape(label)}</div>')
        if st.button("Sign out", key="sign_out", width="stretch", icon=":material/logout:"):
            sign_out()
            st.rerun()


def main():
    reset_token = None if st.session_state.get("reset_done") else st.query_params.get("reset_token")
    if reset_token:
        return reset_view(reset_token)

    token = st.session_state.get("token")
    if not token:
        return login_view()

    try:
        user = api.request("GET", "/me", token)
    except api.ApiError as exc:
        if exc.status == 401:   # the token expired or the account no longer exists
            sign_out("Your session ended. Please sign in again.")
            st.rerun()
        return show_error(exc)
    user["token"] = token

    if st.session_state.get("signed_in_as") != user["employee_id"]:   # a different person starts fresh
        st.session_state.signed_in_as = user["employee_id"]
        st.session_state.pop("view", None)   # land on the first screen for the role
        reset_chat()

    view = sidebar(user, VIEWS_BY_ROLE[user["role"]])
    {"Chat": chat_view, "Agent queue": agent_view, "Dashboard": dashboard_view, "Reports": reports_view,
     "Knowledge base": kb_view, "Account Management": accounts_view}[view](user)
    sidebar_footer(user)


main()

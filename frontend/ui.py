"""Look and feel: a minimal light theme, the logo mark, and small HTML building blocks.

Presentation only. Anything a user clicks or types into is a regular Streamlit widget in app.py,
so the behaviour stays testable.
"""
import base64
from datetime import datetime, timezone
from html import escape

import streamlit as st

# Colours shared by the stylesheet and the charts
ACCENT = "#4f46e5"
SERIES = "#257de0"           # single-series charts (dataviz reference blue, light step)
SURFACE = "#ffffff"
TEXT = "#18181b"
TEXT_MUTED = "#71717a"
GRID = "#ececef"
# Priorities are a status scale: fixed status colours, always shown with their label
PRIORITY_COLORS = {"P1": "#dc3c3d", "P2": "#f18a59", "P3": "#d28e05", "P4": "#0aac23"}
STATUS_COLORS = {"open": "#257de0", "in_progress": "#d28e05", "resolved": "#0aac23", "closed": "#71717a",
                 "escalated": "#f18a59"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
  --accent: #4f46e5; --accent-soft: #eef2ff;
  --bg: #ffffff; --panel: #fafafa; --line: #e7e7ea; --line-strong: #d4d4d8;
  --text: #18181b; --muted: #71717a; --faint: #a1a1aa;
  --ok: #0a8f1f; --warn: #b45309; --info: #257de0;
}
html, body, .stApp, [class*="css"] { font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif; }
.stApp { background: var(--bg); color: var(--text); }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stAppDeployButton"], #MainMenu, footer { display: none !important; }
.block-container { padding-top: 2.4rem; max-width: 1120px; }

h1 { font-weight: 700 !important; letter-spacing: -0.025em; font-size: 1.75rem !important; }
h2, h3, h4, h5 { letter-spacing: -0.015em; font-weight: 600 !important; }
h3 { font-size: 1.1rem !important; }
.hd-sub { color: var(--muted); margin: -0.75rem 0 1.5rem; font-size: .95rem; }

/* sidebar */
[data-testid="stSidebar"] { background: var(--panel); border-right: 1px solid var(--line); }
[data-testid="stSidebar"] .stRadio > div { gap: 2px; }
[data-testid="stSidebar"] .stRadio label { padding: 6px 10px; border-radius: 8px; width: 100%; transition: background .15s; }
[data-testid="stSidebar"] .stRadio label:hover { background: #f0f0f2; }
[data-testid="stSidebar"] .stRadio label:has(input:checked) { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }   /* hide the radio circles */
[data-testid="stSidebar"] hr { margin: .6rem 0; border-color: var(--line); }

/* account box (profile, status, sign out): a footer pinned to the bottom of the sidebar.
   The scrolling layer is made static so the box is placed against the sidebar itself, which never scrolls. */
[data-testid="stSidebarContent"] { position: static !important; }
[data-testid="stSidebarUserContent"] { padding-bottom: 11rem; }   /* room so the chat list can scroll clear of the box */
[data-testid="stSidebar"] .st-key-account_box {
  position: absolute; left: 0; right: 0; bottom: 0; z-index: 20;
  background: var(--panel); border-top: 1px solid var(--line); padding: .8rem 1.5rem 1rem;
}

/* buttons */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
  border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--text);
  font-weight: 500; box-shadow: none; transition: background .15s, border-color .15s;
}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover {
  border-color: var(--line-strong); background: #f6f6f7; color: var(--text);
}
.stButton > button[data-testid="stBaseButton-primary"], .stDownloadButton > button[data-testid="stBaseButton-primary"],
[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
.stButton > button[data-testid="stBaseButton-primary"]:hover,
[data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primaryFormSubmit"]:hover { background: #4338ca; color: #fff; }
.stButton > button[data-testid="stBaseButton-tertiary"] { border: none; background: transparent; color: var(--muted); padding: 2px 6px; min-height: 0; }
.stButton > button[data-testid="stBaseButton-tertiary"]:hover { color: var(--text); background: #f0f0f2; }

/* suggestion chips on the empty chat */
[class*="st-key-suggest_"] button { border-radius: 999px; font-size: .88rem; padding: 4px 14px; min-height: 0; }

/* conversation list */
[class*="st-key-convrow_"] { gap: 0 !important; padding: 2px 0; border-radius: 8px; }
[class*="st-key-convrow_"] button {
  border: none !important; background: transparent !important; box-shadow: none !important; justify-content: flex-start;
  text-align: left; padding: 6px 8px 0 !important; min-height: 0 !important; font-weight: 500;
}
[class*="st-key-convrow_"] button > div { justify-content: flex-start; width: 100%; }
[class*="st-key-convrow_"] button p { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px; text-align: left; }
[class*="st-key-convrow_"] [data-testid="stElementContainer"] { margin: 0; }
[class*="st-key-convrow_"] [data-testid="stPopover"] button { padding: 4px 0 0 !important; justify-content: center; opacity: 0; transition: opacity .12s; }
[class*="st-key-convrow_"]:hover [data-testid="stPopover"] button, [class*="st-key-convrow_"] [data-testid="stPopover"] button[aria-expanded="true"] { opacity: 1; }
[class*="st-key-convrow_"] [data-testid="stPopover"] button:hover { background: #e4e4e7 !important; }
[class*="st-key-convrow_"] [data-testid="stPopover"] button svg:last-child:not(:first-child) { display: none; }   /* no chevron */
[class*="st-key-convrow_"] [data-testid="stForm"] { border: none !important; padding: 6px 8px !important; background: transparent; }
@media (hover: none) { [class*="st-key-convrow_"] [data-testid="stPopover"] button { opacity: 1; } }
[class*="st-key-convrow_"]:hover { background: #f0f0f2; }
[class*="st-key-convrow_"]:has(.conv-active) { background: var(--accent-soft); }
.conv-meta { display: flex; align-items: center; gap: 6px; padding: 0 8px 6px; white-space: nowrap; font-size: .74rem; color: var(--muted); }
.conv-meta .when { margin-left: auto; color: var(--faint); }
.conv-meta .new { background: var(--accent); color: #fff; border-radius: 999px; padding: 0 7px; font-weight: 600; font-size: .68rem; }

/* Accounts table outline: border around the whole list, thin line between rows */
.st-key-accounts_list { border: 1px solid var(--line-strong); border-radius: 10px; background: #fff; overflow: hidden; gap: 0 !important; }
.st-key-accounts_list [data-testid="stHorizontalBlock"] { padding: 10px 16px; box-shadow: 0 1px 0 var(--line); }
.st-key-accounts_list [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] { padding: 0; box-shadow: none; }
/* demo accounts on the sign-in page */
.st-key-demo_box { border: 1px solid var(--line); border-radius: 12px; padding: .9rem 1rem 1rem; margin-top: 1rem; background: #fff; }

/* inputs, forms, containers */
[data-testid="stForm"] { border: 1px solid var(--line) !important; border-radius: 12px; padding: 1.3rem 1.3rem 1rem; background: #fff; }
.stTextInput input, .stTextArea textarea, [data-baseweb="select"] > div { border-radius: 8px !important; }
[data-testid="stExpander"] details { border: 1px solid var(--line) !important; border-radius: 10px; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
[data-testid="stAlert"] { border-radius: 10px; }

/* metric tiles */
[data-testid="stMetric"] { border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; background: #fff; }
[data-testid="stMetricValue"] { font-weight: 600; letter-spacing: -0.02em; }
[data-testid="stMetricLabel"] { color: var(--muted); }

/* chat */
@keyframes fade-in { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
[data-testid="stChatMessage"] { background: transparent; padding: 6px 0; gap: 12px; animation: fade-in .25s ease-out both; }
[data-testid="stChatMessage"]:has([data-testid*="AvatarUser"]) { width: 100%; flex-direction: row; justify-content: flex-end; }
[data-testid="stChatMessage"]:has([data-testid*="AvatarUser"]) [data-testid="stChatMessageContent"] {
  background: #f4f4f5; border-radius: 14px; padding: 8px 14px; flex: 0 1 auto; width: fit-content; max-width: 78%;
  margin-left: auto; margin-right: 0;
}
[data-testid="stChatMessage"]:has([data-testid*="AvatarUser"]) .msg-meta { justify-content: flex-end; }
[data-testid*="AvatarUser"] { display: none; }
[data-testid="stChatMessageAvatarAssistant"] { background: var(--accent); color: #fff; border-radius: 8px; }
[data-testid="stChatInput"] { border-radius: 12px; border: 1px solid var(--line-strong); background: #fff; }
[data-testid="stBottomBlockContainer"] { background: var(--bg); }

.msg-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: .74rem; color: var(--faint); margin: 2px 0 4px; }
.msg-meta b { color: var(--muted); font-weight: 600; }
.msg-meta .ok { color: var(--ok); }
.msg-meta .wait { color: var(--warn); }
.typing { display: inline-flex; gap: 5px; align-items: center; color: var(--muted); font-size: .85rem; padding: 4px 0; }
.typing span.dot { width: 6px; height: 6px; border-radius: 50%; background: var(--faint); animation: blink 1.2s infinite ease-in-out; }
.typing span.dot:nth-child(2) { animation-delay: .15s; } .typing span.dot:nth-child(3) { animation-delay: .3s; }
@keyframes blink { 0%, 80%, 100% { opacity: .25; } 40% { opacity: 1; } }

.banner { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border: 1px solid var(--line); border-radius: 10px;
  font-size: .88rem; color: var(--text); background: var(--panel); margin: 6px 0 10px; }
.banner .live { width: 8px; height: 8px; border-radius: 50%; background: var(--warn); animation: pulse 1.6s infinite; flex: none; }
@keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(180,83,9,.45); } 70% { box-shadow: 0 0 0 7px rgba(180,83,9,0); } 100% { box-shadow: 0 0 0 0 rgba(180,83,9,0); } }

.chat-head { display: flex; align-items: center; gap: 10px; margin: -0.4rem 0 1rem; color: var(--muted); font-size: .85rem; }

/* sources and related */
[data-testid="stPopover"] button, [class*="st-key-rel_"] button { font-size: .78rem; padding: 2px 10px; min-height: 0; border-radius: 999px; }
[data-testid="stPopover"] button { background: #f4f4f5; border-color: transparent; }
.label-sm { font-size: .74rem; color: var(--faint); margin: 6px 0 2px; text-transform: uppercase; letter-spacing: .05em; }

/* small building blocks */
.badge { display: inline-flex; align-items: center; gap: 5px; padding: 1px 8px; border-radius: 999px; font-size: .74rem; font-weight: 600; border: 1px solid; }
.badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; flex: none; }
.card { border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; background: #fff; height: 100%; }
.card .k { color: var(--muted); font-size: .78rem; font-weight: 500; }
.card .v { font-size: 1.6rem; font-weight: 600; letter-spacing: -0.02em; margin-top: 2px; }
.stat-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 1rem; }
@media (max-width: 800px) { .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.kb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; margin: .6rem 0 1.2rem; }
.kb-card .id { font-family: ui-monospace, monospace; color: var(--muted); font-size: .76rem; }
.kb-card .t { font-weight: 600; margin: 4px 0 8px; }
.ticket-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ticket-head .key { font-family: ui-monospace, monospace; font-weight: 600; }
.ticket-meta { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 10px; margin-top: 10px; }
.ticket-meta div { color: var(--muted); font-size: .78rem; }
.ticket-meta b { display: block; color: var(--text); font-size: .9rem; font-weight: 500; margin-top: 2px; }

.brand { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: .98rem; margin-bottom: .4rem; }
.brand small { display: block; font-weight: 400; color: var(--muted); font-size: .74rem; }
.profile { display: flex; align-items: center; gap: 10px; padding: 8px 4px; }
.avatar { width: 32px; height: 32px; border-radius: 8px; display: grid; place-items: center; font-weight: 600; font-size: .8rem;
  color: var(--accent); background: var(--accent-soft); }
.profile .n { font-weight: 600; font-size: .88rem; }
.role { font-size: .72rem; color: var(--muted); text-transform: capitalize; }
.status { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: .76rem; padding: 2px 4px 8px; }
.status .dot { background: var(--ok); } .status.down .dot { background: #dc3c3d; }

.login-mark { text-align: center; margin: 2rem 0 .5rem; }
[class*="st-key-centered"] h1 { text-align: center; }
[class*="st-key-centered"] [data-testid="stHeadingWithActionElements"] { justify-content: center; }
.welcome { text-align: center; padding: 3rem 0 1.2rem; }
.welcome h3 { margin: .8rem 0 .3rem; font-size: 1.35rem; }
.welcome p { color: var(--muted); font-size: .92rem; max-width: 30rem; margin: 0 auto; }

@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
</style>
"""


def inject_css():
    st.html(CSS)


# Static mark: a chat bubble in a rounded square. Served as an image because st.html strips inline SVG.
_LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
<rect width="32" height="32" rx="8" fill="#4f46e5"/>
<path d="M9 10h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-7l-4.5 3.5V21H9a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z" fill="#fff"/>
<circle cx="12" cy="15.5" r="1.3" fill="#4f46e5"/><circle cx="16" cy="15.5" r="1.3" fill="#4f46e5"/><circle cx="20" cy="15.5" r="1.3" fill="#4f46e5"/>
</svg>"""
_LOGO_URI = "data:image/svg+xml;base64," + base64.b64encode(_LOGO_SVG.encode()).decode()


def logo(size: int = 28) -> str:
    return f'<img class="logo" src="{_LOGO_URI}" width="{size}" height="{size}" alt="">'


def subtitle(text: str):
    st.html(f'<div class="hd-sub">{escape(text)}</div>')


def badge(text: str, color: str) -> str:
    return f'<span class="badge" style="color:{color};border-color:{color}55;background:{color}12">{escape(text)}</span>'


def priority_badge(priority: str) -> str:
    return badge(priority, PRIORITY_COLORS.get(priority, TEXT_MUTED))


def status_badge(status: str) -> str:
    return badge(status.replace("_", " "), STATUS_COLORS.get(status, TEXT_MUTED))


def stat_cards(items: list[tuple[str, str, str]]) -> str:
    """items: (icon, label, value). The icon is kept for callers but not drawn: the minimal look uses text only."""
    cells = "".join(f'<div class="card"><div class="k">{escape(label)}</div><div class="v">{escape(str(value))}</div></div>'
                    for _icon, label, value in items)
    return f'<div class="stat-grid">{cells}</div>'


def initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def parse_time(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def ago(value, now: datetime | None = None) -> str:
    """'just now', '5m', '3h', 'Mon', '12 Nov': short enough for the chat list."""
    dt = parse_time(value)
    if dt is None:
        return ""
    now = now or datetime.now(timezone.utc)
    seconds = (now - dt).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h"
    if seconds < 7 * 86400:
        return dt.astimezone().strftime("%a")
    return dt.astimezone().strftime("%d %b")


def clock(value) -> str:
    dt = parse_time(value)
    return dt.astimezone().strftime("%H:%M") if dt else ""


TYPING = '<div class="typing"><span class="dot"></span><span class="dot"></span><span class="dot"></span>&nbsp;Assistant is typing</div>'

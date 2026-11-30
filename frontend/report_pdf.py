"""Builds the admin PDF report from the same data the dashboard shows.

Pure function: data in, PDF bytes out. No Streamlit and no API calls here, so it is easy to test.
Uses the PDF core fonts, which only cover Latin-1; other characters are replaced with "?".
"""
from datetime import datetime

from fpdf import FPDF

ALL_SECTIONS = ("Summary", "Activity", "Tickets", "Tool calls", "Audit log")

INK = (25, 25, 25)
MUTED = (102, 102, 102)
RULE = (225, 228, 236)
BRAND = (91, 76, 226)           # header band
SERIES = (37, 125, 224)         # single-series bars (dataviz reference blue, light step)
PRIORITY_COLORS = {"P1": (220, 60, 61), "P2": (241, 138, 89), "P3": (242, 166, 0), "P4": (10, 172, 35)}
TICKET_STATUSES = ("open", "in_progress", "resolved", "closed")
INTENT_LABELS = {
    "password_reset": "Password reset", "account_locked": "Account locked", "mfa_setup": "MFA setup",
    "mfa_lost": "Lost MFA device", "access_request": "Access request", "vpn_help": "VPN",
    "network_email_help": "Wi-Fi and email", "device_help": "Device problem", "hardware_request": "Hardware",
    "security_incident": "Security incident", "policy_info": "Policy", "human_request": "Asked for a person",
    "out_of_scope": "Out of scope", "chitchat": "Small talk", "how_to": "How-to", "greeting": "Greeting",
}


def _t(value) -> str:
    """Text the core fonts can draw."""
    text = "" if value is None else str(value)
    for a, b in (("–", "-"), ("—", "-"), ("’", "'"), ("‘", "'"), ("“", '"'),
                 ("”", '"'), ("…", "..."), ("·", "-")):
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def _pct(value) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _num(value) -> str:
    return "n/a" if value is None else f"{value:,}" if isinstance(value, int) else str(value)


def _nice(name: str) -> str:
    return (name or "").replace("_", " ").capitalize()


class Report(FPDF):
    def __init__(self, generated_by: str, generated_at: datetime):
        super().__init__(format="A4")
        self.generated_by, self.generated_at = generated_by, generated_at
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(16, 16, 16)
        self.alias_nb_pages()

    def header(self):
        if self.page_no() == 1:
            self.set_fill_color(*BRAND)
            self.rect(0, 0, self.w, 34, "F")
            self.set_xy(16, 9)
            self.set_text_color(255, 255, 255)
            self.set_font("Helvetica", "B", 20)
            self.cell(0, 9, "IT Helpdesk Report", new_x="LMARGIN", new_y="NEXT")
            self.set_font("Helvetica", "", 10)
            self.cell(0, 6, _t(f"CapstoneCompany - generated {self.generated_at:%d %B %Y, %H:%M} by {self.generated_by}"),
                      new_x="LMARGIN", new_y="NEXT")
            self.set_y(42)
        else:
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*MUTED)
            self.cell(0, 5, "CapstoneCompany IT Helpdesk Report", align="L")
            self.cell(0, 5, _t(f"{self.generated_at:%d %b %Y}"), align="R", new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(*RULE)
            self.line(16, self.get_y() + 1, self.w - 16, self.get_y() + 1)
            self.set_y(self.get_y() + 5)
        self.set_text_color(*INK)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="C")

    # ---------------------------------------------------------------- building blocks

    @property
    def content_w(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def ensure_space(self, height: float):
        if self.get_y() + height > self.h - self.b_margin:
            self.add_page()

    def section(self, title: str, note: str | None = None):
        self.ensure_space(30)
        self.ln(3)
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(*INK)
        self.cell(0, 8, _t(title), new_x="LMARGIN", new_y="NEXT")
        if note:
            self.set_font("Helvetica", "", 9)
            self.set_text_color(*MUTED)
            self.multi_cell(0, 4.5, _t(note), new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(*INK)
        self.ln(2)

    def subheading(self, title: str):
        self.ensure_space(20)
        self.set_font("Helvetica", "B", 10.5)
        self.cell(0, 6, _t(title), new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def empty(self, text: str):
        self.set_font("Helvetica", "I", 9.5)
        self.set_text_color(*MUTED)
        self.cell(0, 6, _t(text), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*INK)
        self.ln(2)

    def tiles(self, items: list[tuple[str, str, str]], per_row: int = 4):
        """KPI tiles: (label, value, hint)."""
        gap = 4
        w = (self.content_w - gap * (per_row - 1)) / per_row
        h = 24
        for row_start in range(0, len(items), per_row):
            self.ensure_space(h + gap)
            y = self.get_y()
            for i, (label, value, hint) in enumerate(items[row_start:row_start + per_row]):
                x = self.l_margin + i * (w + gap)
                self.set_draw_color(*RULE)
                self.set_fill_color(248, 249, 252)
                self.rect(x, y, w, h, "DF", round_corners=True, corner_radius=2)
                self.set_fill_color(*BRAND)
                self.rect(x, y, w, 1.2, "F")
                self.set_xy(x + 3, y + 3)
                self.set_font("Helvetica", "", 8)
                self.set_text_color(*MUTED)
                self.cell(w - 6, 4, _t(label))
                self.set_xy(x + 3, y + 8)
                self.set_font("Helvetica", "B", 16)
                self.set_text_color(*INK)
                self.cell(w - 6, 8, _t(value))
                if hint:
                    self.set_xy(x + 3, y + 17)
                    self.set_font("Helvetica", "", 7)
                    self.set_text_color(*MUTED)
                    self.cell(w - 6, 4, _t(hint))
            self.set_text_color(*INK)
            self.set_y(y + h + gap)

    def column_chart(self, rows: list[tuple[str, int]], height: float = 46):
        """Vertical bars with a value on top and the label below. One series, one colour."""
        if not rows:
            return
        self.ensure_space(height + 14)
        top = self.get_y() + 4
        base = top + height
        peak = max(v for _, v in rows) or 1
        slot = self.content_w / len(rows)
        bar_w = min(14, slot * 0.6)
        self.set_draw_color(*RULE)
        self.line(self.l_margin, base, self.l_margin + self.content_w, base)
        for i, (label, value) in enumerate(rows):
            cx = self.l_margin + slot * i + slot / 2
            bar_h = height * value / peak
            if bar_h > 0:
                self.set_fill_color(*SERIES)
                self.rect(cx - bar_w / 2, base - bar_h, bar_w, bar_h, "F", round_corners=("TOP_LEFT", "TOP_RIGHT"),
                          corner_radius=min(1.2, bar_h / 2))
            self.set_font("Helvetica", "B", 7.5)
            self.set_xy(cx - slot / 2, base - bar_h - 4.5)
            self.cell(slot, 4, str(value), align="C")
            self.set_font("Helvetica", "", 7)
            self.set_text_color(*MUTED)
            self.set_xy(cx - slot / 2, base + 1.5)
            self.cell(slot, 4, _t(label), align="C")
            self.set_text_color(*INK)
        self.set_y(base + 9)

    def bar_list(self, rows: list[tuple[str, int]], colors: dict | None = None, label_w: float = 46):
        """Horizontal bars, labelled on the left and valued on the right."""
        if not rows:
            return
        peak = max(v for _, v in rows) or 1
        track = self.content_w - label_w - 16
        for label, value in rows:
            self.ensure_space(7)
            y = self.get_y()
            self.set_font("Helvetica", "", 9)
            self.cell(label_w, 6, _t(label))
            w = track * value / peak
            if w > 0:
                self.set_fill_color(*(colors or {}).get(label, SERIES))
                self.rect(self.l_margin + label_w, y + 1.2, w, 3.6, "F", round_corners=("TOP_RIGHT", "BOTTOM_RIGHT"),
                          corner_radius=1)
            self.set_xy(self.l_margin + label_w + w + 2, y)
            self.set_font("Helvetica", "B", 9)
            self.cell(14, 6, str(value))
            self.set_xy(self.l_margin, y + 6.5)
        self.ln(2)

    def _fit(self, text: str, width: float) -> str:
        """Shorten text with '...' so it fits in one table cell."""
        if self.get_string_width(text) <= width:
            return text
        while text and self.get_string_width(text + "...") > width:
            text = text[:-1]
        return text.rstrip() + "..."

    def table(self, headers: list[str], rows: list[list], widths: list[float]):
        scale = self.content_w / sum(widths)
        widths = [w * scale for w in widths]

        def head():
            self.set_font("Helvetica", "B", 8.5)
            self.set_fill_color(238, 240, 246)
            for h, w in zip(headers, widths):
                self.cell(w, 7, _t(h), border="B", fill=True)
            self.ln()

        self.ensure_space(16)
        head()
        self.set_font("Helvetica", "", 8.5)
        for n, row in enumerate(rows):
            if self.get_y() + 6.5 > self.h - self.b_margin:
                self.add_page()
                head()
                self.set_font("Helvetica", "", 8.5)
            fill = n % 2 == 1
            self.set_fill_color(248, 249, 252)
            for value, w in zip(row, widths):
                self.cell(w, 6.5, self._fit(_t(value), w - 2), fill=fill)
            self.ln()
        self.ln(3)


def build_report(metrics: dict, tickets: list[dict] | None = None, audit_logs: list[dict] | None = None,
                 sections=ALL_SECTIONS, generated_by: str = "admin", generated_at: datetime | None = None,
                 ticket_statuses=("open", "in_progress")) -> bytes:
    """Return the report as PDF bytes. `sections` picks which parts to include, in the standard order."""
    pdf = Report(generated_by, generated_at or datetime.now())
    pdf.set_title("IT Helpdesk Report")
    pdf.set_author(_t(generated_by))
    pdf.set_creator("CapstoneCompany IT Helpdesk")
    pdf.add_page()
    tickets = tickets or []
    m = metrics

    if "Summary" in sections:
        lat = m.get("latency_ms") or {}
        t = m.get("tickets") or {}
        pdf.section("Summary", "Totals since the system started. Deflection counts chats the assistant resolved "
                               "with no ticket and no human agent.")
        pdf.tiles([
            ("Conversations", _num(m.get("conversations")), f"{_num(m.get('messages'))} user messages"),
            ("Ticket deflection", _pct(m.get("deflection_rate")), f"{_num(m.get('resolved_by_ai'))} resolved by AI"),
            ("Escalation rate", _pct(m.get("escalation_rate")), f"{_num(m.get('escalations'))} escalations"),
            ("MTTR (minutes)", _num(m.get("mttr_minutes")), "creation to resolution"),
            ("Avg latency (ms)", _num(lat.get("avg")), f"{_num(lat.get('count'))} answers timed"),
            ("p95 latency (ms)", _num(lat.get("p95")), f"p50 {_num(lat.get('p50'))} ms"),
            ("Tickets", _num(t.get("total")), f"{_num((t.get('by_status') or {}).get('open', 0))} open"),
            ("Blocked messages", _num(m.get("guardrail_blocks")), "by guardrails"),
        ])

    if "Activity" in sections:
        pdf.section("Activity")
        pdf.subheading("Messages per day")
        days = m.get("messages_per_day") or []
        if days:
            pdf.column_chart([(_day_label(d["day"]), int(d["messages"])) for d in days])
        else:
            pdf.empty("No messages yet.")
        pdf.subheading("What people ask about")
        intents = m.get("intents") or {}
        if intents:
            pdf.bar_list(sorted(((INTENT_LABELS.get(k, _nice(k)), v) for k, v in intents.items()), key=lambda r: -r[1]))
        else:
            pdf.empty("No messages yet.")

    if "Tickets" in sections:
        t = m.get("tickets") or {}
        pdf.section("Tickets")
        by_priority = t.get("by_priority") or {}
        by_status = t.get("by_status") or {}
        if by_priority:
            pdf.subheading("By priority")
            pdf.bar_list([(p, by_priority[p]) for p in sorted(by_priority)], colors=PRIORITY_COLORS, label_w=24)
        if by_status:
            pdf.subheading("By status")
            pdf.bar_list([(_nice(s), by_status[s]) for s in TICKET_STATUSES if s in by_status]
                         + [(_nice(s), n) for s, n in by_status.items() if s not in TICKET_STATUSES], label_w=24)
        chosen = [x for x in tickets if x.get("status") in ticket_statuses]
        order = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
        chosen.sort(key=lambda x: (order.get(x.get("priority"), 9), x.get("id", 0)))
        pdf.subheading(f"Ticket list ({', '.join(_nice(s).lower() for s in ticket_statuses)}): {len(chosen)}")
        if chosen:
            pdf.table(["Ticket", "Priority", "Title", "Requester", "Status", "Assigned to", "Created"],
                      [[x.get("ticket_key"), x.get("priority"), x.get("title"), x.get("requester"),
                        _nice(x.get("status")), x.get("assigned_to") or "Unassigned", _date(x.get("created_at"))]
                       for x in chosen],
                      [18, 14, 62, 20, 20, 24, 22])
        else:
            pdf.empty("No tickets with these statuses.")

    if "Tool calls" in sections:
        pdf.section("Tool calls", "Actions the assistant took for users, such as password resets and new tickets.")
        calls = m.get("tool_calls") or []
        if calls:
            pdf.table(["Tool", "Status", "Count"],
                      [[_nice(c.get("tool")), _nice(c.get("status")), c.get("count")] for c in calls], [60, 50, 20])
        else:
            pdf.empty("No tool calls yet.")

    if "Audit log" in sections:
        logs = audit_logs or []
        pdf.section("Audit log", f"The {len(logs)} most recent entries.")
        if logs:
            pdf.table(["When", "Action", "Entity", "ID", "User"],
                      [[_date(l.get("created_at"), with_time=True), l.get("action"), l.get("entity_type"),
                        l.get("entity_id"), l.get("user_id")] for l in logs],
                      [34, 50, 30, 14, 14])
        else:
            pdf.empty("No audit entries yet.")

    return bytes(pdf.output())


def _day_label(day: str) -> str:
    try:
        return datetime.fromisoformat(str(day)[:10]).strftime("%d %b")
    except ValueError:
        return str(day)


def _date(value, with_time: bool = False) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    return dt.strftime("%Y-%m-%d %H:%M" if with_time else "%Y-%m-%d")

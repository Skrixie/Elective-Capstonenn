"""The PDF report builder, tested without Streamlit or the API."""
import io
import os
import sys
from datetime import datetime

from pypdf import PdfReader

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import report_pdf  # noqa: E402

METRICS = {"conversations": 4, "messages": 9, "resolved_by_ai": 1, "deflection_rate": 0.25, "no_ticket_rate": 0.75,
           "escalations": 1, "escalation_rate": 0.25, "guardrail_blocks": 2,
           "tickets": {"total": 2, "by_status": {"open": 1, "resolved": 1}, "by_priority": {"P1": 1, "P4": 1}},
           "mttr_minutes": 12.5, "latency_ms": {"count": 5, "avg": 4100, "p50": 3900, "p95": 9000},
           "intents": {"vpn_help": 3, "policy_info": 2},
           "tool_calls": [{"tool": "create_ticket", "status": "completed", "count": 1}],
           "messages_per_day": [{"day": f"2026-11-{14 + i}", "messages": i} for i in range(7)]}
TICKETS = [{"ticket_key": "CC-0001", "id": 1, "title": "Escalation: phishing – urgent “help”", "priority": "P1",
            "status": "open", "requester": "E-1001", "assigned_to": None, "created_at": "2026-11-20T09:15:00"},
           {"ticket_key": "CC-0002", "id": 2, "title": "Jira access", "priority": "P4", "status": "resolved",
            "requester": "E-1001", "assigned_to": "E-2001", "created_at": "2026-11-21T10:00:00"}]
LOGS = [{"id": 1, "user_id": 1, "action": "ticket.created", "entity_type": "ticket", "entity_id": 1,
         "created_at": "2026-11-20T09:15:00"}]


def text_of(pdf: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)


def test_full_report_has_every_section_and_the_numbers():
    pdf = report_pdf.build_report(METRICS, TICKETS, LOGS, generated_by="Adam Admin",
                                  generated_at=datetime(2026, 11, 28, 9, 30))
    assert pdf.startswith(b"%PDF")
    text = text_of(pdf)
    for heading in ("IT Helpdesk Report", "Summary", "Activity", "Tickets", "Tool calls", "Audit log"):
        assert heading in text
    assert "Adam Admin" in text and "28 November 2026" in text
    assert "25%" in text and "12.5" in text and "9,000" in text
    assert "CC-0001" in text and "VPN" in text and "ticket.created" in text


def test_ticket_list_only_shows_the_chosen_statuses():
    text = text_of(report_pdf.build_report(METRICS, TICKETS, LOGS, sections=("Tickets",), ticket_statuses=("open",)))
    assert "CC-0001" in text and "CC-0002" not in text
    text = text_of(report_pdf.build_report(METRICS, TICKETS, LOGS, sections=("Tickets",), ticket_statuses=("resolved",)))
    assert "CC-0002" in text and "CC-0001" not in text


def test_left_out_sections_are_not_in_the_pdf():
    text = text_of(report_pdf.build_report(METRICS, TICKETS, LOGS, sections=("Summary",)))
    assert "Summary" in text and "Audit log" not in text and "Tool calls" not in text


def test_an_empty_system_still_gives_a_report():
    empty = {"conversations": 0, "messages": 0, "deflection_rate": None, "escalation_rate": None,
             "guardrail_blocks": 0, "tickets": {"total": 0, "by_status": {}, "by_priority": {}},
             "mttr_minutes": None, "latency_ms": {"count": 0, "avg": None, "p50": None, "p95": None},
             "intents": {}, "tool_calls": [], "messages_per_day": []}
    text = text_of(report_pdf.build_report(empty, [], []))
    assert "n/a" in text and "No messages yet." in text and "No audit entries yet." in text


def test_long_lists_run_onto_more_pages():
    many = [{**TICKETS[0], "id": i, "ticket_key": f"CC-{i:04d}"} for i in range(1, 120)]
    pdf = report_pdf.build_report(METRICS, many, LOGS * 80, ticket_statuses=("open",))
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) > 2
    assert "Page 2 of" in reader.pages[1].extract_text()

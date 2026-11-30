"""Data the chat screen needs for reply indicators, answer ratings and related articles."""
from test_phase4_api import ADMIN, AGENT, EMP, client, escalated_chat  # noqa: F401  (fixtures)
from test_rag import env, sops  # noqa: F401
from test_tools import chat  # noqa: F401


def test_conversation_list_says_who_spoke_last_and_newest_activity_comes_first(chat, client):
    chat.send("What are the IT support hours?", intent="policy_info")
    first = chat.conversation_id
    cid = escalated_chat_new(chat)
    convs = client.get("/conversations", headers=EMP).json()
    assert [c["id"] for c in convs] == [cid, first]
    answered = next(c for c in convs if c["id"] == first)
    assert answered["last_sender"] == "assistant" and answered["message_count"] == 2
    assert answered["last_message_id"] and answered["last_message_at"]

    client.post(f"/conversations/{cid}/agent-reply", json={"message": "Hi, Ana here."}, headers=AGENT)
    chat.conversation_id = first
    chat.send("Thanks", intent="chitchat")                       # newer activity moves this chat to the top
    convs = client.get("/conversations", headers=EMP).json()
    assert convs[0]["id"] == first
    assert next(c for c in convs if c["id"] == cid)["last_sender"] == "agent"


def escalated_chat_new(chat):
    chat.send("I clicked a link in an email and typed my password.", new_conversation=True)
    return chat.conversation_id


def test_staff_can_ask_for_only_their_own_chats(chat, client):
    chat.send("Hello", intent="chitchat")
    chat.send("Hello", intent="chitchat", employee_id="E-3001", new_conversation=True)
    assert len(client.get("/conversations", headers=ADMIN).json()) == 2
    mine = client.get("/conversations", params={"mine": True}, headers=ADMIN).json()
    assert [c["employee_id"] for c in mine] == ["E-3001"]


def test_messages_carry_sources_latency_and_rating(chat, client):
    reply = chat.send("How do I reset my password?", intent="policy_info")
    assert reply["grounded"] and reply["sources"][0]["sop_id"] == "KB-001"
    msgs = client.get(f"/conversations/{chat.conversation_id}/messages", headers=EMP).json()["messages"]
    answer = msgs[-1]
    assert answer["sender"] == "assistant" and answer["latency_ms"] is not None
    assert answer["sources"][0]["sop_id"] == "KB-001" and answer["sources"][0]["title"]
    assert answer["feedback"] is None and msgs[0]["sources"] == []


def test_rating_an_answer_and_changing_the_vote(chat, client):
    reply = chat.send("How do I reset my password?", intent="policy_info")
    mid = reply["message_id"]
    assert client.post(f"/messages/{mid}/feedback", json={"helpful": False}, headers=EMP).status_code == 200
    assert client.post(f"/messages/{mid}/feedback", json={"helpful": True}, headers=EMP).json()["helpful"] is True
    msgs = client.get(f"/conversations/{chat.conversation_id}/messages", headers=EMP).json()["messages"]
    assert msgs[-1]["feedback"] is True                            # one vote per answer; the last one counts
    m = client.get("/metrics/summary", headers=ADMIN).json()["answer_feedback"]
    assert m == {"helpful": 1, "not_helpful": 0, "helpful_rate": 1.0}


def test_only_the_chat_owner_can_rate_and_only_assistant_answers(chat, client):
    reply = chat.send("How do I reset my password?", intent="policy_info")
    assert client.post(f"/messages/{reply['message_id']}/feedback", json={"helpful": True},
                       headers=AGENT).status_code == 404               # not the agent's chat
    user_msg = client.get(f"/conversations/{chat.conversation_id}/messages", headers=EMP).json()["messages"][0]
    assert client.post(f"/messages/{user_msg['id']}/feedback", json={"helpful": True},
                       headers=EMP).status_code == 400
    assert client.post("/messages/99999/feedback", json={"helpful": True}, headers=EMP).status_code == 404


def test_metrics_without_ratings(client):
    assert client.get("/metrics/summary", headers=ADMIN).json()["answer_feedback"] == {
        "helpful": 0, "not_helpful": 0, "helpful_rate": None}


def test_grounded_answers_offer_other_sops_from_the_search_as_related(chat):
    reply = chat.send("How do I reset my password?", intent="policy_info")
    related = [r["sop_id"] for r in reply["related"]]
    assert reply["grounded"] and related
    assert "KB-001" not in related and len(related) == len(set(related)) <= 3   # not the cited one, no repeats


def test_answers_without_sources_offer_nothing_related(chat):
    assert chat.send("Hello", intent="chitchat")["related"] == []


def test_related_still_offered_when_the_answer_was_narrowed_to_the_intents_sops(chat):
    chat.answerer.reply = "Install CapstoneVPN [KB-007]."
    reply = chat.send("How do I set up the VPN on Windows?", intent="vpn_help")
    related = [r["sop_id"] for r in reply["related"]]
    assert reply["grounded"] and related and "KB-007" not in related

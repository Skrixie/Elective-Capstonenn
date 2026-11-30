# Chat Interface, Agent Queue, and Dashboard

The web interface is a Streamlit app in `frontend/`. It runs as its own container and calls the API over HTTP.

Open it at http://localhost:8501.

## Sign-in

The app opens on a login form (employee ID and password). After a successful login the frontend keeps the token in the Streamlit session and sends it with every API call. The sidebar shows who is signed in and has a **Sign out** button. When the token expires, the app returns to the login screen with a message. See [authentication.md](authentication.md) for how tokens, roles and the lockout work.

A reset link from the email (`/?reset_token=...`) opens a "Choose a new password" screen instead of the login form. The admin dashboard ends with a "Mock email outbox" panel that shows the reset links.

The login screen lists the three demo accounts below, so the demo is easy. Set `SHOW_DEMO_LOGINS=0` in the frontend container to hide that list.

| Account | Role | Screens |
|---|---|---|
| E-1001 Alex Employee | employee | Chat |
| E-2001 Ana Agent | agent | Agent queue, Chat |
| E-3001 Adam Admin | admin | Dashboard, Reports, Agent queue, Knowledge base, Account Management, Chat |

## Screens

**Chat.** The employee describes a problem. The assistant answers from the SOPs and asks YES or NO before a password reset or a ticket (with buttons). Under each answer:

- **Who and when**: "Assistant · 14:02 · replied in 3.2s · VPN · From company SOPs". The employee's own message shows "Sent", then "Answered" once a reply exists, or "Waiting for an agent" after an escalation.
- **Sources**: one button per cited SOP. Clicking it shows the SOP itself, so the employee can check the answer.
- **Rating**: thumbs up or down, saved through `POST /messages/{id}/feedback`. Voting again replaces the vote.
- **Details**: intent, confidence, route, tool and latency, for the demo.
- **Related**: under the newest answer, up to three other SOPs the search found. Clicking one asks about it.
- **Did this solve your problem?**: "Yes, it's fixed" counts toward deflection; "Still not working" leads to a person after two answers.

After an escalation the chat says it is waiting for a human agent and names the ticket, and it stops offering "fixed" or related reading. The reply appears word by word. This is a display effect, not token streaming from the model.

**Chat list.** The sidebar lists the employee's chats, newest activity first, with a search box. Each chat shows what happened last: "AI replied", "Agent replied", "Waiting for agent", "Resolved" or "No reply yet". A reply that arrives in a chat that is not open gets a **New** badge, a "1 new reply" count, and a pop-up notice. The list checks for replies by itself every `LIST_POLL_SECONDS` (10 by default); an open chat with an agent checks every `POLL_SECONDS` (3). Chats that already had replies when the employee signed in count as read. Staff see only their own chats here (`GET /conversations?mine=true`); the agent queue is where they see everyone's.

The sidebar footer shows who is signed in and whether the assistant is online, with the model name from `GET /health`.

**Agent queue.** Tickets are sorted by priority (P1 first). A ticket whose employee wrote last is marked "● Needs reply", and the count is shown at the top, so an agent sees who is waiting. Inside a ticket the same notice appears under the conversation. An agent opens a ticket, reads the whole conversation, assigns the ticket to themselves, replies to the employee, and resolves, closes, or reopens the ticket. After an agent claims a ticket, the assistant stops answering in that chat, and the employee's new messages wait for the agent.

**Dashboard.** Numbers from `GET /metrics/summary`:

| Metric | Meaning |
|---|---|
| Ticket deflection | Share of chats the assistant resolved: the user said thanks after an answer, and no ticket or agent was involved |
| Escalation rate | Share of chats handed to a human |
| MTTR | Mean time from ticket creation to resolution, in minutes |
| Latency (avg, p50, p95) | Time the assistant took per reply |
| Blocked messages | Messages stopped by the injection check |
| Helpful answers | Share of thumbs-up votes on answers; "Answers rated" is the number of votes |

The page also shows messages per day, intents, tickets by priority, tool calls, and the latest audit log.

**Knowledge base.** Lists the SOPs and whether each one is indexed. An admin can preview an SOP, re-index changed files, or rebuild everything.

## Endpoints added in this phase

| Endpoint | Who can use it |
|---|---|
| GET `/me` | Anyone signed in |
| GET `/conversations`, GET `/conversations/{id}/messages` | Employees see their own chats. Staff see all, or only their own with `?mine=true`. Each chat says who wrote last (`last_sender`, `last_message_id`, `last_message_at`); each message carries its sources, latency and rating. |
| POST `/messages/{id}/feedback` | The employee who owns the chat, on assistant answers only |
| GET `/health` | Anyone; also names the provider and model |
| POST `/conversations/{id}/agent-reply` | Agent, admin |
| GET `/tickets`, GET `/tickets/{id}` | Employees see their own tickets. Staff see all. |
| PATCH `/tickets/{id}` | Agent, admin |
| GET `/metrics/summary` | Agent, admin |
| GET `/audit-logs` | Admin |
| GET `/kb`, GET `/kb/{sop_id}` | Anyone signed in |
| POST `/kb/reindex` | Admin |

## Tests

```
docker compose exec api python -m pytest tests -q
docker compose exec frontend python -m pytest tests -q
```

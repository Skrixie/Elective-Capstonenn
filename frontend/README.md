# Frontend

Streamlit app for the CapstoneCompany IT Helpdesk: the chat, the agent queue, the admin dashboard and the knowledge base.

- `app.py`: the screens.
- `ui.py`: the look: a minimal light stylesheet, the logo mark, badges, and short relative times for the chat list.
- `report_pdf.py`: the admin PDF report.
- `api.py`: the client for the backend API.
- `.streamlit/config.toml`: the light theme. Streamlit reads it from the folder you start it in, so run the app from this folder:

```
cd frontend
streamlit run app.py
```

Set `STREAM_DELAY=0` to turn off the typing effect, and `SHOW_DEMO_LOGINS=0` to hide the demo account buttons. `POLL_SECONDS` (3) is how often an open chat with an agent checks for replies; `LIST_POLL_SECONDS` (10) is how often the chat list does.

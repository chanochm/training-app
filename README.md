# Training App (אימונים)

A mobile-first Hebrew web app for gym training plans: log sets, see progress, watch exercise demos,
ask Claude for alternative exercises, and generate a new plan from real progress.
Built on the same stack as Cooking-Assistant: FastAPI, JSON files in `data/`, JWT login, Docker image on GHCR.

## Features

- **Workout:** pick the day (A/B/C, defaults to the next one), log weight and reps per set, rest timer, unsaved
  workout survives a page refresh. Shows last session's numbers and a double-progression suggestion
  (repeat the weight, or move up when every set hit the top of the rep range).
- **Progress:** stats, per-exercise trend and chart, workout journal (with delete).
- **Plan:** current plan, demo video per exercise (YouTube search by default, or paste a specific video link),
  previous plans.
- **Claude:**
  - *Alternative exercise* — pick a reason (too hard, pain, machine taken, variety), get 2–3 options, swap one into the plan.
  - *New plan* — Claude reads the profile, current plan and logged progress and writes a new block. It is saved as a
    draft; it replaces the current plan only after you press "start".
  - Teen-safety rules are in the system prompt (no maxing, no failure on compound lifts, dumbbells/machines when
    training alone, no supplements). Each trainee has a daily AI limit (`AI_DAILY_LIMIT`).
- **Multiple trainees:** the first account created is the **coach**. The coach can add trainees, see each one's
  progress and plan, and act on their behalf. Trainees only see their own data.
- **Add to Home Screen:** has a web manifest, so it opens full-screen like an app on the phone.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # add ANTHROPIC_API_KEY
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000 and create the first account (that's the coach).

## Deploy (same flow as Cooking-Assistant)

Every push to `main` builds `ghcr.io/<owner>/training-app:latest`. Run it with a volume for the data:

```bash
docker run -d --name training-app -p 8010:8000 \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  -e REGISTRATION_CODE=some-code \
  -v /path/on/host/training-data:/app/data \
  --restart unless-stopped \
  ghcr.io/<owner>/training-app:latest
```

Serve it over **HTTPS** (reverse proxy / Cloudflare Tunnel / Tailscale) before giving the link to trainees —
passwords and tokens should not travel over plain HTTP.

**Back up `data/`.** It holds every user, plan and workout.

## Environment variables

| Name | Purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | Claude API key. Without it the app works, AI buttons are hidden. |
| `CLAUDE_MODEL` | Default `claude-sonnet-5-5`. |
| `AI_DAILY_LIMIT` | AI requests per trainee per day (default 10). |
| `REGISTRATION_CODE` | If set, people can sign up with this code. If empty, only the coach can add trainees. |
| `JWT_SECRET_KEY` | Signing key for logins. Auto-generated into `data/.jwt_secret` if empty. |
| `DATA_DIR` | Data folder (default `./data`, `/app/data` in Docker). |

## Layout

```
backend/main.py                   API routes
backend/services/catalog.py       starting plan + exercise helpers
backend/services/training_store.py plans, logs, AI usage (one JSON file per trainee)
backend/services/progress.py      history, charts data, progression suggestions
backend/services/claude_coach.py  Claude API calls (alternatives, new plan)
backend/services/user_store.py    users + roles
backend/services/security.py      bcrypt, JWT, login rate limit
frontend/                         index.html, app.js, styles.css (no build step)
```

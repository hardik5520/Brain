# 🧠 Company Brain

Every company runs on knowledge that lives in people's heads, Slack threads, old PRs, and wiki pages nobody reads. AI agents can't act on what they can't see.

Company Brain pulls that knowledge out, structures it, and exposes it to AI agents via MCP — so your PR reviewer or onboarding bot answers like a tenured employee, not a generic LLM.

> Inspired by [Tom Blomfield's YC S26 Request for Startups](https://www.ycombinator.com/rfs).

---

## How It Works

```
GitHub PRs  (Notion / Slack coming soon)
        ↓
  Connector
  — filters out bots, dependency bumps, translation PRs before any LLM call
  — outputs normalized RawChunks
        ↓
  LangGraph Extraction Pipeline
  — classify node: is this PR worth extracting? (cheap call, haiku)
  — extract node:  pull out title, type, body, confidence (haiku)
        ↓
  Postgres + pgvector
  — stored as DRAFT with 512-dim Voyage AI embeddings
  — safe to re-run: duplicates skipped automatically
        ↓
  React Dashboard
  — review DRAFTs by department
  — click to expand full content + source link
  — Approve → PUBLISHED (visible to agents) | Reject → gone
        ↓
  On approval of CONVENTION or DECISION unit:
  — 30s debounce timer starts
  — if more approvals come in, timer resets
  — after 30s silence: ONE LLM call synthesizes all approved units → coding_style.skill.md
        ↓
  MCP Server
  — agents call search_knowledge, get_skill, list_knowledge
  — Claude Code connects automatically via .mcp.json
```

---

## What's Built

| Component | What it does | Status |
|---|---|---|
| **GitHub PR Connector** | Fetches most-discussed PRs + review comments. Pre-filters bots, dep bumps, translation PRs before any LLM call. | ✅ |
| **LangGraph Pipeline** | Two nodes: classify (is this worth extracting?) → extract (pull structured knowledge). Both use Claude Haiku. | ✅ |
| **Postgres + pgvector** | Stores knowledge units with 512-dim Voyage AI embeddings. Deduplication built in — safe to re-run ingestion. | ✅ |
| **REST API** | FastAPI — ingest, list, search, approve, reject. | ✅ |
| **React Dashboard** | Department tabs, draft review cards, click-to-expand modal, approve/reject. | ✅ |
| **Skill Compiler** | Reads all approved CONVENTION + DECISION units from DB → Claude synthesizes → `coding_style.skill.md`. Debounced: batch approvals = one LLM call. | ✅ |
| **MCP Server** | 4 tools exposed to Claude Code / Cursor: search_knowledge, get_skill, list_skills, list_knowledge. | ✅ |
| **Slack Connector** | Ingest Slack channel exports | 🔲 stub |
| **Notion Connector** | Ingest Notion page exports | 🔲 stub |

---

## Key Design Decisions

**Why Claude Haiku?**
Cheap and fast enough for classify + extract. Both nodes use the same model. Switch by changing `extraction_model` in `.env`.

**Why Voyage AI for embeddings?**
Anthropic doesn't have an embeddings API. Voyage is their recommended partner — `voyage-3-lite` gives 512-dim vectors, 200M free tokens/month. Add a payment method at [dash.voyageai.com](https://dash.voyageai.com) to unlock standard rate limits (free tokens still apply).

**Why DRAFT → PUBLISHED flow?**
LLMs make mistakes. A human approving each unit before agents see it ensures the knowledge base stays high quality. Agents only ever query PUBLISHED units.

**Why debounce the skill refresh?**
Approving 10 units in a row shouldn't fire 10 LLM calls. The 30s debounce batches rapid approvals into one synthesis call. Timer resets on each approval.

**Why deduplicate on source_url?**
Re-running ingestion is safe — already-ingested PRs are skipped. No need to wipe the DB between runs.

**The skill file is built from YOUR PRs, not the codebase**
`coding_style.skill.md` is synthesized from approved CONVENTION + DECISION units extracted from your company's own PRs. That's why a PR reviewer agent using this skill follows *your* team's standards, not some generic style guide.

---

## Project Structure

```
company-brain/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI entry point
│   │   ├── config.py                   # Reads .env — API keys, DB URL, model names
│   │   ├── core/
│   │   │   ├── database.py             # Async Postgres connection + session factory
│   │   │   ├── extraction/
│   │   │   │   ├── pipeline.py         # LangGraph graph: classify → extract
│   │   │   │   └── prompts.py          # LLM prompts — edit these to tune extraction
│   │   │   └── skill_compiler.py       # Reads approved units from DB → writes skill file
│   │   ├── models/                     # SQLAlchemy table definitions
│   │   ├── schemas/                    # Pydantic request/response shapes
│   │   ├── services/
│   │   │   └── knowledge_service.py    # All business logic: ingest, search, approve, embed
│   │   └── api/v1/endpoints/
│   │       ├── knowledge.py            # REST endpoints + debounced skill refresh
│   │       └── skills.py               # Skill file endpoints
│   ├── connectors/
│   │   ├── base.py                     # RawChunk dataclass + BaseConnector interface
│   │   ├── github/pr_connector.py      # GitHub implementation — fetches + filters PRs
│   │   ├── slack/                      # Placeholder
│   │   └── notion/                     # Placeholder
│   ├── mcp_server/server.py            # MCP server — 4 tools for agents
│   └── scripts/
│       ├── ingest_github.py            # CLI: ingest a GitHub repo
│       └── generate_coding_skill.py    # CLI: manually regenerate skill file
├── frontend/src/
│   ├── App.tsx                         # Dashboard — department tabs, draft/published lists
│   └── components/
│       ├── DraftCard.tsx               # Card with type badge, confidence, preview, approve/reject
│       ├── DetailModal.tsx             # Full body, author link, source URL
│       └── DepartmentSelector.tsx
├── skills/
│   └── coding_style.skill.md           # Auto-generated from approved units — loaded by agents
├── docker-compose.yml                  # Postgres + pgvector container
├── schema.sql                          # DB schema (run automatically by docker-compose)
└── .mcp.json                           # MCP server config — Claude Code reads this on startup
```

---

## Running It

### Prerequisites
- Docker Desktop running
- Python 3.11+ and `uv` — install with `pip install uv`
- Node.js 18+
- API keys (see step 1)

### 1. Get your API keys

| Key | Where to get it | Required |
|---|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com/settings/keys](https://console.anthropic.com/settings/keys) | ✅ |
| `VOYAGE_API_KEY` | [dash.voyageai.com](https://dash.voyageai.com) — free tier, sign up | ✅ |
| `GITHUB_TOKEN` | [github.com/settings/tokens](https://github.com/settings/tokens) — needs `repo` scope | optional but recommended |

> **Voyage rate limits**: Free tier without a payment method = 3 requests/min. Add a card at [dash.voyageai.com](https://dash.voyageai.com) to unlock standard limits — the 200M free tokens/month still apply, you won't be charged until you exceed them.

### 2. Clone and set up

```bash
git clone <repo>
cd company-brain/backend

uv venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
uv pip install -e .

cp .env.example .env
# Open .env and fill in your keys
```

Your `.env` should look like:
```
ANTHROPIC_API_KEY=sk-ant-...
VOYAGE_API_KEY=pa-...
GITHUB_TOKEN=ghp_...
DATABASE_URL=postgresql+asyncpg://brain:brain@localhost:5432/company_brain
APP_ENV=development
```

### 3. Start the database

```bash
# From project root (not backend/)
docker compose up -d

# Verify it's running
docker compose ps
```

### 4. Start the backend

```bash
cd backend
uv run uvicorn app.main:app --reload --port 8000
```

API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### 5. Start the dashboard

```bash
# New terminal, from project root
cd frontend
npm install
npm run dev
```

Dashboard: [http://localhost:3000](http://localhost:3000)

### 6. Ingest a GitHub repo

```bash
cd backend
uv run python scripts/ingest_github.py --repo fastapi/fastapi --max-prs 50
```

What this does:
- Fetches the most-discussed merged PRs (sorted by comment count — highest signal)
- Pre-filters translation PRs, bot authors, dependency bumps without any LLM call
- Runs each remaining PR through classify → extract
- Saves extracted knowledge as DRAFT units in the DB
- Safe to re-run — already-ingested PRs are skipped automatically

### 7. Review and approve drafts

Open [http://localhost:3000](http://localhost:3000):
- Click any card to read the full extracted knowledge + source PR link
- **Approve** units that look accurate and useful
- **Reject** anything that's noise or wrong

Only **Approved** units are visible to AI agents via MCP.

After approving CONVENTION or DECISION units, a 30s debounce timer starts. Once you stop approving, one LLM call synthesizes all approved units into `skills/coding_style.skill.md`.

To regenerate the skill manually at any time:
```bash
cd backend
uv run python scripts/generate_coding_skill.py
```

### 8. Connect to Claude Code via MCP

The MCP server sits between agents and the knowledge base. It exposes 4 tools that any MCP-compatible agent (Claude Code, Cursor, custom agents) can call.

**How it works under the hood:**
- Claude Code launches the MCP server as a subprocess (defined in `.mcp.json`)
- The server speaks the MCP protocol over stdio
- Each tool call translates to an HTTP request to the FastAPI backend at `localhost:8000`
- The backend must be running for tools to work

**`.mcp.json` (already in project root):**
```json
{
  "mcpServers": {
    "company-brain": {
      "command": "uv",
      "args": ["run", "python", "-m", "mcp_server.server"],
      "cwd": "/Users/yourname/Documents/company-brain/backend"
    }
  }
}
```

> Update `cwd` to match your actual path before sharing with teammates.

**Start the MCP server + Claude Code:**

Make sure the backend is running first (step 4), then:

```bash
# From project root — Claude Code reads .mcp.json and auto-connects the MCP server
claude
```

You'll see `company-brain` listed as a connected MCP server on startup.

**Test it by asking Claude Code:**
```
search company brain for error handling conventions
get the coding style skill
list what's in the knowledge base
list knowledge for IT/Tech department
```

**To run the MCP server standalone (for debugging):**
```bash
cd backend
uv run python -m mcp_server.server
```
It will hang waiting for input — that's correct, it's waiting for an MCP client to connect via stdio. Use `Ctrl+C` to stop it.

**To test MCP tools without Claude Code:**
```bash
# Hit the FastAPI endpoints directly — same data the MCP tools return
curl http://localhost:8000/api/v1/knowledge/?status=PUBLISHED
curl -X POST http://localhost:8000/api/v1/knowledge/search \
  -H "Content-Type: application/json" \
  -d '{"query": "error handling", "limit": 3}'
```

---

## Knowledge Types

Every extracted unit is one of four types:

| Type | What it captures | Example |
|---|---|---|
| **CONVENTION** | A pattern the team follows consistently | "Use `os.sep` instead of hardcoded `/` for cross-platform paths" |
| **DECISION** | A one-time technical choice with rationale | "FastAPI wraps Starlette's HTTPException so `detail` can accept any JSON, not just strings" |
| **PROCESS** | A repeatable workflow | "How we handle production incidents: alert → triage → resolve → postmortem" |
| **POLICY** | A rule or constraint | "Dependencies with yield must not be capacity-limited — prevents DB connection deadlocks" |

---

## MCP Tools

Once connected, any agent can call:

```
search_knowledge(query, department?, limit?)
  — semantic search over approved units
  — example: search_knowledge("how do we handle auth errors")

get_skill(skill_name)
  — returns a full SKILL.md file
  — example: get_skill("coding_style")

list_skills()
  — lists all available skill files

list_knowledge(department?, limit?)
  — browse approved units by department
  — departments: "IT/Tech" | "HR" | "Operations" | "Sales" | "General"
```

---

## The Coding Style Skill — How It Works

`skills/coding_style.skill.md` is auto-generated from your approved CONVENTION and DECISION units. It's not a generic style guide — it's synthesized from your team's own PRs.

**Auto-update flow:**
1. You approve a CONVENTION or DECISION unit in the dashboard
2. A 30s debounce timer starts (resets if you approve more units)
3. After 30s of no approvals → Claude reads all published CONVENTION + DECISION units and writes a fresh skill file
4. Next time any agent calls `get_skill("coding_style")` via MCP, it gets the updated file

**What agents do with it:**
- A PR reviewer agent loads it before writing a review → review follows your team's standards
- An onboarding agent loads it to explain coding conventions to new engineers
- Claude Code loads it to write code that matches your patterns

---

## Notion Connector — What It Would Look Like

Notion is the natural next source — it's where processes, policies, and cross-department knowledge lives that never makes it into PRs.

### How it would work

```
Notion Workspace
  → Export as Markdown (v0 — no API key needed)
  → NotionConnector parses .md files into RawChunks
  → Same extraction pipeline (no changes needed)
  → Department tagged at ingest time based on folder name
  → Approved units searchable by any agent
```

### Draft pages per department

**IT / Tech**
- `Engineering Onboarding` — dev environment setup, first PR checklist, who to ask for what
- `Deployment Runbook` — how to deploy to staging/prod, rollback procedure
- `Incident Response Playbook` — alert → triage → resolve → postmortem steps
- `Code Review Standards` — what reviewers check, turnaround SLA, approval requirements
- `Tech Stack Decisions` — why Postgres, why FastAPI, what alternatives were considered
- `API Design Guidelines` — REST conventions, error response format, versioning strategy

**HR**
- `Employee Onboarding Checklist` — Day 1-30 steps, accounts to set up, intro meetings
- `PTO & Leave Policy` — how to request time off, blackout periods, carryover rules
- `Performance Review Process` — review cadence, self-review format, how ratings work
- `Hiring Process` — sourcing → screen → interview stages → offer → close

**Operations**
- `Vendor Management` — how to evaluate, onboard, and offboard vendors
- `Budget Request Process` — approval thresholds, procurement flow
- `Data Retention Policy` — what we keep, for how long, deletion procedures

**Sales**
- `Sales Playbook` — discovery → demo → proposal → close stages
- `Objection Handling Guide` — common objections and proven responses
- `ICP Definition` — who we sell to, who we don't, qualification criteria
- `Competitor Battlecards` — how we position against each competitor

### To build it

```python
# connectors/notion/page_connector.py
# v0: User exports Notion workspace as Markdown zip
#     Upload zip → connector parses .md files → RawChunks
#     Department inferred from folder name or specified at upload time
#     Same pipeline takes it from there — zero changes needed upstream
#
# v1: Use Notion API directly
#     GET /v1/blocks/{page_id}/children
#     Poll for changes every N hours, re-extract when updated_time changes
```

---

## Roadmap

```
v0 (done)   GitHub PRs → classify → extract → DB → dashboard → MCP → Claude Code
            Skill file auto-generated from approved CONVENTION + DECISION units
            Debounced refresh — batch approvals = one LLM call

v1 (next)   Notion connector (markdown export mode)
            Auto-refresh skill after rejection too

v2          Slack connector
            Live Notion API sync (poll for changes)

v3          PR Reviewer agent
            Triggered on new PR → loads coding_style skill → posts company-compliant review

v4          Hosted MCP server
            Not just local — any agent at the company can connect, no setup required
```

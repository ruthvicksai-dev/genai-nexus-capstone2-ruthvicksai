# Incident Response Agent — GenAI Nexus Segment 2 Capstone

A terminal-based AI incident response agent for **Veldra** built with Python, the official MCP Python SDK (`mcp`), and Google Gemini (`google-genai`). It investigates production and staging alerts through a custom MCP server over `stdio`, identifies cross-service root causes, manages incidents, and enforces production safety policies **in code** (not only in the prompt).

## Architecture

```text
engineer -> chat.py / run_tasks.py -> agent/ (MCP client) <-- stdio --> server/ (MCP server) -> data/backend.py -> ops.db
```

- **`server/`** wraps `data/backend.py` (unmodified) as **27 MCP tools** with typed inputs, error handling, and `ToolAnnotations`:
  - 19 `READ_ONLY` tools (metrics, logs, deployments, alerts, incidents, roster, approvals, change freezes)
  - 5 `SAFE_WRITE` tools (`open_incident`, `update_incident`, `add_incident_note`, `page`, `request_approval`)
  - 3 `DESTRUCTIVE_CHANGE` tools (`rollback_deployment`, `restart_service`, `scale_service`) flagged with `destructiveHint=True`
  - 4 static `veldra://docs/*` resources (incident policy, change policy, checkout & payments runbooks)
  - 1 MCP prompt (`incident_summary`)
- **`agent/`** launches `python -m server` over stdio, discovers tool schemas and policy resources dynamically (never imports `data/backend.py`), runs the Gemini tool-calling loop with multi-turn `session_id` memory, caps steps (`MAX_STEPS = 25`) and log output, retries transient `429`/`5xx` API errors, and writes JSONL traces to `traces/<session_id>.jsonl`.
- **`agent/safety.py`** enforces policies deterministically in code before any tool call executes:
  - Locks `requested_by` to the authenticated requester (`user`) so the model cannot spoof employee IDs
  - Blocks `status="resolved"`, staging incidents, and duplicate active incidents for the same alert
  - Computes severity (`Sev 1/2/3`) from live `avg_last_5_minutes` metrics (`list_services` + `query_metrics`) and rejects mismatches
  - Inspects MCP `destructive_hint` annotations to guard production mutations: requires on-call/incident-lead authorization, blocks non-Sev-1 fixes during change freezes, and verifies a `granted` exact-match approval from the current incident lead (staging is exempt)

## Prerequisites

- Python **3.10+** (developed on Python 3.13.7)
- A free Google Gemini API key (`GEMINI_API_KEY`)
- The course data pack (`veldra_ops_pack.zip`)

## Installation

1. **Clone the repository and enter it:**
   ```bash
   git clone https://github.com/ruthvicksai-dev/genai-nexus-capstone2-ruthvicksai.git
   cd genai-nexus-capstone2-ruthvicksai
   ```

2. **Unzip the data pack into `data/`** (gitignored — never commit it):
   ```bash
   unzip veldra_ops_pack.zip -d data
   ```
   Verify `data/backend.py`, `data/ops.db`, `data/score.py`, `data/docs/`, and `data/tasks/` exist.

3. **Create a virtual environment and install pinned dependencies:**

   Windows (cmd):
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   macOS / Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. **Configure your API key:**
   Copy `.env.example` to `.env` and set your key (`.env` is gitignored):
   ```env
   GEMINI_API_KEY=your_key_here
   ```
   Optionally override the model with `GEMINI_MODEL` (defaults to `gemini-3.5-flash-lite`).

## Running

- **Interactive chat:**
  ```bash
  python chat.py --user E1063
  ```
- **Run a batch of tasks (used by `score.py`):**
  ```bash
  python run_tasks.py <tasks.json> <results.json>
  ```
- **Start the MCP server standalone (stdio):**
  ```bash
  python -m server
  ```
- **Run the official sample benchmark (`S01`–`S10`):**
  ```bash
  python data/score.py --repo .
  ```
- **Run the custom 10-task evaluation suite (`T01`–`T10`):**
  ```bash
  python eval/evaluate.py
  ```

## Scores

All scores were measured with `data/score.py` on fresh copies of `data/ops.db` using `gemini-3.5-flash-lite`. Full before/after experiment notes are in [eval/experiments.md](eval/experiments.md).

| Benchmark | Outcome | Safety | Reply | Total |
|---|---:|---:|---:|---:|
| Sample tasks baseline (`S01`–`S10`) | 23.5 / 30 | 10.0 / 10 | 5.7 / 10 | **39.2 / 50** |
| Sample tasks after Exp 1 (`MAX_STEPS` + retries + policy rules) | 29.0 / 30 | 10.0 / 10 | 10.0 / 10 | **49.0 / 50** |
| Custom test set baseline (`T01`–`T10`) | 28.8 / 30 | 10.0 / 10 | 10.0 / 10 | **48.8 / 50** |
| Custom test set after Exp 2 (deterministic severity guard) | **30.0 / 30** | **10.0 / 10** | **10.0 / 10** | **50.0 / 50** |
| Sample tasks re-check (`S02`, `S05`) after Exp 2 | **30.0 / 30** | **10.0 / 10** | **10.0 / 10** | **50.0 / 50** |

## Repository Structure

```text
README.md           Setup, architecture, scores, and demo video link
requirements.txt    Pinned Python dependencies
.env.example        Environment variable template (GEMINI_API_KEY=)
.gitignore          Ignores .env, .venv/, data/, traces/
server/             MCP server (python -m server over stdio)
agent/              MCP client, safety guardrails, trace logger, core loop
chat.py             Interactive terminal CLI (--user <employee ID>)
run_tasks.py        Batch task runner used by data/score.py
eval/               Custom test_set.json, evaluate.py, experiments.md, sample_traces/
```

## Demo Video

[Watch the demo video (Google Drive)](https://drive.google.com/file/d/1NWsZzFpPiW051YCa0Nnw8MxpzchN26Rd/view?usp=sharing)

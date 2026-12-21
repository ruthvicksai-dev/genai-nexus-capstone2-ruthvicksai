# Incident Response Agent (GenAI Nexus Segment 2 Capstone)

An AI incident response agent for Veldra that investigates alerts, metrics, logs, and deployments through a custom MCP server, enforcing production safety policies in code.

## Architecture

```text
engineer -> agent/ (MCP client) <-- stdio --> server/ (MCP server) -> data/backend.py -> ops.db
```

## Setup

> Setup instructions and pinned dependencies will be finalized as each component is implemented.

1. Unzip `veldra_ops_pack.zip` into `data/` (ignored by git).
2. Create a virtual environment and install dependencies from `requirements.txt`.
3. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`.

## Running

- Start MCP server: `python -m server`
- Chat interactively: `python chat.py --user <employee ID>`
- Run task batch: `python run_tasks.py <tasks> <results>`
- Score sample tasks: `python data/score.py`

## Repository Structure

```text
README.md           Setup, scores, and demo video link
requirements.txt    Pinned Python dependencies
.env.example        Environment variable template
.gitignore          Ignores .env, .venv/, data/, traces/
server/             MCP server (stdio)
agent/              MCP client & agent loop (respond in agent/core.py)
chat.py             Terminal chat CLI
run_tasks.py        Task runner used by data/score.py
eval/               Custom test set, evaluation script, experiments, sample traces
```

## Scores

_To be added after running `data/score.py` and `eval/evaluate.py`._

## Demo Video

_Link to be added before submission._

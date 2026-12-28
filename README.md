# Strayglove

Strayglove is a lost-property desk for a railway line. Riders describe what they lost in their own words; a language model reads the message into facts, plain code matches them against the shelf, the model drafts a reply, and a member of staff approves it before anything is sent.

It is a LangGraph workflow rather than a chat agent: the model has two narrow jobs, and everything it produces is checked.

## Stack

- Python 3.11+
- FastAPI + Uvicorn
- LangGraph state graph with a human-review interrupt and SQLite checkpoints
- LangChain structured output with an OpenAI chat model (or any OpenAI-compatible endpoint)
- SQLite for items and reports
- pytest, ruff

## Features

- Reads free-text reports into category, colours, brand, station, day, and keywords
- Checks every fact against the message: a colour, brand, or day the rider didn't write is dropped and noted
- Works out dates in code: the model copies "last Tuesday", and Python turns it into a date
- Asks for more when it can't search yet, and adds the answer to what it already knows
- Scores matches with fixed rules and lists the reasons, so staff can see why an item came up
- Never tells the model what only the desk knows (the item's brand, where it was found, the answer to its proof question)
- Guards each draft: it goes back to the model with the problems listed, up to three tries, then a standard reply is used. Staff edits go through the same guard
- Pauses for review, and stays paused across a restart
- Reserves an item for one report at a time; a wrong proof answer puts it back
- Evals on labelled reports, with a keyword baseline to beat
- Runs without an API key, using the keyword rules and the standard reply

## Architecture

```
POST /reports
     │
     ▼
   read ──► check ──┬──► ask the rider for what's missing
  (model)           │
                    ▼
                  match ──┬──► stay open until something turns up
                    ▲     │
                    │     ▼
       not this one │   draft ◄──── fix ────┐
                    │  (model) ──► guard ───┘
                    │                │
                    └──── review ◄───┘
                         (staff) ──► approved: reserve the item, wait for proof
```

`desk/graph.py` holds the workflow, `desk/service.py` runs it and keeps items and reports in step with it. Dates, facts, matching, and the reply guard are plain functions, tested without a model.

## Project layout

```
strayglove/
├── .env.example
├── pyproject.toml
├── requirements.txt
├── tests/
└── src/strayglove/
    ├── main.py              # app factory, error handlers
    ├── config.py
    ├── models.py
    ├── seed.py              # demo shelf
    ├── evals.py             # strayglove-evals
    ├── eval_reports.jsonl   # labelled reports
    ├── api/                 # health, items, reports routers
    └── desk/
        ├── graph.py         # the workflow
        ├── service.py       # runs it; reviews, handovers
        ├── assistant.py     # prompts, OpenAI client, offline stand-in
        ├── facts.py         # checks what the model read
        ├── dates.py         # "last Tuesday" → a date
        ├── matching.py      # scoring
        ├── replies.py       # brief, guard, standard reply
        ├── vocabulary.py    # stations and colours
        └── store.py         # SQLite
```

## Setup

```bash
git clone https://github.com/<your-username>/strayglove.git
cd strayglove

python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
pip install -e ".[dev]"

cp .env.example .env   # Windows: copy .env.example .env
```

Set `OPENAI_API_KEY` in `.env` to use a model. Without one, the offline rules take over.

To use a local model instead, point it at any server that supports JSON-schema output, such as Ollama:

```bash
OPENAI_API_KEY=ollama
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_MODEL=qwen3.5:9b
OPENAI_REASONING_EFFORT=none
```

## Run

```bash
strayglove
# or
python -m strayglove
# or
uvicorn strayglove.main:app --reload
```

- Docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health (shows which assistant is in use)

Data is kept in `data/`. Delete the folder to start again with a fresh demo shelf.

## API overview

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness check |
| `GET` | `/api/v1/stations` | Stations on the line, in order |
| `GET` | `/api/v1/items` | Found items (`status`, `category`) |
| `POST` | `/api/v1/items` | Log a found item; returns the open reports it could belong to |
| `GET` | `/api/v1/items/{id}` | One found item |
| `GET` | `/api/v1/reports` | Lost reports (`status`) |
| `POST` | `/api/v1/reports` | Send a report: read, match, and draft |
| `GET` | `/api/v1/reports/{id}` | One report with its match, draft, and notes |
| `POST` | `/api/v1/reports/{id}/answer` | The rider's answer when more information was needed |
| `POST` | `/api/v1/reports/{id}/review` | `{"decision": "approve"}`, with an optional edited `text`, or `"reject"` |
| `POST` | `/api/v1/reports/{id}/handover` | `{"proof_ok": true}` once staff have compared the proof answer |
| `POST` | `/api/v1/reports/{id}/rematch` | Search again for an open report |

A report's status is `needs_info`, `open`, `review`, `awaiting_proof`, or `returned`. Errors are `400` for bad input, `404`, `409` for conflicts such as an item already reserved, `422` for malformed requests, and `502` when the model fails to read a message.

This is a staff-side API without logins: responses include proof answers. Put authentication in front of it before exposing it. An approved reply is stored on the report; no email is sent.

### Example

```bash
curl -X POST http://127.0.0.1:8000/api/v1/reports \
  -H "Content-Type: application/json" \
  -d "{\"contact_name\": \"Mia Chen\", \"text\": \"I left my navy umbrella at Linden Park yesterday, it has a wooden handle\"}"
```

```json
{
  "reference": "SG-0001",
  "status": "review",
  "facts": {
    "category": "umbrella",
    "colors": ["blue"],
    "brand": null,
    "station": "Linden Park",
    "lost_on": "2026-12-27",
    "keywords": ["wooden", "handle"]
  },
  "match": {
    "item_id": 1,
    "score": 100,
    "reasons": [
      "colour: blue",
      "same station: Linden Park",
      "found the same day",
      "described alike: wooden, handle"
    ]
  },
  "draft": "Dear Mia Chen, …",
  "reply": null
}
```

(Trimmed.) The umbrella on the shelf is a Fulton. The rider didn't say so, so the draft can't either.

```bash
# Approve the draft
curl -X POST http://127.0.0.1:8000/api/v1/reports/1/review \
  -H "Content-Type: application/json" -d "{\"decision\": \"approve\"}"

# The rider's answer was right
curl -X POST http://127.0.0.1:8000/api/v1/reports/1/handover \
  -H "Content-Type: application/json" -d "{\"proof_ok\": true}"
```

Reports to try with the demo shelf:

- my kid lost his bunny, long floppy ears, grey *(asks which day)*
- Lost my black umbrella at Mill Street two days ago
- I lost my jacket yesterday *(nothing matches; stays open)*

## Evals

```bash
strayglove-evals             # the assistant from .env
strayglove-evals --offline   # the keyword baseline
strayglove-evals --min 0.9   # exit with 1 below 90%, for CI
```

There are 18 labelled reports with misspelled stations, slang, corrections ("not the blue one"), a second item in the same message, and an attempt to give the model orders. Each run prints accuracy per field and every miss.

| Assistant | Fields right | Reports fully right |
|-----------|--------------|---------------------|
| Offline keyword rules | 86.7% | 8 / 18 |
| `qwen3.5:9b` (local, Ollama) | 100% | 18 / 18 |

Read these with care: the set is small, and the prompt was improved after looking at its misses (the first version scored 94.4%). Add reports from your own desk before trusting a number.

## Tests

No API key needed; the model client is tested against a fake server.

```bash
pytest
ruff check .
```

## License

MIT

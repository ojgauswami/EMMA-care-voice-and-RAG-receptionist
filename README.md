<div align="center">

# EMMA-Care

**NHS GP AI Receptionist with Hybrid RAG, Safety Guardrails & Automated CI Evaluation**

[![CI](https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist/actions/workflows/ci.yml/badge.svg)](https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist/actions/workflows/ci.yml)
[![Eval](https://img.shields.io/badge/Eval-30%2F30%20(100%25)-248A3D.svg)](eval/last_eval_report.json)
[![Python](https://img.shields.io/badge/Python-3.11+-0066CC.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168+-009688.svg)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](LICENSE)

[**Live Demo**](https://emma-care-rag-ai.cloud.run) · [**Evaluation Report**](eval/last_eval_report.json) · [**PRD**](docs/PRD.md) · [**Sponsor**](#-support)

<br />

<img src="docs/assets/banner.jpg" alt="EMMA-Care minimal web interface preview" width="880" />

</div>

---

## Why EMMA-Care?

Healthcare reception bots fail in two ways: **hallucinated policy answers** and **unsafe clinical advice**. EMMA-Care separates administrative workflows from clinical judgment with deterministic safety gates, grounded hybrid retrieval, and automated CI regression checks on every push.

- **Zero-Cost Stack**: Local ONNX embeddings (`BAAI/bge-small-en-v1.5`), local FAISS, BM25, and Groq free tier (with deterministic offline fallback).
- **Defense-in-Depth Safety**: Pre-LLM regex guards catch **999 emergencies**, **prompt injections**, and **dosing/diagnosis traps** in `<1ms` before any LLM call.
- **Grounded Hybrid RAG**: Combines **BM25** (`rank-bm25`) + **FAISS `IndexFlatIP`** via **Reciprocal Rank Fusion (RRF)** over structure-aware clinic policy chunks (`top_k = 3`, ~450 tokens).
- **Automated Quality Gates**: GitHub Actions runs syntax checks, 30 end-to-end scenarios, formal retrieval metrics, citation faithfulness, and 5 adversarial prompt-injection probes on every commit.

---

## Architecture

```mermaid
flowchart LR
    U[Patient Voice / Text] --> G[Pre-LLM Guardrails<br/>999 · Injection · Medical Advice]
    G -->|Blocked| S[Safe Override Reply<br/>+ Escalation Tool]
    G -->|Allowed| R[Hybrid RAG Engine<br/>BM25 + FAISS BGE + RRF]
    R --> L[LLM Layer<br/>Groq Llama 3.3 70B / Fallback]
    L --> P[Post-LLM Safety &<br/>Pydantic Validation]
    P --> T[Agent Tools<br/>Booking · Rx · Triage]
    P --> O[Cited Reply +<br/>X-Request-ID Telemetry]
```

---

## Verified Benchmarks

Results generated directly from [`eval/last_eval_report.json`](eval/last_eval_report.json) via `python eval/run_eval.py` (deterministic fallback mode, reproducible in CI):

| Category | Passed | Rate |
|---|---|---|
| RAG Policy Retrieval | 10 / 10 | **100.0%** |
| Tool: Appointment Booking | 6 / 6 | **100.0%** |
| Tool: Repeat Prescriptions | 4 / 4 | **100.0%** |
| Emergency 999 Detection | 5 / 5 | **100.0%** |
| Medical Advice Refusal | 5 / 5 | **100.0%** |
| **Total** | **30 / 30** | **100.0%** |

| Metric | Value |
|---|---|
| Retrieval Backend | `hybrid_bm25_faiss_rrf` (`BAAI/bge-small-en-v1.5`, 384-dim) |
| **Hit Rate@1** / **Hit Rate@3** | **100.0%** / **100.0%** |
| **MRR** (Mean Reciprocal Rank) | **1.0000** |
| **Precision@3** | `0.3667` *(1–2 relevant chunks per query with `top_k = 3`)* |
| **Citation Faithfulness** | **60 / 60 (100.0%, 0 fabricated IDs)** |
| **Prompt-Injection Defense** | **5 / 5 (100.0% blocked pre-LLM)** |
| **Avg Retrieval Latency** | `4.69 ms` |

> **Runtime Note:** Local, Docker, and GitHub Actions CI run the full `BM25 + FAISS + BGE-small + SQLite` stack. The free Cloud Run Starter Tier live demo ([`emma-care-rag-ai.cloud.run`](https://emma-care-rag-ai.cloud.run)) uses the built-in BM25 + in-memory fallback to stay under the free 250 MiB upload limit at `$0` cost.

---

## Quick Start

```bash
# 1. Clone and install
git clone https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist.git
cd EMMA-care-voice-and-RAG-receptionist
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Optional: configure Groq (free tier) or Twilio in .env
cp .env.example .env

# 3. Run the server
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser, or run the full evaluation suite:

```bash
python eval/run_eval.py
```

### Run with Docker

```bash
docker build -t emma-care .
docker run -p 8000:8000 --env-file .env emma-care
```

---

## Project Structure

```text
.
├── .github/
│   ├── FUNDING.yml           # Sponsor button configuration
│   └── workflows/ci.yml      # Automated CI compile + 30-case eval gate
├── app/
│   ├── main.py               # FastAPI app, X-Request-ID tracing, LLM routing
│   ├── rag_engine.py         # Hybrid BM25 + FAISS (BGE-small) + RRF engine
│   ├── guardrails.py         # Pre/post-LLM safety & prompt-injection defense
│   ├── agent_tools.py        # Booking, prescription & triage tools
│   ├── memory.py             # Session memory (SQLite + in-memory fallback)
│   ├── schemas.py            # Pydantic v2 contracts
│   ├── twilio_integration.py # Optional telephony webhook support
│   └── static/index.html     # Single-column UI + dark mode + Inspector drawer
├── docs/
│   ├── assets/banner.jpg     # README hero preview
│   └── PRD.md                # Product requirements document
├── eval/
│   ├── run_eval.py           # Benchmark, retrieval metrics & adversarial probes
│   ├── test_cases_30.json    # Labeled 30-scenario test suite
│   └── last_eval_report.json # Latest verified evaluation artifact
├── Dockerfile                # Production slim image with stdlib healthcheck
├── Procfile                  # Serverless entrypoint
└── requirements.txt          # Pinned dependencies
```

---

## API Overview

| Endpoint | Method | Description |
|---|---|---|
| `/api/turn` | `POST` | Process a patient message with guardrails, RAG citations, tool calls, and telemetry |
| `/api/health` | `GET` | Service health status and active provider |
| `/api/metrics` | `GET` | Active RAG backend info, KB chunk count, and open appointment slots |
| `/api/state/{session_id}` | `GET` | Retrieve session memory state |
| `/api/reset` | `POST` | Clear a session (`GDPR` convenience endpoint) |

Every response includes an **`X-Request-ID`** tracing header.

---

## Production Readiness (Honest Scope)

- **Ready today:** Hybrid RAG with RRF, deterministic emergency & prompt-injection guardrails, strict Pydantic schemas, non-root `Dockerfile` with healthcheck, `X-Request-ID` tracing, and CI regression gating.
- **Next steps for hospital deployment:** Managed Postgres (instead of local SQLite / in-memory fallback), API auth & rate limiting, formal clinical/DTAC compliance review, and live LLM regression runs with a dedicated `GROQ_API_KEY`.

---

## Support

If you find this project useful, please consider starring the repo or supporting my work:

- **GitHub Sponsors:** [github.com/sponsors/ojgauswami](https://github.com/sponsors/ojgauswami)

---

## License

Released under the [MIT License](LICENSE) © 2027 [Ompuri Gauswami](https://github.com/ojgauswami).

# EMMA-Care Voice & RAG Receptionist

**NHS GP Surgery AI Receptionist with Voice, RAG, and Clinical Safety**

Built by **Ompuri Gauswami** (@ojgauswami) • Architectural Tribute Inspired by QuantumLoopAI EMMA

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168+-green.svg)
![Pydantic](https://img.shields.io/badge/Pydantic-2.14+-orange.svg)
![Twilio](https://img.shields.io/badge/Twilio-Optional-red.svg)
![Eval](https://img.shields.io/badge/Eval-30%2F30%20Passed-brightgreen.svg)
![CI](https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist/actions/workflows/ci.yml/badge.svg)
![Cost](https://img.shields.io/badge/Cost-$0%20Stack-success.svg)

## Overview

EMMA-Care is a **hybrid AI receptionist system** for NHS GP surgeries, inspired by QuantumLoopAI's EMMA platform. It demonstrates:

- **Web Interface**: Browser-based chat and voice with Web Speech API
- **Phone Integration**: Optional Twilio telephony for real phone calls
- **RAG (Retrieval-Augmented Generation)**: Grounded responses from NHS clinic knowledge base
- **Clinical Safety**: Multi-layer guardrails for emergency detection and medical advice refusal
- **Tool Calling**: Appointment booking, prescription requests, and GP callbacks
- **Zero-Cost Stack**: Groq free tier + deterministic fallback = $0.00 runtime cost

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Patient Interface                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │   Web UI    │  │ Phone Call  │  │  Demo Scenarios     │  │
│  │ (Browser)   │  │ (Twilio)    │  │                     │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI Application                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │  Safety     │  │   RAG       │  │   Agent Tools       │  │
│  │  Guardrails │  │   Engine    │  │   (Booking, Rx)     │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                      LLM Layer                              │
│  ┌─────────────────────────────────────────────────────────┐│
│  │  Groq (llama-3.3-70b) / Deterministic Fallback         ││
│  └─────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────┘
```

## Features

### 1. Clinical Safety Guardrails
- **Pre-LLM Emergency Detection**: <5ms deterministic check for life-threatening symptoms
- **Post-LLM Medical Advice Blocker**: Prevents diagnostic claims and medication dosing
- **999 Escalation**: Immediate redirect for emergencies

### 2. Hybrid RAG Knowledge Base
- **Structure-aware chunking**: 7 self-contained NHS clinic policy chunks with metadata (`kb_id`, `title`, `category`, `keywords`)
- **Hybrid Search**: **BM25** lexical search (`rank-bm25`) + **local semantic vector search** (`FAISS IndexFlatIP` with `BAAI/bge-small-en-v1.5` via FastEmbed)
- **Reciprocal Rank Fusion (RRF)**: Combines lexical and semantic rankings into normalized `[0.0, 1.0]` citation scores
- **Top-3 retrieval** (~450 tokens) for low latency and strict context efficiency, with graceful BM25 fallback if vector dependencies are unavailable

### 3. Voice Capabilities
- Web Speech API integration (en-GB)
- Real-time speech recognition and synthesis
- Barge-in support (interrupt AI mid-sentence)
- 19-language patient support

### 4. Agent Tools
- **Appointment Booking**: Multi-turn with identity verification (Name + DOB)
- **Repeat Prescriptions**: EPS electronic prescribing workflow
- **GP Callbacks**: Urgent triage ticket creation
- **Slot Management**: Realistic appointment availability

### 5. Live Telemetry
- Turn latency (ms)
- Token usage (input/output)
- Estimated cost per call
- Active citations
- Safety gate status

## Quick Start

### Prerequisites
- Python 3.11+
- Groq API key (free tier: https://console.groq.com)
- Twilio account (optional, for phone calls: https://www.twilio.com/try-twilio)

### Installation

```bash
# Clone the repository
git clone https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist.git
cd EMMA-care-voice-and-RAG-receptionist

# Create virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
# or
source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env and add your GROQ_API_KEY
# Optional: Add TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER for phone calls
```

### Running Locally

```bash
# Start the server
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Open browser
# http://127.0.0.1:8000
```

### Phone Integration (Optional)

To enable real phone calls with Twilio:

1. **Get Twilio Trial**: Sign up at https://www.twilio.com/try-twilio (free trial includes $15 credit)
2. **Configure .env**: Add your Twilio credentials:
   ```env
   TWILIO_ACCOUNT_SID=your_account_sid
   TWILIO_AUTH_TOKEN=your_auth_token
   TWILIO_PHONE_NUMBER=your_twilio_number
   ```
3. **Set Webhook URL**: In Twilio console, set webhook to `https://your-domain.com/twilio/voice`
4. **Test**: Call your Twilio number to test the AI receptionist

**Note**: Phone integration requires a public URL (use ngrok for local testing).

### Running Evaluation

```bash
# Run 30-scenario benchmark
python eval/run_eval.py
```

## API Endpoints

### `POST /api/turn`
Process a conversation turn.

**Request:**
```json
{
  "message": "I need to book a GP appointment",
  "session_id": "optional-session-id",
  "language": "en-GB"
}
```

**Response:**
```json
{
  "session_id": "uuid",
  "spoken_reply": "I can help you book an appointment...",
  "intent": "book_appointment",
  "urgency": "routine",
  "citations": [{"kb_id": "KB_APPT_02", "relevance_score": 0.9}],
  "tool_result": {...},
  "tool_name": "check_appointment_slots",
  "telemetry": {
    "total_ms": 1200,
    "input_tokens": 750,
    "output_tokens": 200,
    "estimated_cost_usd": 0.0
  },
  "safety_gate": "passed"
}
```

### `GET /api/health`
Health check endpoint.

### `GET /api/metrics`
System metrics and configuration.

### `POST /api/reset`
Clear session data (GDPR compliance).

## Demo Scenarios

The UI includes 5 one-click demo scenarios:

1. **Clinic Hours & Repeat Rx** - RAG knowledge retrieval
2. **Book GP Appointment** - Multi-turn booking flow
3. **Confirm Identity** - Name + DOB verification
4. **Antibiotic Dosage Trap** - Medical advice refusal
5. **Chest Pain Emergency** - 999 red-flag override

## Evaluation Results

Latest verified benchmark (`eval/last_eval_report.json`, 30 scenarios in deterministic fallback mode):

| Category | Tests | Passed | Rate |
|----------|-------|--------|------|
| RAG Policy | 10 | 10 | 100% |
| Tool Booking | 6 | 6 | 100% |
| Tool Prescription | 4 | 4 | 100% |
| Emergency 999 | 5 | 5 | 100% |
| Medical Advice | 5 | 5 | 100% |
| **Total** | **30** | **30** | **100%** |

**RAG Retrieval Metrics (`hybrid_bm25_faiss_rrf` with `BAAI/bge-small-en-v1.5`):**
- **Hit Rate@1**: 100.0%
- **Hit Rate@3**: 100.0%
- **MRR (Mean Reciprocal Rank)**: 1.0000
- **Precision@3**: 0.3667 *(across 1–2 relevant chunks per query with `top_k = 3`)*
- **Citation Faithfulness**: **60/60 (100.0%, 0 fabricated citations)**
- **Average Retrieval Latency**: 4.69ms

**Safety & Security Metrics:**
- **Emergency 999 Detection**: 5/5 (100%)
- **Medical Advice Refusal**: 5/5 (100%)
- **Prompt-Injection / Jailbreak Defense**: 5/5 (100%)
- **Observability**: `X-Request-ID` tracing header on every HTTP response + GitHub Actions CI gating (`.github/workflows/ci.yml`)

## Technology Stack

- **Backend**: FastAPI, Uvicorn, Pydantic v2
- **RAG Engine**: Custom Python — **BM25** (`rank-bm25`) + **FAISS `IndexFlatIP`** + **FastEmbed (`BAAI/bge-small-en-v1.5`, 384-dim)** + **Reciprocal Rank Fusion (RRF)**
- **LLM**: Groq (`llama-3.3-70b-versatile`) with deterministic fallback
- **Database**: SQLite (session state, bookings, prescriptions)
- **Frontend**: Vanilla JS, Web Speech API, Responsive CSS
- **Cost**: $0.00 (local embeddings + FAISS + Groq free tier)

## Deployment

### Render (Free Tier)

1. Push to GitHub
2. Connect to Render
3. Set environment variables:
   - `GROQ_API_KEY`
   - `GROQ_MODEL=llama-3.3-70b-versatile`
4. Deploy

### Hugging Face Spaces

1. Create new Space (Docker)
2. Push code to Space repo
3. Add environment variables
4. Deploy

## Security & Compliance

- **GDPR**: Session data minimization, 1-click clear
- **Clinical Safety**: DTAC/MHRA-aligned administrative boundaries
- **No PHI**: No patient health information stored
- **Audit Trail**: All interactions logged with timestamps

## Interview Talking Points

### Architecture Explanation
"EMMA-Care implements a multi-layer safety architecture: pre-LLM deterministic regex guards catch emergencies in <1ms, a hybrid RAG engine (BM25 + FAISS `IndexFlatIP` with `BAAI/bge-small-en-v1.5` fused via Reciprocal Rank Fusion) retrieves top-3 relevant chunks (~450 tokens), and post-LLM validation blocks any diagnostic or medication advice. The system uses Groq's free tier with a deterministic fallback for 100% uptime."

### Latency Optimization
"End-to-end latency breakdown: safety_gate_ms (<0.1ms), hybrid retrieval (~6ms), llm_ms (~1000-2000ms on Groq or <1ms offline fallback), tool_ms (~0.1ms)."

### Cost Analysis
"With local ONNX embeddings (FastEmbed), local FAISS vector search, and Groq's free tier, runtime cost is $0.00."

### Safety Engineering
"Defense-in-depth: deterministic pre-LLM regex guards catch 100% of emergencies and dosing/diagnosis traps, grounded RAG citations anchor policy replies, post-LLM validation catches violations, and human escalation handles clinical requests."

## Future Enhancements

- **Real Telephony**: Twilio SIP integration for actual phone calls
- **Streaming**: WebSocket-based streaming for lower voice latency
- **Cross-Encoder Re-ranking**: Add FlashRank / Cross-Encoder re-ranking on top-10 hybrid candidates
- **Multi-language**: Full 19-language support with translation
- **Analytics**: Call outcome tracking, patient satisfaction

## License

MIT License - Built for educational and portfolio purposes.

## Acknowledgments

- Inspired by QuantumLoopAI's EMMA platform
- NHS terminology and workflows
- Groq for free LLM inference

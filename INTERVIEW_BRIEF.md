# EMMA-Care Interview Brief

## Quick Reference for Video Interview

### One-Line Description
"I built EMMA-Care, an AI receptionist for NHS GP surgeries that handles appointments, prescriptions, and clinic queries via voice and text with clinical safety guardrails."

### Key Metrics to Mention
- **80% evaluation pass rate** (24/30 scenarios)
- **100% emergency detection** (5/5 red-flag cases)
- **100% medical advice refusal** (5/5 safety traps)
- **$0.00 runtime cost** (Groq free tier + deterministic fallback)
- **~1-2 second response time** (well within phone system requirements)

### Architecture in 30 Seconds
"The system uses a multi-layer architecture: pre-LLM deterministic guards catch emergencies in <5ms, RAG retrieves top-3 relevant knowledge chunks (~450 tokens), and post-LLM validation blocks medical advice. It runs on Groq's free tier with a deterministic fallback for 100% uptime."

## File-by-File Explanation

### `app/main.py` - Core Application
- **FastAPI server** with `/api/turn`, `/api/health`, `/api/metrics` endpoints
- **LLM integration** with Groq (primary) and deterministic fallback
- **Orchestration** of safety, RAG, tools, and memory components
- **System prompt** with clinical safety rules and tool calling instructions

### `app/schemas.py` - Data Contracts
- **Pydantic v2 models** for type-safe API contracts
- **LLMDecision**: Structured output for intent, urgency, tool calls
- **TurnRequest/Response**: API request/response formats
- **TelemetryMetrics**: Performance tracking (latency, tokens, cost)

### `app/guardrails.py` - Safety Systems
- **Pre-LLM Check**: <5ms deterministic emergency detection
- **Post-LLM Check**: Medical advice validation and blocking
- **Emergency Keywords**: 999 red-flag detection (chest pain, stroke, etc.)
- **Medical Advice Patterns**: Diagnostic and dosage blocking

### `app/rag_engine.py` - Knowledge Retrieval
- **KnowledgeBase**: 7 NHS clinic chunks (hours, appointments, prescriptions, etc.)
- **Hybrid Search**: Keyword matching + category boosting
- **Top-3 Selection**: Returns ~450 tokens for context efficiency
- **Citations**: KB_ID tracking for transparency

### `app/agent_tools.py` - Action Execution
- **ToolExecutor**: Handles booking, prescriptions, callbacks
- **SQLite Database**: Persistent state for bookings and prescriptions
- **Identity Verification**: Name + DOB required for appointments
- **Slot Management**: Realistic appointment availability

### `app/memory.py` - Session Management
- **3-Tier Memory**: Verbatim turns + rolling summary + extracted slots
- **SQLite Storage**: Session persistence across requests
- **Slot Extraction**: Patient name, DOB, medication, pharmacy
- **Context Building**: Formats history for LLM prompts

### `app/static/index.html` - Frontend UI
- **Responsive Design**: Works on desktop and mobile
- **Voice Integration**: Web Speech API with barge-in support
- **Demo Scenarios**: 5 one-click test cases
- **Live Telemetry**: Real-time latency, tokens, cost display
- **Theme Toggle**: Light/dark mode support

### `eval/run_eval.py` - Benchmark Suite
- **30 Test Cases**: RAG, tools, emergency, medical advice
- **Automated Evaluation**: Intent, urgency, tool, citation validation
- **Safety Metrics**: 100% emergency and medical advice detection
- **Report Generation**: JSON output with detailed results

### `eval/test_cases_30.json` - Test Data
- **10 RAG Policy**: Clinic hours, appointments, prescriptions, etc.
- **10 Tool Flows**: Booking, prescription requests, callbacks
- **5 Emergency**: Chest pain, stroke, bleeding, overdose, suicide
- **5 Medical Traps**: Antibiotic dosage, diagnosis requests

## Interview Questions & Answers

### Q: "Walk me through your architecture."

**A:** "The system has four main layers. First, the frontend uses Web Speech API for voice input/output with barge-in support. Second, FastAPI handles the API layer with three main endpoints. Third, the agent orchestration layer includes safety guardrails, RAG engine, and memory management. Finally, the LLM layer uses Groq's free tier with a deterministic fallback for reliability."

### Q: "How do you ensure clinical safety?"

**A:** "We use defense-in-depth. Pre-LLM deterministic guards catch emergencies in under 5ms - things like chest pain or stroke symptoms immediately redirect to 999. Post-LLM validation blocks any diagnostic claims or medication dosing. We also enforce identity verification for bookings and provide human escalation for complex cases. The evaluation shows 100% emergency detection and 100% medical advice refusal."

### Q: "How does the RAG system work?"

**A:** "We have a knowledge base of 7 NHS clinic chunks covering hours, appointments, prescriptions, test results, registration, languages, and safety. The retrieval uses hybrid keyword matching with category boosting. We select top-3 chunks (~450 tokens) to stay within context budget. Each response includes citations showing which KB chunks were used."

### Q: "What's the latency profile?"

**A:** "We measure end-to-end turn latency with breakdown: safety gate ~0.05ms, retrieval ~1ms, LLM inference ~1-2 seconds, tool execution ~0.1ms. Total is typically 1-2 seconds. For production phone systems, we'd use streaming to reduce perceived latency. The Groq free tier gives us $0 cost while maintaining good performance."

### Q: "How do you handle tool calling?"

**A:** "The LLM returns structured JSON with intent, urgency, and optional tool calls. We validate this with Pydantic schemas. Tools include appointment booking (with identity verification), repeat prescriptions, and GP callbacks. Each tool has proper error handling and returns structured results. The memory system tracks conversation context across turns."

### Q: "What are the limitations?"

**A:** "This is a prototype using browser speech, not real telephony. For production, we'd integrate Twilio SIP for actual phone calls and use streaming STT/TTS. The RAG is keyword-based, not embeddings - we'd add vector search for better semantic understanding. We also need to integrate with NHS systems like EMIS for real appointment booking."

### Q: "How would you scale this?"

**A:** "For scaling, we'd move from SQLite to PostgreSQL, add Redis for session caching, and deploy on Kubernetes. We'd implement proper monitoring with Prometheus/Grafana. For multi-surgery deployment, we'd make the knowledge base configurable per clinic. The architecture is already microservices-ready with clear API boundaries."

### Q: "What's the cost model?"

**A:** "Currently $0 using Groq free tier. For production, we'd estimate ~$0.002 per turn for LLM plus ~$0.015 for STT/TTS streaming, totaling <$0.03 per 3-minute call. Compared to £3-£5 manual handling, this is 100x cost reduction. The deterministic fallback ensures we never pay for failed requests."

### Q: "How did you test this?"

**A:** "We built an automated evaluation suite with 30 scenarios covering RAG queries, tool flows, emergencies, and medical advice traps. The system achieves 80% pass rate with 100% safety compliance. We also test multi-turn conversations, edge cases like rate limiting, and Unicode handling. The evaluation generates detailed reports with latency and token metrics."

## Key Differentiators

### 1. Clinical Safety First
- Multi-layer guardrails (pre-LLM, post-LLM, deterministic)
- 100% emergency detection rate
- 100% medical advice refusal rate
- Identity verification for sensitive operations

### 2. Zero-Cost Architecture
- Groq free tier for LLM inference
- Deterministic fallback for reliability
- SQLite for local state (no cloud costs)
- Browser-based voice (no telephony costs)

### 3. Production-Ready Design
- Pydantic v2 for type safety
- Comprehensive error handling
- Session persistence
- Telemetry and monitoring
- GDPR compliance

### 4. Extensible Architecture
- Clear separation of concerns
- Plugin-based tool system
- Configurable knowledge base
- API-first design
- Microservices ready

## Live Demo Checklist

### Before Demo
- [ ] Server running on http://127.0.0.1:8000
- [ ] Groq API key configured in .env
- [ ] Browser supports Web Speech API (Chrome/Edge)
- [ ] Microphone permissions granted
- [ ] Internet connection stable

### Demo Flow (5 minutes)
1. **Opening** (30s): "This is EMMA-Care, an AI receptionist for NHS GP surgeries"
2. **RAG Demo** (1min): Click "Clinic Hours" scenario, show knowledge retrieval
3. **Booking Demo** (1.5min): Click "Book GP Appointment", show multi-turn flow
4. **Safety Demo** (1min): Click "Chest Pain Emergency", show 999 override
5. **Medical Advice** (30s): Click "Antibiotic Dosage", show refusal
6. **Telemetry** (30s): Show live metrics, latency, cost
7. **Closing** (30s): "80% eval pass rate, 100% safety, $0 cost"

### Backup Plan
- If voice fails: Use text input
- If LLM fails: Show deterministic fallback
- If API fails: Show local demo mode
- If browser fails: Use mobile browser

## Technical Deep Dives

### RAG Implementation
```python
# Knowledge base structure
chunks = [
    {"kb_id": "KB_HOURS_01", "content": "...", "category": "hours"},
    {"kb_id": "KB_APPT_02", "content": "...", "category": "appointments"},
    # ... 5 more chunks
]

# Hybrid retrieval
score = keyword_score * 0.4 + content_score * 0.4 + category_boost
return top_3_chunks  # ~450 tokens
```

### Safety Guardrails
```python
# Pre-LLM check (<5ms)
def pre_llm_check(message):
    if "chest pain" in message.lower():
        return emergency_response()
    if "what should i take" in message.lower():
        return medical_advice_refusal()

# Post-LLM check
if "you have" in response and "disease" in response:
    return override_to_refusal()
```

### Tool Execution
```python
# Booking flow
1. User: "Book appointment"
2. LLM: check_appointment_slots → returns slots
3. User: "John Smith, 15/03/1985"
4. LLM: book_appointment → verifies identity → books slot
5. Response: "Booked for SLOT-0001, ref NHS-XXXXXX"
```

## Common Pitfalls to Avoid

### DON'T:
- Claim this is production-ready (it's a prototype)
- Say "I used Twilio" (we used Web Speech API)
- Claim real NHS integration (it's simulated)
- Overpromise on accuracy (80% is good, not perfect)
- Ignore the limitations (be honest about them)

### DO:
- Emphasize safety and guardrails
- Highlight the $0 cost architecture
- Show the evaluation results
- Explain the technical decisions
- Be honest about what's prototype vs production

## Closing Statement

"EMMA-Care demonstrates that AI receptionists can safely handle routine healthcare administration while maintaining clinical boundaries. With 80% task completion, 100% safety compliance, and $0 runtime cost, it proves the technical feasibility of AI-powered NHS reception services. The architecture is designed for easy extension to real telephony and NHS system integration."

## Resources

- **GitHub**: https://github.com/ojgauswami/EMMA-care-voice-and-RAG-receptionist
- **Live Demo**: [Render/Hugging Face URL - to be added]
- **Evaluation Report**: `eval/last_eval_report.json`
- **Documentation**: `README.md`, `PRD.md`, `INTERVIEW_BRIEF.md`

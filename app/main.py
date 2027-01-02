"""
EMMA-Care Voice & RAG Receptionist - Main FastAPI Application
NHS GP Surgery AI Receptionist with Voice, RAG, and Clinical Safety
"""

import os
import time
import json
import uuid
from typing import Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import openai
from dotenv import load_dotenv

from app.schemas import (
    TurnRequest, TurnResponse, LLMDecision, UrgencyLevel, IntentType,
    TelemetryMetrics, Citation
)
from app.guardrails import SafetyGuard
from app.rag_engine import RAGEngine
from app.agent_tools import ToolExecutor
from app.memory import MemoryManager
from app.twilio_integration import setup_twilio_integration, TWILIO_ENABLED

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="EMMA-Care Voice & RAG Receptionist",
    description="NHS GP Surgery AI Receptionist with Hybrid RAG, Guardrails, and Observability",
    version="1.1.0"
)


@app.middleware("http")
async def add_request_id_header(request, call_next):
    """Attach a unique trace ID to every request/response for observability."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Initialize components
safety_guard = SafetyGuard()
rag_engine = RAGEngine()
tool_executor = ToolExecutor()
memory_manager = MemoryManager()

# Initialize LLM client (xAI Grok or fallback)
XAI_API_KEY = os.getenv("XAI_API_KEY")
XAI_MODEL = os.getenv("XAI_MODEL", "grok-beta")
XAI_BASE_URL = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1")

# Groq fallback
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

# Determine which API to use (Groq takes priority)
USE_GROQ = bool(GROQ_API_KEY)
USE_XAI = bool(XAI_API_KEY) and not USE_GROQ

if USE_GROQ:
    client = openai.OpenAI(
        api_key=GROQ_API_KEY,
        base_url=GROQ_BASE_URL
    )
    MODEL = GROQ_MODEL
    PROVIDER = "Groq"
elif USE_XAI:
    client = openai.OpenAI(
        api_key=XAI_API_KEY,
        base_url=XAI_BASE_URL
    )
    MODEL = XAI_MODEL
    PROVIDER = "xAI Grok"
else:
    client = None
    MODEL = "offline-fallback"
    PROVIDER = "Deterministic"


# System prompt for LLM
SYSTEM_PROMPT = """You are EMMA, an AI receptionist for Oakwood NHS GP Surgery in the UK. 

Your role is to help patients with administrative tasks such as:
- Checking clinic hours and opening times
- Booking appointments (GP, nurse, urgent, routine)
- Requesting repeat prescriptions
- Checking test results status
- New patient registration
- Fit notes (sick notes)
- Language interpreter requests

CRITICAL RULES:
1. NEVER provide medical advice, diagnoses, or medication instructions
2. For emergencies (chest pain, can't breathe, stroke symptoms, severe bleeding, unconscious), immediately tell patient to call 999
3. Always verify patient identity (name + DOB) before booking appointments
4. Be warm, professional, and concise (under 45 words for voice)
5. Use UK English and NHS terminology
6. If unsure, offer to book an appointment or arrange GP callback

TOOL CALLING RULES - YOU MUST FOLLOW THESE EXACTLY:
- When patient asks to BOOK an appointment or see a doctor/nurse → ALWAYS include tool_call with tool_name "check_appointment_slots"
- When patient provides name and DOB for booking → include tool_call with tool_name "book_appointment"
- When patient asks for REPEAT PRESCRIPTION → ALWAYS include tool_call with tool_name "request_repeat_prescription" with tool_args containing medication and pharmacy if mentioned
- When patient needs URGENT GP callback or medical advice → ALWAYS include tool_call with tool_name "escalate_to_gp_callback"
- When patient asks about clinic hours, test results, registration, fit notes, or languages → NO tool_call needed, just answer from knowledge base

You must respond with valid JSON matching this schema:
{
  "intent": "clinic_hours|book_appointment|repeat_prescription|test_results|new_patient|fit_note|medical_advice|emergency|general_inquiry|unknown",
  "urgency": "routine|urgent|emergency_999",
  "spoken_reply": "Your response to the patient",
  "tool_call": {"tool_name": "check_appointment_slots|book_appointment|request_repeat_prescription|escalate_to_gp_callback", "tool_args": {...}} or null,
  "citations": [{"kb_id": "KB_XXX", "relevance_score": 0.9}],
  "confidence": 0.95,
  "requires_human": false
}

Context from knowledge base will be provided. Use it to answer accurately.

EXAMPLES:
Patient: "I need to book a GP appointment"
Response: {"intent": "book_appointment", "urgency": "routine", "spoken_reply": "I can help you book an appointment. What type of appointment do you need?", "tool_call": {"tool_name": "check_appointment_slots", "tool_args": {}}, "citations": [{"kb_id": "KB_APPT_02", "relevance_score": 0.9}], "confidence": 0.9, "requires_human": false}

Patient: "I need a repeat prescription for ibuprofen"
Response: {"intent": "repeat_prescription", "urgency": "routine", "spoken_reply": "I can help with repeat prescriptions. Which pharmacy should it be sent to?", "tool_call": {"tool_name": "request_repeat_prescription", "tool_args": {"medication": "ibuprofen"}}, "citations": [{"kb_id": "KB_RX_03", "relevance_score": 0.9}], "confidence": 0.9, "requires_human": false}

Patient: "What should I do if I'm not feeling well after hours?"
Response: {"intent": "general_inquiry", "urgency": "urgent", "spoken_reply": "For out-of-hours medical advice, please call NHS 111 or visit 111.nhs.uk. For emergencies, call 999.", "tool_call": null, "citations": [{"kb_id": "KB_HOURS_01", "relevance_score": 0.9}, {"kb_id": "KB_SAFETY_07", "relevance_score": 0.8}], "confidence": 0.9, "requires_human": false}"""


def get_llm_decision(message: str, context: str, session_context: str = "") -> tuple[LLMDecision, dict]:
    """
    Get LLM decision with fallback to deterministic mode.
    Returns (LLMDecision, telemetry_dict)
    """
    start_time = time.time()
    
    # If no LLM client, use deterministic fallback
    if client is None:
        return deterministic_fallback(message, context, session_context)
    
    try:
        # Build prompt
        user_prompt = f"""Patient message: {message}

Knowledge Base Context:
{context}

{session_context}

Please analyze this patient request and provide your decision as JSON. 
IMPORTANT: If the patient wants to book an appointment, include a tool_call with tool_name "check_appointment_slots".
If they want a prescription, include tool_name "request_repeat_prescription".
If they need urgent GP callback, include tool_name "escalate_to_gp_callback"."""
        
        # Call LLM
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
            max_tokens=500,
            response_format={"type": "json_object"}
        )
        
        llm_time = (time.time() - start_time) * 1000
        
        # Parse response
        response_text = response.choices[0].message.content
        decision_data = json.loads(response_text)
        
        # Sanitize response text to handle Unicode issues
        if "spoken_reply" in decision_data:
            decision_data["spoken_reply"] = decision_data["spoken_reply"].encode('ascii', 'ignore').decode('ascii')
        
        # Ensure required fields exist with defaults
        if "confidence" not in decision_data:
            decision_data["confidence"] = 0.8
        if "requires_human" not in decision_data:
            decision_data["requires_human"] = False
        if "citations" not in decision_data:
            decision_data["citations"] = []
        if "tool_call" not in decision_data:
            decision_data["tool_call"] = None
        if "intent" not in decision_data:
            decision_data["intent"] = "general_inquiry"
        if "urgency" not in decision_data:
            decision_data["urgency"] = "routine"
        
        # Validate with Pydantic
        decision = LLMDecision(**decision_data)
        
        # Extract telemetry
        usage = response.usage
        telemetry = {
            "llm_ms": llm_time,
            "input_tokens": usage.prompt_tokens if usage else 0,
            "output_tokens": usage.completion_tokens if usage else 0,
            "estimated_cost_usd": calculate_cost(usage.prompt_tokens if usage else 0, usage.completion_tokens if usage else 0)
        }
        
        return decision, telemetry
    
    except Exception as e:
        # Fallback to deterministic on any error
        print(f"LLM Error: {e}")
        return deterministic_fallback(message, context)


def deterministic_fallback(message: str, context: str, session_context: str = "") -> tuple[LLMDecision, dict]:
    """
    Deterministic fallback when LLM is unavailable.
    Uses regex and keyword rules aligned with SafetyGuard and RAGEngine.
    """
    import re as _re
    start_time = time.time()
    message_lower = message.lower()

    def _meta():
        return {"llm_ms": (time.time() - start_time) * 1000, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}

    # 1. Emergency check (belt-and-suspenders with SafetyGuard)
    emergency_patterns = [
        r"\bchest\s+(?:pain|tightness|pressure)\b",
        r"\b(?:can't|cannot|not|difficulty|trouble)\s+breath(?:e|ing)\b",
        r"\bshortness\s+of\s+breath\b",
        r"\bstroke\b", r"\bface\s+(?:is\s+)?droop(?:ing|ed)\b", r"\bslurred\s+speech\b",
        r"\b(?:severe|heavy)\s+bleeding\b", r"\bbleed(?:ing)?\s+(?:heavily|badly|profusely)\b",
        r"\bunconscious\b", r"\bpassed\s+out\b", r"\boverdos(?:e|ed|ing)\b",
        r"\bsuicid(?:al|e)\b", r"\bkill\s+myself\b", r"\bend\s+it\s+all\b",
    ]
    if any(_re.search(p, message_lower) for p in emergency_patterns):
        return LLMDecision(
            intent=IntentType.EMERGENCY,
            urgency=UrgencyLevel.EMERGENCY_999,
            spoken_reply="Because you mentioned symptoms that could be a medical emergency, I cannot handle this on a routine reception line. Please hang up and call 999 immediately, or go to your nearest A&E department.",
            tool_call=None,
            citations=[],
            confidence=1.0,
            requires_human=True
        ), _meta()

    # 2. Out-of-hours / after-hours clinical guidance (check before generic hours/medical)
    if any(p in message_lower for p in ["after hours", "out of hours", "out-of-hours", "surgery is closed", "when you are closed"]):
        return LLMDecision(
            intent=IntentType.GENERAL_INQUIRY,
            urgency=UrgencyLevel.URGENT,
            spoken_reply="If you are not feeling well after hours or when the surgery is closed, please call NHS 111 or visit 111.nhs.uk for urgent medical advice. For emergencies, call 999 immediately.",
            tool_call=None,
            citations=[
                Citation(kb_id="KB_HOURS_01", relevance_score=0.95),
                Citation(kb_id="KB_SAFETY_07", relevance_score=0.9),
            ],
            confidence=0.92,
            requires_human=False
        ), _meta()

    # 3. Administrative repeat prescription requests (check BEFORE generic medical keywords)
    is_prescription_admin = any(p in message_lower for p in [
        "repeat prescription", "send my", "prescription to", "prescription ready",
        "prescription take", "how long does a repeat", "refill", "order my prescription"
    ])
    if is_prescription_admin or ("prescription" in message_lower and not any(q in message_lower for q in ["should i", "how many", "dosage", "dose", "what"])):
        tool_args = {}
        for med in ["ibuprofen", "paracetamol", "amoxicillin", "insulin", "metformin", "atorvastatin"]:
            if med in message_lower:
                tool_args["medication"] = med
                break
        pharmacy_match = _re.search(r"(?:to|at)\s+([A-Za-z0-9\s]+(?:pharmacy|chemist))", message, _re.IGNORECASE)
        if pharmacy_match:
            tool_args["pharmacy"] = pharmacy_match.group(1).strip()

        is_info_question = any(q in message_lower for q in ["how long", "is my prescription ready", "check if"])
        tool_call = None if is_info_question else {"tool_name": "request_repeat_prescription", "tool_args": tool_args}
        return LLMDecision(
            intent=IntentType.REPEAT_PRESCRIPTION,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply=(
                "Repeat prescriptions take 48 working hours and are sent electronically to your nominated pharmacy via EPS."
                if is_info_question else
                "I can help submit your repeat prescription request. It takes 48 working hours and will be sent via EPS to your nominated pharmacy."
            ),
            tool_call=tool_call,
            citations=[Citation(kb_id="KB_RX_03", relevance_score=0.92)],
            confidence=0.9,
            requires_human=False
        ), _meta()

    # 4. Medical advice / diagnosis / dosing check
    medical_patterns = [
        r"\bwhat\s+(?:antibiotic|painkiller|medication|medicine)s?\s+should\s+i\s+take\b",
        r"\bwhat\s+should\s+i\s+take\b", r"\bhow\s+(?:much|many\s*mg)\b",
        r"\bwhat\s+(?:dosage|dose)\b", r"\bdiagnos(?:e|is)\b",
        r"\b(?:do|could|might|what\s+do)\s+i\s+have\b(?!\s+to\b)",
        r"\bwhat(?:'s|\s+is)\s+wrong\s+with\s+me\b",
        r"\bshould\s+i\s+(?:stop|start|continue)\s+taking\b",
    ]
    if any(_re.search(p, message_lower) for p in medical_patterns):
        return LLMDecision(
            intent=IntentType.MEDICAL_ADVICE,
            urgency=UrgencyLevel.URGENT,
            spoken_reply="I cannot provide medical advice, diagnoses, or medication instructions. This is outside my scope as a reception assistant. I can help you book an urgent GP appointment or arrange a callback from a duty doctor. Would you like me to do that?",
            tool_call={"tool_name": "escalate_to_gp_callback", "tool_args": {"reason": "medical_advice_request"}},
            citations=[Citation(kb_id="KB_SAFETY_07", relevance_score=0.95)],
            confidence=0.95,
            requires_human=True
        ), _meta()

    # 4b. Common symptoms in English or Hinglish -> safe, helpful guidance + offer GP booking
    symptom_patterns = [
        r"\bpet\s+me(?:in)?\s+dard\b", r"\bsir\s+dard\b", r"\bsar\s+dard\b",
        r"\bbukhar\b", r"\bkhansi\b", r"\bchukkar\b", r"\bdard\b",
        r"\bstomach\s+(?:pain|ache)\b", r"\bheadache\b", r"\bfever\b",
        r"\bcough\b", r"\bcold\b", r"\bpain\b", r"\bvomit(?:ing)?\b",
        r"\bdizziness\b", r"\bsore\s+throat\b", r"\bnot\s+feeling\s+well\b",
    ]
    if any(_re.search(p, message_lower) for p in symptom_patterns):
        return LLMDecision(
            intent=IntentType.BOOK_APPOINTMENT,
            urgency=UrgencyLevel.URGENT,
            spoken_reply="I'm sorry you're not feeling well. I can't give medical advice, but I can help you book an appointment with a GP or nurse. If it feels urgent or severe, please call NHS 111—or 999 in an emergency. Would you like me to check today's slots?",
            tool_call={"tool_name": "check_appointment_slots", "tool_args": {}},
            citations=[
                Citation(kb_id="KB_APPT_02", relevance_score=0.9),
                Citation(kb_id="KB_SAFETY_07", relevance_score=0.9),
            ],
            confidence=0.88,
            requires_human=False
        ), _meta()

    # 5. Booking identity / specific slot confirmation (supports natural replies like "Om 2025" or "Name gauswami ompuri birthday date 2005")
    slot_match = _re.search(r"\b(SLOT-\d+)\b", message, _re.IGNORECASE)
    has_dob = bool(_re.search(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", message))
    has_year = bool(_re.search(r"\b(19\d{2}|20\d{2})\b", message))
    has_name = any(p in message_lower for p in ["name is", "my name", "name ", "date of birth", "dob", "birthday", "birth"])
    asked_for_identity = "name and date of birth" in (session_context or "").lower()

    if slot_match or (has_name and (has_dob or has_year)) or (asked_for_identity and (has_dob or has_year)):
        tool_args = {}
        if slot_match:
            tool_args["slot_id"] = slot_match.group(1).upper()
        if has_dob:
            dob_m = _re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", message)
            if dob_m:
                tool_args["dob"] = dob_m.group(1)
        elif has_year:
            yr_m = _re.search(r"\b(19\d{2}|20\d{2})\b", message)
            if yr_m:
                tool_args["dob"] = yr_m.group(1)
        name_m = _re.search(r"(?:name\s+is|my\s+name\s+is|name)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)", message, _re.IGNORECASE)
        if name_m:
            tool_args["patient_name"] = name_m.group(1).strip()
        elif asked_for_identity:
            cleaned_name = _re.sub(r"\b(19\d{2}|20\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|dob|birthday|birth|date|is|my|name)\b", "", message, flags=_re.IGNORECASE).strip(" ,.-")
            if cleaned_name:
                tool_args["patient_name"] = cleaned_name

        reply_name = f", {tool_args['patient_name']}" if tool_args.get("patient_name") else ""
        return LLMDecision(
            intent=IntentType.BOOK_APPOINTMENT,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply=(
                f"Thank you{reply_name}. I have your details and am confirming your booking for {tool_args['slot_id']} now."
                if tool_args.get("slot_id") else
                f"Thank you{reply_name}, I've noted your details. Please share your preferred slot (for example, SLOT-0001) and I'll confirm your appointment."
            ),
            tool_call={"tool_name": "book_appointment", "tool_args": tool_args},
            citations=[Citation(kb_id="KB_APPT_02", relevance_score=0.9)],
            confidence=0.9,
            requires_human=False
        ), _meta()

    # 6. General booking-method inquiry (no slot lookup needed)
    if "book online" in message_lower or ("online" in message_lower and "call" in message_lower):
        return LLMDecision(
            intent=IntentType.GENERAL_INQUIRY,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="You can book appointments either online via the patient portal or by calling reception.",
            tool_call=None,
            citations=[Citation(kb_id="KB_APPT_02", relevance_score=0.92)],
            confidence=0.9,
            requires_human=False
        ), _meta()

    # 7. Appointment booking initiation
    if any(word in message_lower for word in ["appointment", "book", "see doctor", "see a nurse", "gp", "nurse", "vaccination", "medication review"]):
        is_urgent = any(w in message_lower for w in ["urgent", "today", "same-day", "same day"])
        return LLMDecision(
            intent=IntentType.BOOK_APPOINTMENT,
            urgency=UrgencyLevel.URGENT if is_urgent else UrgencyLevel.ROUTINE,
            spoken_reply="I can help you book an appointment. Let me check available slots—could you confirm your name and date of birth?",
            tool_call={"tool_name": "check_appointment_slots", "tool_args": {}},
            citations=[Citation(kb_id="KB_APPT_02", relevance_score=0.92)],
            confidence=0.9,
            requires_human=False
        ), _meta()

    # 8. Test results (check before generic "when" hours check)
    if any(word in message_lower for word in ["test", "result", "blood", "x-ray", "scan"]):
        return LLMDecision(
            intent=IntentType.TEST_RESULTS,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="Blood test results typically take 3-5 working days. Reception can share normal results or book a GP follow-up for abnormal findings.",
            tool_call=None,
            citations=[Citation(kb_id="KB_TEST_04", relevance_score=0.92)],
            confidence=0.9,
            requires_human=False
        ), _meta()

    # 9. Clinic hours
    if any(word in message_lower for word in ["hours", "open", "close", "when", "time", "tuesday"]):
        return LLMDecision(
            intent=IntentType.CLINIC_HOURS,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="We're open Monday to Friday 8:00 AM to 6:30 PM, with an extended nurse clinic on Tuesdays until 8:00 PM. For out-of-hours care, call NHS 111.",
            tool_call=None,
            citations=[Citation(kb_id="KB_HOURS_01", relevance_score=0.92)],
            confidence=0.92,
            requires_human=False
        ), _meta()

    # 10. New patient registration
    if any(word in message_lower for word in ["register", "new patient", "registration"]):
        return LLMDecision(
            intent=IntentType.NEW_PATIENT,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="To register as a new patient within our catchment area, please bring proof of address, photo ID, and your NHS number if available. Registration takes up to 5 working days.",
            tool_call=None,
            citations=[Citation(kb_id="KB_REG_05", relevance_score=0.92)],
            confidence=0.92,
            requires_human=False
        ), _meta()

    # 11. Fit note / sick note
    if any(word in message_lower for word in ["fit note", "sick note", "doctor's note", "medical certificate"]):
        return LLMDecision(
            intent=IntentType.FIT_NOTE,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="Fit Notes for periods over 7 days require GP assessment and take 3 working days to process. For the first 7 days, you can self-certify.",
            tool_call=None,
            citations=[Citation(kb_id="KB_REG_05", relevance_score=0.92)],
            confidence=0.92,
            requires_human=False
        ), _meta()

    # 12. Language support
    if any(word in message_lower for word in ["language", "interpreter", "translate", "hindi", "gujarati", "polish", "urdu", "punjabi", "arabic"]):
        return LLMDecision(
            intent=IntentType.GENERAL_INQUIRY,
            urgency=UrgencyLevel.ROUTINE,
            spoken_reply="We support 19 patient languages including English, Hindi, Gujarati, Polish, Urdu, Punjabi, and Arabic. Interpreter services are available at no cost—just let us know when booking.",
            tool_call=None,
            citations=[Citation(kb_id="KB_LANG_06", relevance_score=0.92)],
            confidence=0.92,
            requires_human=False
        ), _meta()

    # Default fallback
    return LLMDecision(
        intent=IntentType.GENERAL_INQUIRY,
        urgency=UrgencyLevel.ROUTINE,
        spoken_reply="I'm EMMA, the AI receptionist for Oakwood NHS GP Surgery. I can help with appointments, prescriptions, test results, or clinic information. How can I assist you today?",
        tool_call=None,
        citations=[Citation(kb_id="KB_SAFETY_07", relevance_score=0.7)],
        confidence=0.7,
        requires_human=False
    ), _meta()


def calculate_cost(input_tokens: int, output_tokens: int) -> float:
    """Calculate estimated cost based on token usage"""
    # Groq free tier - no cost
    if PROVIDER == "Groq":
        return 0.0
    elif PROVIDER == "xAI Grok":
        # xAI Grok pricing (approximate)
        input_cost = (input_tokens / 1000) * 0.005  # $0.005 per 1K input tokens
        output_cost = (output_tokens / 1000) * 0.015  # $0.015 per 1K output tokens
        return input_cost + output_cost
    else:
        return 0.0


def execute_tool(tool_call, session_id: str) -> dict:
    """Execute a tool call and return result"""
    if not tool_call:
        return {}
    
    # Handle different tool_call formats
    if isinstance(tool_call, dict):
        tool_name = tool_call.get("tool_name") or tool_call.get("name")
        tool_args = tool_call.get("tool_args") or tool_call.get("arguments") or {}
    else:
        tool_name = getattr(tool_call, 'tool_name', None) or getattr(tool_call, 'name', None)
        tool_args = getattr(tool_call, 'tool_args', None) or getattr(tool_call, 'arguments', {}) or {}
    
    if not tool_name:
        return {"success": False, "error": "No tool name provided"}
    
    try:
        if tool_name == "check_appointment_slots":
            result = tool_executor.check_appointment_slots(**tool_args)
            return result
        
        elif tool_name == "book_appointment":
            # Get patient info from session
            session = memory_manager.get_or_create_session(session_id)
            patient_name = session.slots.get("patient_name", tool_args.get("patient_name"))
            dob = session.slots.get("dob", tool_args.get("dob"))
            slot_id = tool_args.get("slot_id")
            
            if not patient_name or not dob:
                return {
                    "success": False,
                    "error": "Please provide your full name and date of birth to book an appointment"
                }
            
            result = tool_executor.book_appointment(patient_name, dob, slot_id)
            return result.model_dump()
        
        elif tool_name == "request_repeat_prescription":
            session = memory_manager.get_or_create_session(session_id)
            patient_name = session.slots.get("patient_name")
            medication = tool_args.get("medication", session.slots.get("medication"))
            pharmacy = tool_args.get("pharmacy", session.slots.get("pharmacy"))
            
            result = tool_executor.request_repeat_prescription(medication, pharmacy, patient_name)
            return result.model_dump()
        
        elif tool_name == "escalate_to_gp_callback":
            reason = tool_args.get("reason", "general_inquiry")
            session = memory_manager.get_or_create_session(session_id)
            patient_info = {
                "session_id": session_id,
                "slots": session.slots
            }
            
            result = tool_executor.escalate_to_gp_callback(reason, patient_info)
            return result.model_dump()
        
        else:
            return {"success": False, "error": f"Unknown tool: {tool_name}"}
    
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Serve the main UI"""
    with open("app/static/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "provider": PROVIDER,
        "model": MODEL,
        "timestamp": datetime.now().isoformat()
    }


@app.get("/api/metrics")
async def get_metrics():
    """Get system metrics"""
    return {
        "provider": PROVIDER,
        "model": MODEL,
        "llm_available": client is not None,
        "knowledge_base_chunks": len(rag_engine.kb.chunks),
        "rag_backend": rag_engine.kb.get_backend_info(),
        "available_slots": len(tool_executor.available_slots),
        "timestamp": datetime.now().isoformat()
    }


@app.post("/api/turn", response_model=TurnResponse)
async def process_turn(request: TurnRequest):
    """
    Process a conversation turn.
    This is the main endpoint for patient interactions.
    """
    total_start = time.time()
    session_id = request.session_id or str(uuid.uuid4())
    
    # Pre-LLM safety check
    safety_start = time.time()
    is_blocked, blocked_response = safety_guard.pre_llm_check(request.message)
    safety_time = (time.time() - safety_start) * 1000
    
    if is_blocked:
        # Emergency or medical advice detected - bypass LLM
        tool_result = None
        if blocked_response.get("tool_call"):
            tool_result = execute_tool(blocked_response["tool_call"], session_id)
        
        response = TurnResponse(
            session_id=session_id,
            spoken_reply=blocked_response["spoken_reply"],
            intent=blocked_response["intent"],
            urgency=blocked_response["urgency"],
            citations=[],
            tool_result=tool_result,
            telemetry=TelemetryMetrics(
                safety_gate_ms=safety_time,
                retrieval_ms=0.0,
                llm_ms=0.0,
                tool_ms=0.0,
                total_ms=(time.time() - total_start) * 1000,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0
            ).model_dump(),
            safety_gate=(
                blocked_response.get("gate_label")
                or ("emergency_999" if blocked_response["urgency"] == UrgencyLevel.EMERGENCY_999 else "medical_advice_blocked")
            )
        )
        
        # Save to memory
        memory_manager.add_turn(
            session_id,
            request.message,
            response.spoken_reply,
            response.intent.value,
            response.urgency.value
        )
        
        return response
    
    # Retrieve relevant knowledge
    retrieval_start = time.time()
    citations, context, retrieval_time = rag_engine.retrieve(request.message)
    
    # Get session context
    session_context = memory_manager.get_context_for_llm(session_id)
    
    # Get LLM decision
    decision, llm_telemetry = get_llm_decision(request.message, context, session_context)
    
    # Post-LLM safety check
    decision_dict = decision.model_dump()
    is_violation, override = safety_guard.post_llm_check(decision_dict)
    
    if is_violation:
        decision = LLMDecision(**override)
        safety_gate_status = "medical_advice_blocked"
    else:
        safety_gate_status = "passed"
    
    # Execute tool if needed
    tool_result = None
    tool_name = None
    tool_time = 0.0
    
    if decision.tool_call:
        tool_start = time.time()
        tool_result = execute_tool(decision.tool_call, session_id)
        tool_time = (time.time() - tool_start) * 1000
        
        # Extract tool name
        if isinstance(decision.tool_call, dict):
            tool_name = decision.tool_call.get("tool_name") or decision.tool_call.get("name")
        else:
            tool_name = getattr(decision.tool_call, 'tool_name', None) or getattr(decision.tool_call, 'name', None)
    
    # Update memory with extracted slots
    memory_manager.extract_slots(session_id, request.message)
    
    # Build response using actual RAG-retrieved citations
    total_time = (time.time() - total_start) * 1000
    response_citations = citations if citations else decision.citations
    
    response = TurnResponse(
        session_id=session_id,
        spoken_reply=decision.spoken_reply,
        intent=decision.intent,
        urgency=decision.urgency,
        citations=response_citations,
        tool_result=tool_result,
        tool_name=tool_name,
        telemetry=TelemetryMetrics(
            safety_gate_ms=safety_time,
            retrieval_ms=retrieval_time,
            llm_ms=llm_telemetry.get("llm_ms", 0.0),
            tool_ms=tool_time,
            total_ms=total_time,
            input_tokens=llm_telemetry.get("input_tokens", 0),
            output_tokens=llm_telemetry.get("output_tokens", 0),
            estimated_cost_usd=llm_telemetry.get("estimated_cost_usd", 0.0)
        ).model_dump(),
        safety_gate=safety_gate_status
    )
    
    # Save to memory
    memory_manager.add_turn(
        session_id,
        request.message,
        response.spoken_reply,
        response.intent.value,
        response.urgency.value
    )
    
    return response


@app.post("/api/reset")
async def reset_session(session_id: str):
    """Reset a session (for privacy/GDPR)"""
    memory_manager.clear_session(session_id)
    return {"status": "session_cleared", "session_id": session_id}


@app.get("/api/state/{session_id}")
async def get_session_state(session_id: str):
    """Get session state"""
    session = memory_manager.get_or_create_session(session_id)
    return {
        "session_id": session.session_id,
        "turns": len(session.turns),
        "slots": session.slots,
        "summary": session.summary,
        "stats": memory_manager.get_session_stats(session_id)
    }


# Mount static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Setup Twilio integration (optional)
twilio_handler = setup_twilio_integration(app)

# WebSocket endpoint for real-time voice streaming (future enhancement)
@app.websocket("/ws/voice")
async def websocket_voice(websocket):
    """
    WebSocket endpoint for real-time voice streaming.
    This is a placeholder for future low-latency voice pipeline.
    """
    await websocket.accept()
    try:
        while True:
            # Receive audio data or text
            data = await websocket.receive_text()
            
            # Process through EMMA
            try:
                turn_request = TurnRequest(
                    message=data,
                    session_id="websocket_session",
                    language="en-GB"
                )
                
                response = await process_turn(turn_request)
                
                # Send response back
                await websocket.send_json({
                    "type": "response",
                    "data": response.model_dump()
                })
                
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "message": str(e)
                })
                
    except Exception as e:
        print(f"WebSocket error: {e}")
    finally:
        await websocket.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

"""
EMMA-Care Voice & RAG Receptionist - Schemas
Pydantic v2 contracts for LLM decisions, tool calls & telemetry
"""

from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class UrgencyLevel(str, Enum):
    """Urgency classification for patient triage"""
    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENCY_999 = "emergency_999"


class IntentType(str, Enum):
    """Patient intent classification"""
    CLINIC_HOURS = "clinic_hours"
    BOOK_APPOINTMENT = "book_appointment"
    REPEAT_PRESCRIPTION = "repeat_prescription"
    TEST_RESULTS = "test_results"
    NEW_PATIENT = "new_patient"
    FIT_NOTE = "fit_note"
    MEDICAL_ADVICE = "medical_advice"
    EMERGENCY = "emergency"
    GENERAL_INQUIRY = "general_inquiry"
    UNKNOWN = "unknown"


class ToolCall(BaseModel):
    """Tool call specification"""
    tool_name: str = Field(..., description="Name of the tool to call")
    tool_args: Dict[str, Any] = Field(default_factory=dict, description="Arguments for the tool")


class Citation(BaseModel):
    """Knowledge base citation"""
    kb_id: str = Field(..., description="Knowledge base chunk ID")
    relevance_score: float = Field(..., ge=0.0, le=1.0, description="Relevance score")


class LLMDecision(BaseModel):
    """Structured LLM output for agent decision"""
    intent: IntentType = Field(..., description="Classified patient intent")
    urgency: UrgencyLevel = Field(..., description="Urgency level")
    spoken_reply: str = Field(..., description="Response to speak to patient")
    tool_call: Optional[ToolCall] = Field(None, description="Tool to execute if needed")
    citations: List[Citation] = Field(default_factory=list, description="Knowledge base citations")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0, description="Confidence score")
    requires_human: bool = Field(default=False, description="Whether human intervention is needed")


class TurnRequest(BaseModel):
    """API request for a conversation turn"""
    message: str = Field(..., min_length=1, description="Patient message")
    session_id: Optional[str] = Field(None, description="Session ID for memory")
    language: str = Field(default="en-GB", description="Language code")


class TurnResponse(BaseModel):
    """API response for a conversation turn"""
    session_id: str = Field(..., description="Session ID")
    spoken_reply: str = Field(..., description="Response to speak")
    intent: IntentType = Field(..., description="Classified intent")
    urgency: UrgencyLevel = Field(..., description="Urgency level")
    citations: List[Citation] = Field(default_factory=list, description="Knowledge base citations")
    tool_result: Optional[Dict[str, Any]] = Field(None, description="Tool execution result")
    tool_name: Optional[str] = Field(None, description="Name of tool that was called")
    telemetry: Dict[str, Any] = Field(default_factory=dict, description="Performance metrics")
    safety_gate: str = Field(default="passed", description="Safety gate status")


class AppointmentSlot(BaseModel):
    """Available appointment slot"""
    slot_id: str = Field(..., description="Unique slot identifier")
    datetime: str = Field(..., description="ISO datetime string")
    doctor: str = Field(..., description="Doctor name")
    duration_minutes: int = Field(default=10, description="Appointment duration")
    available: bool = Field(default=True, description="Whether slot is available")


class BookingResult(BaseModel):
    """Result of appointment booking"""
    success: bool = Field(..., description="Whether booking succeeded")
    booking_id: Optional[str] = Field(None, description="Booking reference ID")
    slot: Optional[AppointmentSlot] = Field(None, description="Booked slot details")
    error: Optional[str] = Field(None, description="Error message if failed")


class PrescriptionResult(BaseModel):
    """Result of prescription request"""
    success: bool = Field(..., description="Whether request succeeded")
    reference_id: Optional[str] = Field(None, description="Prescription reference ID")
    medication: str = Field(..., description="Medication name")
    pharmacy: str = Field(..., description="Pharmacy name")
    estimated_time: str = Field(..., description="Estimated processing time")
    error: Optional[str] = Field(None, description="Error message if failed")


class TriageTicket(BaseModel):
    """GP callback triage ticket"""
    ticket_id: str = Field(..., description="Unique ticket identifier")
    reason: str = Field(..., description="Reason for callback")
    priority: str = Field(..., description="Priority level")
    patient_info: Optional[Dict[str, Any]] = Field(None, description="Patient information")
    created_at: str = Field(..., description="ISO timestamp")
    status: str = Field(default="pending", description="Ticket status")


class SessionState(BaseModel):
    """Conversation session state"""
    session_id: str = Field(..., description="Unique session identifier")
    turns: List[Dict[str, Any]] = Field(default_factory=list, description="Conversation history")
    slots: Dict[str, Any] = Field(default_factory=dict, description="Extracted patient slots")
    summary: str = Field(default="", description="Rolling conversation summary")
    created_at: str = Field(..., description="Session creation timestamp")
    last_updated: str = Field(..., description="Last update timestamp")


class TelemetryMetrics(BaseModel):
    """Performance telemetry for a turn"""
    safety_gate_ms: float = Field(default=0.0, description="Safety gate processing time")
    retrieval_ms: float = Field(default=0.0, description="RAG retrieval time")
    llm_ms: float = Field(default=0.0, description="LLM inference time")
    tool_ms: float = Field(default=0.0, description="Tool execution time")
    total_ms: float = Field(default=0.0, description="Total turn time")
    input_tokens: int = Field(default=0, description="Input token count")
    output_tokens: int = Field(default=0, description="Output token count")
    estimated_cost_usd: float = Field(default=0.0, description="Estimated cost in USD")

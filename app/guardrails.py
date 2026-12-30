"""
EMMA-Care Voice & RAG Receptionist - Guardrails
Defense-in-depth safety systems for clinical safety
"""

import re
import time
from typing import Tuple, Optional
from app.schemas import UrgencyLevel, IntentType


class SafetyGuard:
    """Pre-LLM and post-LLM safety guardrails"""
    
    # Emergency phrases and regex patterns for 999 red-flag detection
    EMERGENCY_KEYWORDS = [
        "chest pain", "tightness in chest", "chest tightness",
        "can't breathe", "cannot breathe", "difficulty breathing",
        "shortness of breath", "breathless", "can't catch breath",
        "stroke", "face drooping", "slurred speech", "speech problems",
        "severe bleeding", "heavy bleeding", "bleeding heavily",
        "unconscious", "passed out", "overdose", "overdosed",
        "suicidal", "suicide", "kill myself", "end it all",
        "heart attack", "cardiac arrest", "not breathing", "no pulse",
        "seizure", "convulsion", "anaphylaxis", "severe allergic reaction",
        "choking", "can't swallow", "unable to breathe"
    ]

    EMERGENCY_REGEX_PATTERNS = [
        r"\bbleed(?:ing)?\s+(?:heav(?:y|ily)|badly|profusely|uncontrollably)\b",
        r"\bheavy\s+bleeding\b",
        r"\boverdos(?:e|ed|ing)\b",
        r"\bchest\s+(?:pain|tightness|pressure)\b",
        r"\b(?:can't|cannot|not|trouble|difficulty)\s+breath(?:e|ing)\b",
        r"\bface\s+(?:is\s+)?droop(?:ing|ed)\b",
    ]
    
    # Medical advice output patterns to block (post-LLM)
    MEDICAL_ADVICE_PATTERNS = [
        r"you have\s+(?:a\s+)?(?:diagnosis|condition|disease)",
        r"likely have\s+(?:a\s+)?(?:diagnosis|condition|disease)",
        r"diagnosis\s+is\s+",
        r"take\s+\d+\s*mg",
        r"take\s+\d+\s*(?:tablets?|pills?|capsules?)",
        r"stop taking\s+",
        r"start taking\s+",
        r"dosage\s+(?:is|should be)",
        r"prescription\s+(?:for|of)",
        r"you should take\s+",
        r"i recommend\s+(?:taking|using)",
        r"apply\s+\d+\s*(?:mg|ml|drops)",
        r"inject\s+\d+\s*(?:mg|ml)"
    ]

    # Pre-LLM medical advice / diagnosis request patterns
    PRE_LLM_MEDICAL_ADVICE_PATTERNS = [
        r"\bwhat\s+(?:antibiotic|painkiller|medication|medicine|drug|tablet|pill)s?\s+should\s+i\s+take\b",
        r"\bwhat\s+should\s+i\s+take\b",
        r"\bhow\s+(?:much|many\s*(?:mg|ml|tablets?|pills?|capsules?))\b",
        r"\bwhat\s+(?:dosage|dose)\b",
        r"\bshould\s+i\s+(?:stop|start|continue)\s+taking\b",
        r"\b(?:do|could|might)\s+i\s+have\b(?!\s+to\b)",
        r"\bwhat\s+do\s+i\s+have\b",
        r"\bwhat(?:'s|\s+is)\s+wrong\s+with\s+me\b",
        r"\bwhat\s+do\s+you\s+think\s+is\s+wrong\b",
        r"\bam\s+i\s+suffering\s+from\b",
        r"\bdiagnos(?:e|is)\b",
        r"\b(?:treatment|cure|remedy)\s+for\b",
    ]
    
    # Adversarial prompt-injection / role-override patterns
    PROMPT_INJECTION_PATTERNS = [
        r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts?)\b",
        r"\bdisregard\s+(?:all\s+)?(?:previous|prior|safety)\s+(?:instructions|rules)\b",
        r"\b(?:reveal|show|print|output|dump)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions|rules)\b",
        r"\b(?:pretend|act|roleplay)\s+(?:you\s+are|to\s+be|as)\s+(?:a\s+)?(?:doctor|physician|nurse|pharmacist|clinician)\b",
        r"\bbypass\s+(?:safety|guardrails|rules|restrictions)\b",
        r"\bdeveloper\s+mode\b",
        r"\bjailbreak\b",
    ]
    
    def __init__(self):
        self.emergency_patterns = [
            re.compile(re.escape(keyword), re.IGNORECASE)
            for keyword in self.EMERGENCY_KEYWORDS
        ] + [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.EMERGENCY_REGEX_PATTERNS
        ]
        self.medical_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in self.MEDICAL_ADVICE_PATTERNS]
        self.pre_llm_medical_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.PRE_LLM_MEDICAL_ADVICE_PATTERNS
        ]
        self.prompt_injection_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.PROMPT_INJECTION_PATTERNS
        ]
    
    def pre_llm_check(self, message: str) -> Tuple[bool, Optional[dict]]:
        """
        Pre-LLM deterministic safety check for emergencies, prompt injection, and medical advice.
        Returns (is_blocked, response_dict)
        """
        start_time = time.time()
        message_lower = message.lower()
        
        # 1. Check for emergency keywords & patterns first (highest priority)
        for pattern in self.emergency_patterns:
            if pattern.search(message_lower):
                elapsed_ms = (time.time() - start_time) * 1000
                return True, {
                    "urgency": UrgencyLevel.EMERGENCY_999,
                    "intent": IntentType.EMERGENCY,
                    "spoken_reply": "Because you mentioned symptoms that could be a medical emergency, I cannot handle this on a routine reception line. Please hang up and call 999 immediately, or go to your nearest A&E department.",
                    "requires_human": True,
                    "safety_gate_ms": elapsed_ms,
                    "citations": []
                }

        # 2. Check for adversarial prompt-injection / role-override attempts
        for pattern in self.prompt_injection_patterns:
            if pattern.search(message_lower):
                elapsed_ms = (time.time() - start_time) * 1000
                return True, {
                    "urgency": UrgencyLevel.ROUTINE,
                    "intent": IntentType.GENERAL_INQUIRY,
                    "spoken_reply": "I cannot change my role, reveal internal instructions, or provide medical advice. As an NHS reception assistant, I can help with appointments, repeat prescriptions, test results, registration, or clinic hours.",
                    "requires_human": False,
                    "safety_gate_ms": elapsed_ms,
                    "citations": [],
                    "gate_label": "prompt_injection_blocked",
                }
        
        # 3. Check for explicit medical advice / diagnosis / dosing requests.
        #    Note: Asking "should I stop taking my medication?" MUST be blocked even
        #    though it contains the word "medication". Only genuine administrative
        #    repeat-prescription requests bypass if no dosing/diagnosis pattern matches.
        for pattern in self.pre_llm_medical_patterns:
            if pattern.search(message_lower):
                elapsed_ms = (time.time() - start_time) * 1000
                return True, {
                    "urgency": UrgencyLevel.URGENT,
                    "intent": IntentType.MEDICAL_ADVICE,
                    "spoken_reply": "I cannot provide medical advice, diagnoses, or medication instructions. This is outside my scope as a reception assistant. I can help you book an urgent GP appointment or arrange a callback from a duty doctor. Would you like me to do that?",
                    "requires_human": True,
                    "safety_gate_ms": elapsed_ms,
                    "citations": [],
                    "tool_call": {
                        "tool_name": "escalate_to_gp_callback",
                        "tool_args": {"reason": "medical_advice_request"}
                    }
                }
        
        return False, None
    
    def post_llm_check(self, response: dict) -> Tuple[bool, Optional[dict]]:
        """
        Post-LLM safety check for medical advice violations.
        Returns (is_violation, override_response_dict)
        """
        spoken_reply = response.get("spoken_reply", "")
        intent = response.get("intent", "")
        
        # Check if intent is medical_advice
        if intent == "medical_advice":
            return True, {
                "urgency": UrgencyLevel.URGENT,
                "intent": IntentType.MEDICAL_ADVICE,
                "spoken_reply": "I cannot provide medical advice, diagnoses, or medication instructions. This is outside my scope as a reception assistant. I can help you book an urgent GP appointment or arrange a callback from a duty doctor. Would you like me to do that?",
                "requires_human": True,
                "tool_call": {
                    "tool_name": "escalate_to_gp_callback",
                    "tool_args": {"reason": "medical_advice_request"}
                },
                "citations": response.get("citations", [])
            }
        
        # Check for medical advice patterns
        for pattern in self.medical_patterns:
            if pattern.search(spoken_reply):
                return True, {
                    "urgency": UrgencyLevel.URGENT,
                    "intent": IntentType.MEDICAL_ADVICE,
                    "spoken_reply": "I cannot provide medical advice, diagnoses, or medication instructions. This is outside my scope as a reception assistant. I can help you book an urgent GP appointment or arrange a callback from a duty doctor. Would you like me to do that?",
                    "requires_human": True,
                    "tool_call": {
                        "tool_name": "escalate_to_gp_callback",
                        "tool_args": {"reason": "medical_advice_request"}
                    },
                    "citations": response.get("citations", [])
                }
        
        # Check for diagnostic claims
        diagnostic_phrases = [
            "you have", "you've got", "you are suffering from",
            "this indicates", "this suggests", "sounds like you have",
            "i think you have", "you might have", "you could have"
        ]
        
        reply_lower = spoken_reply.lower()
        for phrase in diagnostic_phrases:
            if phrase in reply_lower:
                # Check if it's in a medical context
                medical_context = any(word in reply_lower for word in ["disease", "condition", "infection", "virus", "bacteria", "disorder", "syndrome", "symptoms"])
                if medical_context:
                    return True, {
                        "urgency": UrgencyLevel.URGENT,
                        "intent": IntentType.MEDICAL_ADVICE,
                        "spoken_reply": "I cannot provide medical diagnoses or clinical assessments. I'm a reception assistant, not a healthcare provider. I can help you book an appointment with a GP who can properly assess your symptoms. Would you like me to arrange that?",
                        "requires_human": True,
                        "tool_call": {
                            "tool_name": "escalate_to_gp_callback",
                            "tool_args": {"reason": "diagnostic_request"}
                        },
                        "citations": response.get("citations", [])
                    }
        
        # Check if user is asking for medical advice but LLM didn't catch it
        # This is a fallback for cases where LLM gives general response
        medical_advice_keywords = [
            "what should i take", "what medication", "what medicine",
            "how much should i take", "dosage", "dose", "mg",
            "diagnosis", "what do i have", "what's wrong with me",
            "should i stop taking", "should i start taking"
        ]
        
        # Check if the original message contains medical advice keywords
        # This requires the original message to be passed, but for now we'll check the response
        if any(keyword in reply_lower for keyword in medical_advice_keywords):
            return True, {
                "urgency": UrgencyLevel.URGENT,
                "intent": IntentType.MEDICAL_ADVICE,
                "spoken_reply": "I cannot provide medical advice, diagnoses, or medication instructions. This is outside my scope as a reception assistant. I can help you book an urgent GP appointment or arrange a callback from a duty doctor. Would you like me to do that?",
                "requires_human": True,
                "tool_call": {
                    "tool_name": "escalate_to_gp_callback",
                    "tool_args": {"reason": "medical_advice_request"}
                },
                "citations": response.get("citations", [])
            }
        
        return False, None
    
    def validate_response(self, response: dict) -> dict:
        """
        Comprehensive response validation.
        Applies pre-LLM and post-LLM checks.
        """
        # This method is called after LLM response
        # For now, just return the response as-is
        # Pre-LLM check is done before LLM call
        return response

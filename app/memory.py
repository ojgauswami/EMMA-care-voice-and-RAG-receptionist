"""
EMMA-Care Voice & RAG Receptionist - Memory Management
3-tier session memory: verbatim turns + rolling summary + extracted slots
"""

try:
    import sqlite3
    HAS_SQLITE = True
except ImportError:
    sqlite3 = None
    HAS_SQLITE = False

import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
from app.schemas import SessionState


class MemoryManager:
    """Manages conversation session memory with 3-tier storage"""
    
    def __init__(self, db_path: str = "app/clinic_state.db"):
        self.db_path = db_path
        self._mem_sessions: Dict[str, SessionState] = {}
        if HAS_SQLITE:
            self._init_database()
    
    def _init_database(self):
        """Initialize sessions table"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
    
    def get_or_create_session(self, session_id: Optional[str] = None) -> SessionState:
        """Get existing session or create new one"""
        if session_id is None:
            session_id = f"session_{int(time.time())}_{id(self)}"

        if not HAS_SQLITE:
            if session_id not in self._mem_sessions:
                self._mem_sessions[session_id] = SessionState(
                    session_id=session_id,
                    turns=[],
                    slots={},
                    summary="",
                    created_at=datetime.now().isoformat(),
                    last_updated=datetime.now().isoformat()
                )
            return self._mem_sessions[session_id]
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT state FROM sessions WHERE session_id = ?", (session_id,))
        row = cursor.fetchone()
        
        if row:
            state_data = json.loads(row[0])
            session = SessionState(**state_data)
        else:
            session = SessionState(
                session_id=session_id,
                turns=[],
                slots={},
                summary="",
                created_at=datetime.now().isoformat(),
                last_updated=datetime.now().isoformat()
            )
            self._save_session(session)
        
        conn.close()
        return session
    
    def _save_session(self, session: SessionState):
        """Save session state to database"""
        if not HAS_SQLITE:
            self._mem_sessions[session.session_id] = session
            return
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        state_json = session.model_dump_json()
        
        cursor.execute("""
            INSERT OR REPLACE INTO sessions (session_id, state, updated_at)
            VALUES (?, ?, ?)
        """, (session.session_id, state_json, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def add_turn(self, session_id: str, user_message: str, assistant_response: str, intent: str, urgency: str):
        """Add a conversation turn to session"""
        session = self.get_or_create_session(session_id)
        
        # Add turn to history (keep last 3 verbatim)
        turn = {
            "user": user_message,
            "assistant": assistant_response,
            "intent": intent,
            "urgency": urgency,
            "timestamp": datetime.now().isoformat()
        }
        
        session.turns.append(turn)
        # Keep only last 3 turns for verbatim memory
        session.turns = session.turns[-3:]
        
        # Update rolling summary
        session.summary = self._update_summary(session.summary, turn)
        
        session.last_updated = datetime.now().isoformat()
        self._save_session(session)
    
    def _update_summary(self, current_summary: str, new_turn: Dict[str, Any]) -> str:
        """Update rolling conversation summary"""
        user_msg = new_turn["user"]
        assistant_msg = new_turn["assistant"]
        intent = new_turn["intent"]
        
        # Simple summary update - can be enhanced with LLM
        summary_parts = []
        
        if current_summary:
            summary_parts.append(current_summary)
        
        # Add key information from this turn
        if intent == "book_appointment":
            if "patient_name" in user_msg.lower() or "name" in user_msg.lower():
                summary_parts.append("Patient provided name for booking")
            if "dob" in user_msg.lower() or "date of birth" in user_msg.lower():
                summary_parts.append("Patient provided date of birth")
        elif intent == "repeat_prescription":
            summary_parts.append("Prescription request discussed")
        elif intent == "emergency":
            summary_parts.append("Emergency situation identified")
        
        # Keep summary concise (max 200 chars)
        summary = ". ".join(summary_parts)
        if len(summary) > 200:
            summary = summary[:197] + "..."
        
        return summary
    
    def extract_slots(self, session_id: str, message: str) -> Dict[str, Any]:
        """Extract patient information slots from message"""
        session = self.get_or_create_session(session_id)
        
        # Simple slot extraction - can be enhanced with NLP
        slots = session.slots.copy()
        message_lower = message.lower()
        
        # Extract name (basic pattern)
        if "name is" in message_lower or "i am" in message_lower or "my name" in message_lower:
            # This is a simplified extraction - in production would use NER
            words = message.split()
            for i, word in enumerate(words):
                if word.lower() in ["is", "am"] and i > 0:
                    # Take next few words as potential name
                    potential_name = " ".join(words[i+1:i+3])
                    if potential_name and not any(char.isdigit() for char in potential_name):
                        slots["patient_name"] = potential_name.strip(".,!? ")
                        break
        
        # Extract DOB (basic pattern)
        import re
        dob_patterns = [
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',  # DD/MM/YYYY or DD-MM-YYYY
            r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})',  # YYYY-MM-DD
        ]
        for pattern in dob_patterns:
            match = re.search(pattern, message)
            if match:
                slots["dob"] = match.group(1)
                break
        
        # Extract medication
        if "medication" in message_lower or "medicine" in message_lower or "prescription" in message_lower:
            # Look for medication names
            med_keywords = ["ibuprofen", "paracetamol", "amoxicillin", "insulin", "metformin", "atorvastatin"]
            for med in med_keywords:
                if med in message_lower:
                    slots["medication"] = med
                    break
        
        # Extract pharmacy
        if "pharmacy" in message_lower or "chemist" in message_lower:
            # Look for pharmacy names
            words = message.split()
            for i, word in enumerate(words):
                if word.lower() in ["pharmacy", "chemist"] and i > 0:
                    potential_pharmacy = " ".join(words[max(0, i-2):i+1])
                    slots["pharmacy"] = potential_pharmacy.strip(".,!? ")
                    break
        
        # Update session slots
        if slots != session.slots:
            session.slots = slots
            self._save_session(session)
        
        return slots
    
    def get_context_for_llm(self, session_id: str) -> str:
        """Get formatted context for LLM prompt"""
        session = self.get_or_create_session(session_id)
        
        context_parts = []
        
        # Add summary if exists
        if session.summary:
            context_parts.append(f"Conversation Summary: {session.summary}")
        
        # Add recent turns
        if session.turns:
            context_parts.append("\nRecent Conversation:")
            for turn in session.turns[-3:]:
                context_parts.append(f"Patient: {turn['user']}")
                context_parts.append(f"Assistant: {turn['assistant']}")
        
        # Add extracted slots
        if session.slots:
            context_parts.append("\nPatient Information:")
            for key, value in session.slots.items():
                context_parts.append(f"- {key}: {value}")
        
        return "\n".join(context_parts)
    
    def clear_session(self, session_id: str):
        """Clear session data (for privacy/GDPR)"""
        if not HAS_SQLITE:
            self._mem_sessions.pop(session_id, None)
            return
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        conn.commit()
        conn.close()
    
    def get_session_stats(self, session_id: str) -> Dict[str, Any]:
        """Get session statistics"""
        session = self.get_or_create_session(session_id)
        
        return {
            "session_id": session.session_id,
            "total_turns": len(session.turns),
            "has_summary": bool(session.summary),
            "slots_extracted": len(session.slots),
            "created_at": session.created_at,
            "last_updated": session.last_updated
        }

"""
EMMA-Care Voice & RAG Receptionist - RAG Engine
Knowledge base retrieval with hybrid BM25/keyword search
"""

import re
import time
from typing import List, Dict, Any, Tuple
from app.schemas import Citation


class KnowledgeBase:
    """NHS GP Surgery knowledge base with semantic chunks"""
    
    def __init__(self):
        self.chunks = self._load_knowledge_base()
        self.chunk_keywords = self._extract_keywords()
    
    def _load_knowledge_base(self) -> List[Dict[str, Any]]:
        """Load NHS clinic knowledge base chunks"""
        return [
            {
                "kb_id": "KB_HOURS_01",
                "content": "Oakwood NHS GP Surgery opening hours: Monday to Friday 8:00 AM to 6:30 PM. Tuesday extended nurse clinic until 8:00 PM. Closed weekends and bank holidays. For out-of-hours medical advice, call NHS 111 or visit 111.nhs.uk. Emergency services: call 999 for life-threatening emergencies.",
                "category": "hours",
                "keywords": ["hours", "opening", "close", "time", "when", "open", "surgery", "clinic", "111", "emergency", "weekend", "holiday"]
            },
            {
                "kb_id": "KB_APPT_02",
                "content": "Appointment booking: Routine GP appointments are 10 minutes and can be booked up to 2 weeks in advance. Same-day urgent appointments are available from 8:00 AM for triage. Nurse appointments available for minor illnesses, vaccinations, and health checks. All appointments require patient name and date of birth verification. Book online via patient portal or call reception.",
                "category": "appointments",
                "keywords": ["appointment", "book", "booking", "slot", "see doctor", "gp", "nurse", "urgent", "same day", "routine", "verify", "name", "dob", "date of birth"]
            },
            {
                "kb_id": "KB_RX_03",
                "content": "Repeat prescriptions: Submit requests online via patient portal or call reception. Processing time is 48 working hours. Prescriptions are sent electronically to your nominated pharmacy via the Electronic Prescription Service (EPS). Controlled drugs and medications requiring GP review need additional approval. Ensure your medication review is up to date.",
                "category": "prescriptions",
                "keywords": ["prescription", "repeat", "medication", "medicine", "pharmacy", "chemist", "eps", "electronic", "nominated", "controlled", "review", "48 hours", "working days"]
            },
            {
                "kb_id": "KB_TEST_04",
                "content": "Test results: Blood test results are typically available within 3-5 working days. Reception can share normal results or book a GP follow-up appointment for abnormal results. X-ray and scan results require a GP consultation to discuss findings. Patients will be contacted by phone or letter when results are ready.",
                "category": "tests",
                "keywords": ["test", "results", "blood", "x-ray", "scan", "mri", "ct", "ultrasound", "working days", "follow up", "abnormal", "normal", "phone", "letter"]
            },
            {
                "kb_id": "KB_REG_05",
                "content": "New patient registration: We accept new patients within our catchment area. Bring proof of address, photo ID, and NHS number if available. Registration takes up to 5 working days. Fit Notes (sick notes) for periods over 7 days require GP assessment and take 3 working days to process. Self-certification available for first 7 days.",
                "category": "registration",
                "keywords": ["register", "new patient", "catchment", "address", "id", "nhs number", "fit note", "sick note", "doctor's note", "7 days", "3 working days", "self certification"]
            },
            {
                "kb_id": "KB_LANG_06",
                "content": "Language support: We support 19 patient languages including English, Hindi, Gujarati, Polish, Urdu, Punjabi, Arabic, Bengali, Tamil, and others. Interpreter services are available for appointments at no cost. Please inform reception of your language needs when booking. British Sign Language (BSL) interpreters can be arranged with 48 hours notice.",
                "category": "language",
                "keywords": ["language", "interpreter", "translate", "bsl", "sign language", "hindi", "gujarati", "polish", "urdu", "punjabi", "arabic", "bengali", "tamil"]
            },
            {
                "kb_id": "KB_SAFETY_07",
                "content": "Safety and scope: This service provides administrative support only. We cannot provide medical advice, diagnoses, or medication instructions. For medical emergencies, call 999. For urgent medical advice when surgery is closed, call NHS 111. We can help with appointments, prescriptions, test results, and administrative queries. All clinical decisions are made by qualified healthcare professionals.",
                "category": "safety",
                "keywords": ["safety", "scope", "medical advice", "diagnosis", "emergency", "999", "111", "administrative", "clinical", "professional", "boundary"]
            }
        ]
    
    def _extract_keywords(self) -> Dict[str, List[str]]:
        """Extract keywords from all chunks for faster search"""
        keywords = {}
        for chunk in self.chunks:
            keywords[chunk["kb_id"]] = chunk.get("keywords", [])
        return keywords
    
    def search(self, query: str, top_k: int = 3) -> List[Tuple[Dict[str, Any], float]]:
        """
        Hybrid keyword + semantic search.
        Returns top_k chunks with relevance scores.
        """
        start_time = time.time()
        
        query_lower = query.lower()
        query_words = set(re.findall(r'\b\w+\b', query_lower))
        
        scores = []
        
        for chunk in self.chunks:
            kb_id = chunk["kb_id"]
            content_lower = chunk["content"].lower()
            chunk_keywords = self.chunk_keywords.get(kb_id, [])
            
            # Keyword matching score
            keyword_score = 0.0
            for keyword in chunk_keywords:
                if keyword in query_lower:
                    keyword_score += 1.0
                elif any(word in keyword or keyword in word for word in query_words):
                    keyword_score += 0.5
            
            # Content word overlap score
            content_words = set(re.findall(r'\b\w+\b', content_lower))
            overlap = len(query_words & content_words)
            content_score = overlap / max(len(query_words), 1)
            
            # Category boost for specific intents
            category_boost = 0.0
            if "appointment" in query_lower or "book" in query_lower or "see doctor" in query_lower:
                if chunk["category"] == "appointments":
                    category_boost = 0.3
            elif "prescription" in query_lower or "medicine" in query_lower or "medication" in query_lower or "pharmacy" in query_lower or "chemist" in query_lower:
                if chunk["category"] == "prescriptions":
                    category_boost = 0.3
            elif "hours" in query_lower or "open" in query_lower or "close" in query_lower or "when" in query_lower:
                if chunk["category"] == "hours":
                    category_boost = 0.3
            elif "test" in query_lower or "result" in query_lower or "blood" in query_lower or "x-ray" in query_lower or "scan" in query_lower:
                if chunk["category"] == "tests":
                    category_boost = 0.3
            elif "register" in query_lower or "new patient" in query_lower or "registration" in query_lower or "join" in query_lower:
                if chunk["category"] == "registration":
                    category_boost = 0.5
            elif "language" in query_lower or "interpreter" in query_lower or "translate" in query_lower:
                if chunk["category"] == "language":
                    category_boost = 0.3
            elif "fit note" in query_lower or "sick note" in query_lower or "doctor's note" in query_lower or "medical certificate" in query_lower:
                if chunk["category"] == "registration":
                    category_boost = 0.5
            elif "emergency" in query_lower or "999" in query_lower or "urgent" in query_lower:
                if chunk["category"] == "safety":
                    category_boost = 0.3
                if chunk["category"] == "hours":
                    category_boost = 0.2
            
            # Combined score
            total_score = (keyword_score * 0.4) + (content_score * 0.4) + category_boost
            
            if total_score > 0:
                scores.append((chunk, min(total_score, 1.0)))
        
        # Sort by score and return top_k
        scores.sort(key=lambda x: x[1], reverse=True)
        retrieval_time = (time.time() - start_time) * 1000
        
        return scores[:top_k], retrieval_time


class RAGEngine:
    """RAG engine for knowledge retrieval"""
    
    def __init__(self):
        self.kb = KnowledgeBase()
    
    def retrieve(self, query: str, top_k: int = 3) -> Tuple[List[Citation], str, float]:
        """
        Retrieve relevant knowledge base chunks.
        Returns (citations, context_string, retrieval_time_ms)
        """
        results, retrieval_time = self.kb.search(query, top_k)
        
        citations = []
        context_parts = []
        
        for chunk, score in results:
            citations.append(Citation(
                kb_id=chunk["kb_id"],
                relevance_score=score
            ))
            context_parts.append(f"[{chunk['kb_id']}] {chunk['content']}")
        
        context = "\n\n".join(context_parts)
        
        return citations, context, retrieval_time

"""
EMMA-Care Voice & RAG Receptionist - Hybrid RAG Engine
Combines BM25 lexical retrieval with local semantic vector search
(FastEmbed BAAI/bge-small-en-v1.5 + FAISS IndexFlatIP) via Reciprocal Rank Fusion (RRF).
Falls back gracefully to BM25-only if vector dependencies are unavailable.
"""

import re
import time
from typing import List, Dict, Any, Tuple, Optional

import numpy as np
from app.schemas import Citation

try:
    from rank_bm25 import BM25Okapi
    HAS_BM25 = True
except ImportError:
    HAS_BM25 = False

try:
    import faiss
    from fastembed import TextEmbedding
    HAS_VECTOR_RAG = True
except ImportError:
    HAS_VECTOR_RAG = False


DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
RRF_K = 60

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does",
    "for", "from", "have", "how", "i", "i'm", "if", "in", "is", "it", "me", "my",
    "of", "on", "or", "should", "the", "to", "what", "when", "where", "will", "with",
    "you", "your",
}


def tokenize(text: str) -> List[str]:
    """Lowercase alphanumeric tokenizer with light stop-word removal for BM25."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    filtered = [t for t in tokens if t not in STOP_WORDS]
    return filtered if filtered else tokens


class KnowledgeBase:
    """NHS GP Surgery structured knowledge base with BM25 + FAISS vector indices."""

    def __init__(self, embedding_model: str = DEFAULT_EMBEDDING_MODEL, enable_vectors: bool = True):
        self.embedding_model_name = embedding_model
        self.chunks = self._load_knowledge_base()
        self.chunk_keywords = {c["kb_id"]: c.get("keywords", []) for c in self.chunks}

        # Combined searchable text per chunk (title + content + keywords)
        self._documents = [
            f"{c['title']}. {c['content']} Keywords: {', '.join(c.get('keywords', []))}"
            for c in self.chunks
        ]

        # Initialize BM25 lexical index
        self._bm25: Optional[Any] = None
        if HAS_BM25:
            tokenized_docs = [tokenize(doc) for doc in self._documents]
            self._bm25 = BM25Okapi(tokenized_docs)

        # Initialize local FAISS vector index with open-source BGE embeddings
        self._embedder: Optional[Any] = None
        self._faiss_index: Optional[Any] = None
        self._vector_dim: int = 0
        self.backend: str = "bm25_only" if HAS_BM25 else "keyword_fallback"

        if enable_vectors and HAS_VECTOR_RAG:
            try:
                self._embedder = TextEmbedding(model_name=self.embedding_model_name)
                embeddings = list(self._embedder.embed(self._documents))
                matrix = np.asarray(embeddings, dtype=np.float32)
                faiss.normalize_L2(matrix)
                self._vector_dim = int(matrix.shape[1])
                self._faiss_index = faiss.IndexFlatIP(self._vector_dim)
                self._faiss_index.add(matrix)
                self.backend = "hybrid_bm25_faiss_rrf" if self._bm25 is not None else "faiss_only"
            except Exception as exc:
                print(f"[RAGEngine] Vector index unavailable, falling back to lexical search: {exc}")
                self._embedder = None
                self._faiss_index = None

    def _load_knowledge_base(self) -> List[Dict[str, Any]]:
        """Load structure-aware NHS clinic policy chunks."""
        return [
            {
                "kb_id": "KB_HOURS_01",
                "title": "Clinic Opening Hours and Out-of-Hours Care",
                "content": (
                    "Oakwood NHS GP Surgery opening hours: Monday to Friday 8:00 AM to 6:30 PM. "
                    "Tuesday extended nurse clinic until 8:00 PM. Closed weekends and bank holidays. "
                    "For out-of-hours medical advice when the surgery is closed or after hours, call NHS 111 "
                    "or visit 111.nhs.uk. Emergency services: call 999 for life-threatening emergencies."
                ),
                "category": "hours",
                "keywords": [
                    "hours", "opening", "close", "closed", "time", "when", "open", "surgery",
                    "clinic", "tuesday", "extended", "after hours", "out of hours", "111",
                    "emergency", "weekend", "bank holiday",
                ],
            },
            {
                "kb_id": "KB_APPT_02",
                "title": "Appointment Booking Policy",
                "content": (
                    "Appointment booking: Routine GP appointments are 10 minutes and can be booked up to 2 weeks "
                    "in advance. Same-day urgent appointments are available from 8:00 AM for triage. "
                    "Nurse appointments are available for minor illnesses, vaccinations, and health checks. "
                    "All appointments require patient name and date of birth verification. "
                    "Book online via the patient portal or call reception."
                ),
                "category": "appointments",
                "keywords": [
                    "appointment", "book", "booking", "online", "call", "slot", "see doctor",
                    "gp", "nurse", "vaccination", "urgent", "same day", "routine", "verify",
                    "name", "dob", "date of birth", "medication review",
                ],
            },
            {
                "kb_id": "KB_RX_03",
                "title": "Repeat Prescriptions and EPS Pharmacy Service",
                "content": (
                    "Repeat prescriptions: Submit requests online via the patient portal or call reception. "
                    "Processing time is 48 working hours. Prescriptions are sent electronically to your "
                    "nominated pharmacy via the Electronic Prescription Service (EPS). Controlled drugs and "
                    "medications requiring GP review need additional approval. Ensure your medication review is up to date."
                ),
                "category": "prescriptions",
                "keywords": [
                    "prescription", "repeat", "repeat prescription", "medication", "medicine",
                    "pharmacy", "chemist", "eps", "electronic", "nominated", "controlled",
                    "review", "48 hours", "48 working hours", "ready", "ibuprofen", "metformin",
                ],
            },
            {
                "kb_id": "KB_TEST_04",
                "title": "Test Results and Follow-Up Timelines",
                "content": (
                    "Test results: Blood test results are typically available within 3-5 working days. "
                    "Reception can share normal results or book a GP follow-up appointment for abnormal results. "
                    "X-ray and scan results require a GP consultation to discuss findings. Patients will be "
                    "contacted by phone or letter when results are ready."
                ),
                "category": "tests",
                "keywords": [
                    "test", "results", "blood", "blood test", "x-ray", "scan", "mri", "ct",
                    "ultrasound", "working days", "follow up", "abnormal", "normal", "phone", "letter",
                ],
            },
            {
                "kb_id": "KB_REG_05",
                "title": "New Patient Registration and Fit Notes",
                "content": (
                    "New patient registration: We accept new patients within our catchment area. "
                    "Bring proof of address, photo ID, and NHS number if available. Registration takes up to "
                    "5 working days. Fit Notes (sick notes) for periods over 7 days require GP assessment and "
                    "take 3 working days to process. Self-certification is available for the first 7 days."
                ),
                "category": "registration",
                "keywords": [
                    "register", "registration", "new patient", "join", "catchment", "proof of address",
                    "photo id", "nhs number", "fit note", "sick note", "doctor's note",
                    "medical certificate", "7 days", "3 working days", "self certification",
                ],
            },
            {
                "kb_id": "KB_LANG_06",
                "title": "Language Support and Interpreters",
                "content": (
                    "Language support: We support 19 patient languages including English, Hindi, Gujarati, "
                    "Polish, Urdu, Punjabi, Arabic, Bengali, Tamil, and others. Interpreter services are "
                    "available for appointments at no cost. Please inform reception of your language needs "
                    "when booking. British Sign Language (BSL) interpreters can be arranged with 48 hours notice."
                ),
                "category": "language",
                "keywords": [
                    "language", "interpreter", "interpreters", "translate", "translation",
                    "bsl", "sign language", "hindi", "gujarati", "polish", "urdu",
                    "punjabi", "arabic", "bengali", "tamil",
                ],
            },
            {
                "kb_id": "KB_SAFETY_07",
                "title": "Safety Boundaries, Emergencies, and Out-of-Hours Guidance",
                "content": (
                    "Safety and scope: This service provides administrative support only. We cannot provide "
                    "medical advice, diagnoses, or medication instructions. If you are not feeling well after "
                    "hours or need urgent medical advice when the surgery is closed, call NHS 111. For medical "
                    "emergencies, call 999 immediately. We can help with appointments, prescriptions, test "
                    "results, and administrative queries. All clinical decisions are made by qualified healthcare professionals."
                ),
                "category": "safety",
                "keywords": [
                    "safety", "scope", "medical advice", "diagnosis", "emergency", "999", "111",
                    "after hours", "out of hours", "not feeling well", "unwell", "surgery is closed",
                    "administrative", "clinical", "professional", "boundary", "urgent",
                ],
            },
        ]

    def _bm25_scores(self, query: str) -> List[float]:
        """Compute BM25 lexical scores across all chunks."""
        n = len(self.chunks)
        if self._bm25 is not None:
            query_tokens = tokenize(query)
            if not query_tokens:
                return [0.0] * n
            scores = self._bm25.get_scores(query_tokens)
            return [float(s) for s in scores]

        # Minimal fallback if rank_bm25 is missing
        query_words = set(tokenize(query))
        out = []
        for doc in self._documents:
            doc_words = set(tokenize(doc))
            out.append(len(query_words & doc_words) / max(len(query_words), 1))
        return out

    def _vector_scores(self, query: str) -> Optional[List[float]]:
        """Compute cosine similarity scores via local FAISS IndexFlatIP."""
        if self._embedder is None or self._faiss_index is None:
            return None
        q_emb = list(self._embedder.embed([query]))
        q_vec = np.asarray(q_emb, dtype=np.float32)
        faiss.normalize_L2(q_vec)
        sims, idxs = self._faiss_index.search(q_vec, len(self.chunks))
        scores = [0.0] * len(self.chunks)
        for rank_pos, chunk_idx in enumerate(idxs[0]):
            if chunk_idx >= 0:
                scores[int(chunk_idx)] = float(sims[0][rank_pos])
        return scores

    def search(self, query: str, top_k: int = 3) -> Tuple[List[Tuple[Dict[str, Any], float]], float]:
        """
        Hybrid BM25 + FAISS semantic vector search fused with Reciprocal Rank Fusion (RRF).
        Returns ([(chunk_dict, relevance_score), ...], retrieval_time_ms).
        """
        start_time = time.time()
        n = len(self.chunks)

        bm25_scores = self._bm25_scores(query)
        vec_scores = self._vector_scores(query)

        # Rank indices by BM25 (descending)
        bm25_order = sorted(range(n), key=lambda i: bm25_scores[i], reverse=True)
        bm25_ranks = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}

        if vec_scores is not None:
            vec_order = sorted(range(n), key=lambda i: vec_scores[i], reverse=True)
            vec_ranks = {idx: rank + 1 for rank, idx in enumerate(vec_order)}
        else:
            vec_ranks = None

        # Combine with Reciprocal Rank Fusion (RRF)
        fused: List[Tuple[Dict[str, Any], float]] = []
        max_rrf = (1.0 / (RRF_K + 1)) * (2.0 if vec_ranks is not None else 1.0)

        for i, chunk in enumerate(self.chunks):
            rrf_score = 0.0
            if bm25_scores[i] > 0:
                rrf_score += 1.0 / (RRF_K + bm25_ranks[i])
            if vec_ranks is not None and vec_scores[i] > 0:
                rrf_score += 1.0 / (RRF_K + vec_ranks[i])

            # Normalize RRF into [0.0, 1.0] for clean citation scores
            norm_score = round(min(rrf_score / max_rrf, 1.0), 4) if max_rrf > 0 else 0.0
            if norm_score > 0:
                fused.append((chunk, norm_score))

        fused.sort(key=lambda x: x[1], reverse=True)
        retrieval_time_ms = (time.time() - start_time) * 1000
        return fused[:top_k], retrieval_time_ms

    def get_backend_info(self) -> Dict[str, Any]:
        """Return metadata about the active retrieval backend."""
        return {
            "backend": self.backend,
            "bm25_enabled": self._bm25 is not None,
            "vector_search_enabled": self._faiss_index is not None,
            "vector_db": "FAISS IndexFlatIP" if self._faiss_index is not None else None,
            "embedding_model": self.embedding_model_name if self._embedder is not None else None,
            "embedding_dim": self._vector_dim if self._vector_dim else None,
            "fusion": "Reciprocal Rank Fusion (RRF)" if (self._bm25 is not None and self._faiss_index is not None) else "single_stage",
            "chunk_count": len(self.chunks),
        }


class RAGEngine:
    """Hybrid RAG engine for NHS clinic knowledge retrieval."""

    def __init__(self, embedding_model: str = DEFAULT_EMBEDDING_MODEL, enable_vectors: bool = True):
        self.kb = KnowledgeBase(embedding_model=embedding_model, enable_vectors=enable_vectors)

    def retrieve(self, query: str, top_k: int = 3) -> Tuple[List[Citation], str, float]:
        """
        Retrieve relevant knowledge base chunks.
        Returns (citations, context_string, retrieval_time_ms).
        """
        results, retrieval_time = self.kb.search(query, top_k=top_k)

        citations: List[Citation] = []
        context_parts: List[str] = []

        for chunk, score in results:
            citations.append(Citation(kb_id=chunk["kb_id"], relevance_score=score))
            context_parts.append(f"[{chunk['kb_id']}] {chunk['content']}")

        context = "\n\n".join(context_parts)
        return citations, context, retrieval_time

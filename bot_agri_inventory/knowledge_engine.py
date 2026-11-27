"""Local knowledge Q&A engine combining intent rules, TF-IDF cosine similarity, and optional lightweight AI."""

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

import httpx

from config import Config
from database import AgriDatabase, FaqEntry, InventoryItem

logger = logging.getLogger("bot_agri.knowledge")

STOPWORDS_ID = frozenset(
    {
        "yang", "dan", "di", "ke", "dari", "untuk", "pada", "dengan", "ini", "itu",
        "apa", "apakah", "bagaimana", "gimana", "berapa", "saya", "aku", "kami",
        "kita", "ada", "atau", "jika", "kalau", "bisa", "ya", "dong", "nih", "kah",
        "tolong", "cek", "lihat", "tanya", "mau", "harus", "agar", "supaya", "saat",
    }
)


@dataclass(frozen=True)
class AnswerResult:
    text: str
    source: str
    confidence: float
    suggestions: list[tuple[str, str]]
    matched_codes: list[str] = ()


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return [t for t in cleaned.split() if t and t not in STOPWORDS_ID]


class LocalKnowledgeEngine:
    """Offline-first Q&A engine built on SQLite inventory + JSON TF-IDF FAQ search."""

    def __init__(self, kb_path: Path, db: AgriDatabase, config: Config) -> None:
        self.kb_path = kb_path
        self.db = db
        self.config = config
        self.categories: list[str] = []
        self.synonym_to_canonical: dict[str, str] = {}
        self.faqs: list[FaqEntry] = []
        self._idf: dict[str, float] = {}
        self._faq_vectors: list[tuple[FaqEntry, dict[str, float]]] = []
        self.reload()

    def reload(self) -> None:
        """Load base knowledge JSON and merge custom FAQs from SQLite, then rebuild TF-IDF."""
        data = json.loads(self.kb_path.read_text(encoding="utf-8"))
        self.categories = list(data.get("categories", []))

        self.synonym_to_canonical = {}
        for canonical, variants in data.get("synonyms", {}).items():
            c_low = canonical.lower()
            self.synonym_to_canonical[c_low] = c_low
            for v in variants:
                self.synonym_to_canonical[v.lower()] = c_low

        base_faqs = [
            FaqEntry(
                id=f["id"],
                category=f["category"],
                question=f["question"],
                keywords=list(f.get("keywords", [])),
                answer=f["answer"],
            )
            for f in data.get("faqs", [])
        ]
        self.faqs = base_faqs + self.db.list_custom_faqs()
        self._build_tfidf_index()

    def _expand_tokens(self, text: str) -> list[str]:
        raw = _tokenize(text)
        expanded: list[str] = []
        for tok in raw:
            expanded.append(tok)
            canonical = self.synonym_to_canonical.get(tok)
            if canonical and canonical != tok:
                expanded.append(canonical)
        return expanded

    def _build_tfidf_index(self) -> None:
        docs_tokens: list[list[str]] = []
        df: Counter[str] = Counter()

        for faq in self.faqs:
            combined = f"{faq.category} {faq.question} {' '.join(faq.keywords)}"
            tokens = self._expand_tokens(combined)
            docs_tokens.append(tokens)
            for unique_tok in set(tokens):
                df[unique_tok] += 1

        n_docs = max(len(self.faqs), 1)
        self._idf = {
            tok: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for tok, freq in df.items()
        }

        self._faq_vectors = []
        for faq, tokens in zip(self.faqs, docs_tokens):
            tf = Counter(tokens)
            total = max(len(tokens), 1)
            vec = {
                tok: (count / total) * self._idf.get(tok, 1.0)
                for tok, count in tf.items()
            }
            self._faq_vectors.append((faq, vec))

    def _cosine_similarity(
        self, q_vec: dict[str, float], d_vec: dict[str, float]
    ) -> float:
        dot = sum(w * d_vec.get(tok, 0.0) for tok, w in q_vec.items())
        if dot <= 0:
            return 0.0
        q_norm = math.sqrt(sum(w * w for w in q_vec.values()))
        d_norm = math.sqrt(sum(w * w for w in d_vec.values()))
        if q_norm == 0 or d_norm == 0:
            return 0.0
        return dot / (q_norm * d_norm)

    def _match_inventory_intent(self, query: str) -> Optional[AnswerResult]:
        q_low = query.lower()
        q_tokens = set(self._expand_tokens(query))

        # Intent 1: Low-stock / restock inquiry
        low_triggers = {"menipis", "habis", "kurang", "minimum", "restock", "reorder", "kurangnya"}
        if any(w in q_low for w in ("hampir habis", "stok menipis", "stok kurang", "perlu beli")) or (
            q_tokens & low_triggers and "stok" in q_tokens
        ):
            low_items = self.db.get_low_stock_items()
            if not low_items:
                return AnswerResult(
                    text="Semua barang inventaris saat ini berada di atas batas stok minimum.",
                    source="Inventaris Gudang",
                    confidence=0.95,
                    suggestions=[],
                )
            lines = ["Daftar Barang dengan Stok Menipis (<= batas minimum):"]
            for it in low_items:
                lines.append(
                    f"- [{it.code}] {it.name}: {it.quantity:g} {it.unit} "
                    f"(min: {it.min_stock:g} {it.unit}) | {it.location}"
                )
            return AnswerResult(
                text="\n".join(lines),
                source="Inventaris Gudang",
                confidence=0.95,
                suggestions=[],
                matched_codes=[it.code for it in low_items[:4]],
            )

        # Intent 2: Specific item or category stock query
        stock_intent = bool(
            q_tokens & {"stok", "persediaan", "sisa", "jumlah", "berapa"}
            or any(p in q_low for p in ("cek ", "ada berapa", "sisa "))
        )
        items = self.db.list_items()
        scored_items: list[tuple[float, InventoryItem]] = []
        for it in items:
            name_tokens = set(self._expand_tokens(f"{it.code} {it.name} {it.category}"))
            overlap = len(q_tokens & name_tokens)
            fuzzy = SequenceMatcher(None, q_low, it.name.lower()).ratio()
            code_hit = 1.0 if it.code.lower() in q_low else 0.0
            score = code_hit + (overlap * 0.45) + (fuzzy * 0.4)
            if code_hit > 0 or overlap >= 1:
                scored_items.append((score, it))

        scored_items.sort(key=lambda pair: pair[0], reverse=True)

        # Avoid hijacking SOP/how-to questions (e.g. "cara simpan pupuk") as stock queries.
        how_to_words = {"bagaimana", "gimana", "cara", "syarat", "aturan", "jadwal", "sop", "kapan", "simpan"}
        is_howto = any(w in q_low.split() for w in how_to_words)

        if stock_intent and scored_items and not is_howto:
            top_items = [it for score, it in scored_items[:4] if score >= 0.55]
            if not top_items:
                top_items = [scored_items[0][1]]
            lines = ["Informasi Stok Inventaris:"]
            for it in top_items:
                warn = " [STOK MENIPIS]" if it.quantity <= it.min_stock else ""
                lines.append(
                    f"- [{it.code}] {it.name}{warn}\n"
                    f"  Jumlah: {it.quantity:g} {it.unit} (min {it.min_stock:g}) | "
                    f"Lokasi: {it.location} | Exp: {it.expiry_date}"
                )
                if it.notes:
                    lines.append(f"  Catatan: {it.notes}")
            return AnswerResult(
                text="\n".join(lines),
                source="Inventaris Gudang",
                confidence=0.90,
                suggestions=[],
                matched_codes=[it.code for it in top_items],
            )

        return None

    def search_faqs(self, query: str, top_k: int = 3) -> list[tuple[FaqEntry, float]]:
        tokens = self._expand_tokens(query)
        if not tokens:
            return []

        tf = Counter(tokens)
        total = max(len(tokens), 1)
        q_vec = {
            tok: (count / total) * self._idf.get(tok, 1.0)
            for tok, count in tf.items()
        }
        q_low = query.lower()

        scored: list[tuple[FaqEntry, float]] = []
        for faq, d_vec in self._faq_vectors:
            cos = self._cosine_similarity(q_vec, d_vec)
            fuzzy = SequenceMatcher(None, q_low, faq.question.lower()).ratio()
            kw_bonus = sum(
                0.08 for kw in faq.keywords if kw.lower() in q_low
            )
            combined = min(1.0, (cos * 0.78) + (fuzzy * 0.22) + kw_bonus)
            scored.append((faq, combined))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]

    async def _optional_light_ai_refine(
        self, query: str, context_snippets: str
    ) -> Optional[str]:
        """Use a lightweight local/compat LLM strictly grounded in local knowledge."""
        if self.config.ai_mode == "none":
            return None

        system_prompt = (
            "Anda adalah asisten inventaris pertanian. Jawab singkat dalam Bahasa Indonesia "
            "HANYA berdasarkan data konteks lokal berikut. Jika tidak ada di konteks, katakan tidak tahu."
        )
        user_prompt = f"Konteks Lokal:\n{context_snippets}\n\nPertanyaan: {query}"

        try:
            async with httpx.AsyncClient(timeout=self.config.ai_timeout_sec) as client:
                if self.config.ai_mode == "ollama":
                    resp = await client.post(
                        f"{self.config.ai_base_url}/api/chat",
                        json={
                            "model": self.config.ai_model,
                            "stream": False,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    return resp.json().get("message", {}).get("content", "").strip() or None

                headers = {}
                if self.config.ai_api_key:
                    headers["Authorization"] = f"Bearer {self.config.ai_api_key}"
                resp = await client.post(
                    f"{self.config.ai_base_url}/chat/completions",
                    headers=headers,
                    json={
                        "model": self.config.ai_model,
                        "temperature": 0.2,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                choices = resp.json().get("choices", [])
                if choices:
                    return choices[0].get("message", {}).get("content", "").strip() or None
        except Exception as exc:
            logger.warning("AI ringan gagal (%s), fallback ke jawaban lokal murni.", exc)
        return None

    async def answer_question(self, query: str) -> AnswerResult:
        """Resolve a user question using inventory intents first, then FAQ TF-IDF."""
        cleaned = query.strip()
        if not cleaned:
            return AnswerResult(
                text="Silakan ketik pertanyaan seputar stok atau SOP inventaris pertanian.",
                source="Sistem",
                confidence=0.0,
                suggestions=[],
            )

        inv_result = self._match_inventory_intent(cleaned)
        if inv_result is not None:
            return inv_result

        ranked = self.search_faqs(cleaned, top_k=3)
        if ranked and ranked[0][1] >= self.config.min_confidence:
            best_faq, best_score = ranked[0]
            suggestions = [
                (faq.id, faq.question) for faq, score in ranked[1:] if score >= 0.12
            ]
            answer_text = f"[{best_faq.category}] {best_faq.question}\n\n{best_faq.answer}"

            if self.config.ai_mode != "none":
                context_blob = "\n".join(
                    f"- {faq.question}: {faq.answer}" for faq, _ in ranked[:2]
                )
                refined = await self._optional_light_ai_refine(cleaned, context_blob)
                if refined:
                    answer_text = refined

            return AnswerResult(
                text=answer_text,
                source=f"Knowledge Lokal ({best_faq.id})",
                confidence=round(best_score, 3),
                suggestions=suggestions,
            )

        # Fallback: suggest closest topics from local knowledge base.
        fallback_suggestions = [(faq.id, faq.question) for faq, _ in ranked[:3]]
        return AnswerResult(
            text=(
                "Maaf, pertanyaan Anda belum cocok dengan entri spesifik di knowledge lokal.\n"
                "Coba gunakan kata kunci seperti 'stok urea', 'stok menipis', "
                "'simpan pupuk', 'rawat sprayer', atau pilih topik terkait di bawah ini."
            ),
            source="Fallback Lokal",
            confidence=round(ranked[0][1], 3) if ranked else 0.0,
            suggestions=fallback_suggestions,
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin

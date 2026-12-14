"""Stage 1 deterministic Winnowing fingerprinting & stratified query extraction."""

from __future__ import annotations

import hashlib
import re

from .models import DocumentZone, WordToken

STOPWORDS_ID_EN: frozenset[str] = frozenset(
    {
        "dan", "yang", "di", "ke", "dari", "pada", "untuk", "dengan", "dalam",
        "adalah", "itu", "ini", "atau", "sebagai", "oleh", "tersebut", "dapat",
        "akan", "telah", "juga", "tidak", "lebih", "secara", "bahwa", "agar",
        "serta", "antara", "sehingga", "merupakan", "yaitu", "yakni", "hal",
        "the", "and", "of", "to", "in", "a", "is", "for", "that", "on", "with",
        "as", "by", "are", "this", "from", "be", "an", "or", "at", "which",
        "was", "were", "it", "its", "into", "their", "these", "those",
    }
)

_DEF_CLAUSE_RE = re.compile(
    r"(?:^|[.\n])\s*([A-Za-z][A-Za-z0-9\s\-]{2,48}?)\s+"
    r"(?:adalah|merupakan|ialah|didefinisikan\s+sebagai|"
    r"is\s+a|is\s+an|is\s+defined\s+as|refers\s+to)\b",
    re.IGNORECASE,
)
_ACADEMIC_ANCHOR_RE = re.compile(
    r"(?:software\s+development\s+life\s+cycle|system\s+development\s+life\s+cycle|"
    r"unified\s+modeling\s+language|use\s+case\s+diagram|activity\s+diagram|"
    r"sequence\s+diagram|black[\s\-]box\s+testing|skenario\s+pengujian|"
    r"hasil\s+yang\s+diharapkan|sistematika\s+penulisan|berdasarkan\s+hasil\s+analisis|"
    r"sebagai\s+salah\s+satu\s+syarat|business\s+process\s+model|"
    r"software\s+requirement\s+specification|latar\s+belakang\s+permasalahan|"
    r"tujuan\s+penelitian|metode\s+waterfall|sistem\s+informasi\s+berbasis\s+web)",
    re.IGNORECASE,
)
_PIPE_HEADER_RE = re.compile(r"(?m)^([^\n|]{2,40}(?:\s*\|\s*[^\n|]{2,40}){2,6})$")
_SUBHEADING_CONCEPT_RE = re.compile(
    r"(?m)^\s*2\.\d+(?:\.\d+)?\s+([A-Za-z][A-Za-z0-9\s\-/()]{3,65})\s*$"
)
_DB_SCHEMA_NOISE = frozenset(
    {
        "pk", "fk", "uq", "null", "varchar", "integer", "int", "bigint",
        "boolean", "bool", "uuid", "timestamp", "datetime", "float",
        "decimal", "jsonb", "enum", "default", "not", "id",
    }
)
_GENERIC_THESIS_WIKI_NOISE = frozenset(
    {
        "teori umum",
        "teori khusus",
        "landasan teori",
        "tinjauan pustaka",
        "latar belakang",
        "rumusan masalah",
        "batasan masalah",
        "tujuan penelitian",
        "manfaat penelitian",
        "sistematika penulisan",
        "salah satu syarat",
        "penelitian terdahulu",
        "kerangka pemikiran",
        "kerangka berpikir",
        "metode penelitian",
        "metodologi penelitian",
        "hasil pembahasan",
        "simpulan saran",
        "kesimpulan saran",
    }
)


def _hash_shingle_64(shingle: str) -> int:
    """Deterministic signed 63-bit hash (safe for PostgreSQL BIGINT & SQLite)."""
    digest = hashlib.blake2b(shingle.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") & ((1 << 63) - 1)


def compute_winnowing_hashes(
    tokens: list[WordToken], k: int = 5, window: int = 4
) -> list[tuple[int, int]]:
    """Compute (hash_value, token_start_index) via Schleimer et al. (2003)."""
    n = len(tokens)
    if n < k:
        if n == 0:
            return []
        joined = " ".join(t.normalized for t in tokens)
        return [(_hash_shingle_64(joined), 0)]

    shingle_hashes: list[tuple[int, int]] = []
    for i in range(n - k + 1):
        gram = " ".join(tokens[j].normalized for j in range(i, i + k))
        shingle_hashes.append((_hash_shingle_64(gram), i))

    if len(shingle_hashes) <= window:
        min_pair = min(shingle_hashes, key=lambda x: (x[0], -x[1]))
        return [min_pair]

    fingerprints: list[tuple[int, int]] = []
    last_selected_pos = -1

    for start in range(len(shingle_hashes) - window + 1):
        win_slice = shingle_hashes[start : start + window]
        # Rightmost minimum breaks ties per Schleimer et al. (SIGMOD 2003)
        best_hash, best_pos = win_slice[0]
        for h_val, pos in win_slice[1:]:
            if h_val <= best_hash:
                best_hash = h_val
                best_pos = pos
        if best_pos != last_selected_pos:
            fingerprints.append((best_hash, best_pos))
            last_selected_pos = best_pos

    return fingerprints


def _clean_phrase(tokens_slice: list[WordToken]) -> str:
    words = [t.normalized for t in tokens_slice if len(t.normalized) >= 2]
    return " ".join(words).strip()


def extract_high_entropy_queries(
    tokens: list[WordToken], max_queries: int = 4, phrase_len: int = 8
) -> list[str]:
    """Select contiguous natural high-entropy phrases spaced across the text."""
    n = len(tokens)
    if n < phrase_len:
        return [_clean_phrase(tokens)] if n >= 3 else []

    candidates: list[tuple[float, int, str]] = []
    step = max(3, min(phrase_len, n // max(1, max_queries * 4)))
    for i in range(0, n - phrase_len + 1, step):
        seg = tokens[i : i + phrase_len]
        content_words = [
            t.normalized
            for t in seg
            if t.normalized not in STOPWORDS_ID_EN
            and len(t.normalized) >= 4
            and not t.normalized.isdigit()
        ]
        if len(content_words) < 3:
            continue
        avg_len = min(9.5, sum(len(w) for w in content_words) / len(content_words))
        diversity = len(set(content_words)) / len(seg)
        score = avg_len * diversity * min(6, len(content_words))
        phrase = _clean_phrase(seg)
        if len(phrase) >= 18:
            candidates.append((score, i, phrase))

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected: list[str] = []
    seen_lower: set[str] = set()
    used_positions: list[int] = []
    min_gap = max(phrase_len * 2, n // max(1, max_queries + 1))

    for _, pos, phrase in candidates:
        if len(selected) >= max_queries:
            break
        if phrase in seen_lower:
            continue
        if any(abs(pos - p) < min_gap for p in used_positions):
            continue
        seen_lower.add(phrase)
        selected.append(phrase)
        used_positions.append(pos)

    return selected


def extract_stratified_academic_queries(
    raw_text: str,
    tokens: list[WordToken],
    zones: list[DocumentZone],
    max_queries: int | None = None,
) -> dict[str, list[str]]:
    """Build stratified scholarly + Wikipedia queries scaled to document length."""
    bib_start_tok = len(tokens)
    bib_start_char = len(raw_text)
    for z in zones:
        if z.zone_type == "BIBLIOGRAPHY":
            bib_start_tok = min(bib_start_tok, z.token_start)
            bib_start_char = min(bib_start_char, z.char_start)

    body_tokens = tokens[:bib_start_tok]
    body_text = raw_text[:bib_start_char]
    n_body = len(body_tokens)
    budget = (
        max(2, max_queries)
        if max_queries is not None
        else min(32, max(8, n_body // 850))
    )

    scholarly: list[str] = []
    seen_s: set[str] = set()

    def _add_scholarly(phrase: str) -> None:
        cleaned = " ".join(phrase.split()).strip()
        if len(cleaned) < 16 or cleaned in seen_s or len(scholarly) >= budget:
            return
        seen_s.add(cleaned)
        scholarly.append(cleaned)

    # 1. Priority: Contiguous clauses immediately preceding in-text citations
    cite_zones = [
        z
        for z in zones
        if z.zone_type == "INLINE_CITATION" and z.token_start < bib_start_tok
    ]
    cite_quota = max(2, budget // 3)
    if cite_zones:
        cite_step = max(1, len(cite_zones) // cite_quota)
        for z in cite_zones[::cite_step]:
            if len(scholarly) >= cite_quota:
                break
            lo = max(0, z.token_start - 9)
            seg = body_tokens[lo : z.token_start]
            if len(seg) >= 5:
                _add_scholarly(_clean_phrase(seg))

    # 2. Structural methodology, definitional & clean academic table-header anchors
    struct_target = min(budget, len(scholarly) + max(3, budget // 3))
    for am in _ACADEMIC_ANCHOR_RE.finditer(body_text):
        if len(scholarly) >= struct_target:
            break
        win_lo = max(0, am.start() - 32)
        win_hi = min(len(body_text), am.end() + 48)
        snippet = body_text[win_lo:win_hi]
        words = [
            w.lower()
            for w in re.findall(r"[A-Za-z\-]{2,}", snippet)
            if w.lower() not in _DB_SCHEMA_NOISE
        ]
        if len(words) >= 5:
            _add_scholarly(" ".join(words[:8]))

    for pm in _PIPE_HEADER_RE.finditer(body_text):
        if len(scholarly) >= struct_target:
            break
        raw_row = pm.group(1).replace("|", " ")
        row_words = [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", raw_row)]
        if not (4 <= len(row_words) <= 14):
            continue
        if any(w.isdigit() for w in row_words):
            continue
        noise_hits = sum(1 for w in row_words if w in _DB_SCHEMA_NOISE)
        if noise_hits >= 2:
            continue
        _add_scholarly(" ".join(row_words[:9]))

    # 3. Stratified chapter coverage across the full body
    remaining = max(0, budget - len(scholarly))
    if remaining > 0 and body_tokens:
        strata = min(remaining, 8)
        chunk_size = max(1, n_body // strata)
        per_stratum = max(1, (remaining + strata - 1) // strata)
        for s_idx in range(strata):
            sub_lo = s_idx * chunk_size
            sub_hi = n_body if s_idx == strata - 1 else (s_idx + 1) * chunk_size
            sub_toks = body_tokens[sub_lo:sub_hi]
            for q in extract_high_entropy_queries(
                sub_toks, max_queries=per_stratum, phrase_len=7
            ):
                _add_scholarly(q)

    # 4. Wikipedia definitional topic queries (Bab II headings, anchors & definitions)
    wiki_budget = min(10, max(3, budget // 3))
    wikipedia: list[str] = []
    seen_w: set[str] = set()

    def _add_wiki(term: str) -> None:
        words = [
            w.lower()
            for w in re.findall(r"[A-Za-z0-9\-]{3,}", term)
            if w.lower() not in STOPWORDS_ID_EN and not w.isdigit()
        ]
        if not words:
            return
        topic = " ".join(words[:4]).strip()
        if (
            len(topic) < 4
            or topic in seen_w
            or topic in _GENERIC_THESIS_WIKI_NOISE
            or any(noise in topic for noise in _GENERIC_THESIS_WIKI_NOISE)
            or len(wikipedia) >= wiki_budget
        ):
            return
        seen_w.add(topic)
        wikipedia.append(topic)

    for hm in _SUBHEADING_CONCEPT_RE.finditer(body_text):
        _add_wiki(hm.group(1))
        if len(wikipedia) >= max(4, wiki_budget // 2):
            break

    for am in _ACADEMIC_ANCHOR_RE.finditer(body_text):
        _add_wiki(am.group(0))
        if len(wikipedia) >= max(6, (wiki_budget * 3) // 4):
            break

    for m in _DEF_CLAUSE_RE.finditer(body_text):
        _add_wiki(m.group(1))
        if len(wikipedia) >= wiki_budget:
            break

    # Fallback: extract compact 3-word concept anchors from scholarly queries
    if len(wikipedia) < wiki_budget:
        for q in scholarly:
            _add_wiki(q)
            if len(wikipedia) >= wiki_budget:
                break

    return {"scholarly": scholarly, "wikipedia": wikipedia}

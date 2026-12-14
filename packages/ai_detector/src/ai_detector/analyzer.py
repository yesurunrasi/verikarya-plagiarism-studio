"""Bilingual (EN + ID) multi-signal stylometric & entropy AI writing analyzer v2."""

from __future__ import annotations

import hashlib
import math
import re
import statistics
import zlib
from dataclasses import dataclass

from similarity_core.language import detect_text_language
from similarity_core.zoning import find_bibliography_start

from .models import (
    TURNITIN_AI_CAVEAT,
    AiDetectionResult,
    AiHighlightCategory,
    AiHighlightSpan,
    AiLanguageCode,
    apply_turnitin_ai_calibration,
)

MAX_QUALIFYING_WORDS = 30_000
MIN_QUALIFYING_WORDS = 300
LOCAL_PROVIDER_NAME = "verikarya-stylometric-v2"
NON_NEURAL_DISCLOSURE = (
    "Metode: Heuristik Non-Neural (verikarya-stylometric-v2). "
    "Untuk akurasi tingkat neural pada bahasa Indonesia/Inggris, aktifkan "
    "konektor GPTZero atau Originality.ai v5 di pengaturan provider. "
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[A-Za-z\u00C0-\u024F]{2,}")
_PARA_BLOCK_RE = re.compile(r"(?:[^\n]+(?:\n(?!\s*\n)[^\n]+)*)")
_URL_ONLY_RE = re.compile(r"^\s*(?:https?://|doi:|www\.)", re.IGNORECASE)
_ENUM_TITLE_RE = re.compile(r"(?m)^\s*\d+\.\s+[A-Z][^:\n]{4,55}:\s+")
_EMPIRICAL_DATA_RE = re.compile(
    r"\b(?:rp\.?\s*\d|tahun\s+(?:19|20)\d{2}|nomor\s+\d+|pasal\s+\d+|"
    r"tabel\s+\d|gambar\s+\d|lampiran\s+[a-z0-9]|"
    r"\d+(?:[.,]\d+)?\s*(?:%|persen|responden|sampel|transaksi|orang|unit))\b",
    re.IGNORECASE,
)

_ID_STOPWORDS = frozenset(
    {
        "yang", "dan", "di", "dari", "untuk", "dengan", "pada", "adalah",
        "dalam", "oleh", "sebagai", "bahwa", "ini", "itu", "atau", "tidak",
        "dapat", "telah", "akan", "juga", "secara", "serta", "sehingga",
        "merupakan", "tersebut",
    }
)
_EN_STOPWORDS = frozenset(
    {
        "the", "and", "of", "to", "in", "that", "is", "for", "with", "as",
        "by", "are", "this", "from", "be", "or", "which", "on", "at", "an",
        "these", "their", "into", "while", "moreover", "furthermore", "however",
    }
)

# High-precision LLM discourse markers (EN + high-specificity ID clichés only)
_LLM_MARKERS_EN = (
    "furthermore",
    "moreover",
    "additionally",
    "in conclusion",
    "it is worth noting",
    "underscores",
    "underscore",
    "pivotal",
    "comprehensive",
    "facilitates",
    "facilitate",
    "seamless",
    "seamlessly",
    "multifaceted",
    "transformative",
    "holistic",
    "leveraging",
    "delve into",
    "realm",
    "tapestry",
    "landscape",
    "fostering",
    "cultivating",
    "empowers",
    "empowering",
    "streamline",
    "meticulous",
    "synergy",
    "paradigm",
    "robust",
    "notably",
    "consequently",
    "ultimately",
)

# Strictly exclude ordinary KBBI/EYD Indonesian connectors ("oleh karena itu",
# "selain itu", "lebih lanjut", "secara sistematis") to prevent academic FPR!
_LLM_MARKERS_ID = (
    "secara keseluruhan",
    "dapat disimpulkan bahwa",
    "secara garis besar",
    "hal ini menegaskan bahwa",
    "transformatif",
    "holistik",
    "komprehensif",
    "memfasilitasi",
    "mengoptimalkan",
    "meminimalisasi",
    "menjembatani kesenjangan",
    "ekosistem digital",
    "infrastruktur informasi",
    "pendekatan yang terintegrasi",
    "kontributor aktif",
    "dinamika dunia",
    "fondasi utama",
    "sangat efektif dalam",
    "terbukti mampu",
    "secara transparan",
    "secara presisi",
    "paradigma baru",
    "sinergi yang kuat",
)

_PARAPHRASE_MARKERS = (
    "peranti lunak",
    "peladen",
    "pangkalan data",
    "peramban",
    "rekayasa perilaku",
    "berformat web",
    "notifikasi dorong",
    "utilitas",
    "instrumen seperti",
    "utilized to",
    "commenced",
    "endeavor",
    "aforementioned",
    "subsequently",
    "demonstrates a",
    "necessitates a",
)

_PERSONAL_FIELD_SIGNALS = (
    "kami",
    "saya",
    "pak ",
    "bu ",
    "wawancara",
    "kuesioner",
    "lampiran",
    "gudang",
    "kamar",
    "stasiun",
    "kemarin",
    "semalam",
    "pukul ",
    "kabupaten ",
    "kota ",
    "dinas ",
    "i ",
    "my ",
    "we found",
    "interviewed",
    "yesterday",
)


@dataclass(frozen=True)
class _ProseBlock:
    char_start: int
    char_end: int
    text: str
    words: list[str]
    sentences: list[str]
    language: AiLanguageCode = "other"


def detect_language(words: list[str]) -> AiLanguageCode:
    """Detect language from normalized word list (lingua + stopword fallback)."""
    if not words:
        return "other"
    sample = words[:1500]
    joined = " ".join(sample[:400])
    lingua_lang = detect_text_language(joined)
    if lingua_lang in ("id", "en", "mixed"):
        return lingua_lang
    id_hits = sum(1 for w in sample if w in _ID_STOPWORDS)
    en_hits = sum(1 for w in sample if w in _EN_STOPWORDS)
    total = id_hits + en_hits
    if total < 8:
        return "other"
    id_ratio = id_hits / total
    en_ratio = en_hits / total
    if id_ratio >= 0.72:
        return "id"
    if en_ratio >= 0.72:
        return "en"
    return "mixed"


def _is_non_prose_block(block: str, words: list[str]) -> bool:
    if len(words) < 28:
        return True
    if " | " in block and block.count("|") >= 3:
        return True
    if _URL_ONLY_RE.match(block):
        return True
    if block.count("....") >= 2 or block.count("{") >= 4:
        return True
    digit_ratio = sum(1 for ch in block if ch.isdigit()) / max(1, len(block))
    if digit_ratio > 0.22:
        return True
    sentences = [
        s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if len(s.split()) >= 5
    ]
    return len(sentences) < 2


def extract_qualifying_prose_blocks(raw_text: str) -> tuple[list[_ProseBlock], int]:
    """Extract Turnitin-style long-form prose blocks excluding bibliography/tables."""
    bib_match = find_bibliography_start(raw_text)
    body_text = raw_text[: bib_match.start()] if bib_match else raw_text
    total_words = len(_WORD_RE.findall(raw_text))

    blocks: list[_ProseBlock] = []
    qualifying_words = 0
    for pm in _PARA_BLOCK_RE.finditer(body_text):
        chunk = pm.group(0).strip()
        if not chunk:
            continue
        words = [w.lower() for w in _WORD_RE.findall(chunk)]
        if _is_non_prose_block(chunk, words):
            continue
        sentences = [
            s.strip()
            for s in _SENTENCE_SPLIT_RE.split(chunk)
            if len(s.split()) >= 4
        ]
        if len(sentences) < 2:
            continue
        lead_ws = len(pm.group(0)) - len(pm.group(0).lstrip())
        blk_lang = detect_text_language(chunk)
        blocks.append(
            _ProseBlock(
                char_start=pm.start() + lead_ws,
                char_end=pm.start() + lead_ws + len(chunk),
                text=chunk,
                words=words,
                sentences=sentences,
                language=blk_lang,
            )
        )
        qualifying_words += len(words)
        if qualifying_words >= MAX_QUALIFYING_WORDS:
            break
    return (blocks, total_words)


def _score_prose_block(
    block: _ProseBlock,
    doc_lang: AiLanguageCode = "other",
) -> tuple[float, AiHighlightCategory, list[str], dict[str, float]]:
    """Compute language-calibrated multi-signal AI likelihood in [0.0, 1.0]."""
    words = block.words
    n_words = max(1, len(words))
    lower_text = block.text.lower()
    eff_lang = block.language if block.language in ("id", "en") else doc_lang
    is_id = eff_lang == "id"

    # 1. Sentence-length burstiness (CV = stdev / mean)
    sent_lens = [len(_WORD_RE.findall(s)) for s in block.sentences]
    mean_len = statistics.fmean(sent_lens) if sent_lens else 15.0
    cv = (
        statistics.pstdev(sent_lens) / max(1.0, mean_len)
        if len(sent_lens) >= 2
        else 0.45
    )
    cv_ceiling = 0.32 if is_id else 0.38
    uniformity_score = max(0.0, min(1.0, (cv_ceiling - cv) / 0.24))
    if 16.0 <= mean_len <= 32.0:
        uniformity_score = min(1.0, uniformity_score * 1.12)
    elif mean_len < 11.0:
        uniformity_score *= 0.55

    # 2. Compression predictability (zlib ratio normalized against expected curve)
    norm_bytes = " ".join(words).encode("utf-8")
    comp_ratio = len(zlib.compress(norm_bytes, level=6)) / max(1, len(norm_bytes))
    expected_ratio = max(
        0.42, 0.64 - 0.045 * math.log(max(1.0, len(norm_bytes) / 180.0))
    )
    predictability_score = max(
        0.0, min(1.0, (expected_ratio - comp_ratio) / 0.14)
    )

    # 3. Discourse & cliché density (EN + high-specificity ID markers per 100 words)
    en_hits = sum(lower_text.count(m) for m in _LLM_MARKERS_EN)
    id_hits = sum(lower_text.count(m) for m in _LLM_MARKERS_ID)
    marker_hits = en_hits + id_hits
    enum_hits = len(_ENUM_TITLE_RE.findall(block.text))
    marker_rate = ((marker_hits + enum_hits * 1.4) / n_words) * 100.0
    discourse_floor = 2.0 if is_id else 1.4
    discourse_score = max(0.0, min(1.0, (marker_rate - discourse_floor) / 5.2))

    # 4. Sentence starter repetition & structural symmetry
    starters: list[str] = []
    for s in block.sentences:
        sw = _WORD_RE.findall(s.lower())
        if sw:
            starters.append(sw[0])
    unique_starter_ratio = len(set(starters)) / max(1, len(starters))
    starter_score = (
        max(0.0, min(1.0, (0.85 - unique_starter_ratio) / 0.45))
        if len(starters) >= 3
        else 0.0
    )

    # 5. Language-calibrated formal vocabulary smoothing
    # Indonesian affixes (me-kan, pe-an, ber-an) naturally produce longer words!
    avg_word_len = sum(len(w) for w in words) / n_words
    long_word_ratio = sum(1 for w in words if len(w) >= 8) / n_words
    len_base = 7.4 if is_id else 5.4
    long_base = 0.48 if is_id else 0.24
    formality_score = (
        max(0.0, min(1.0, (avg_word_len - len_base) / 2.2)) * 0.6
        + max(0.0, min(1.0, (long_word_ratio - long_base) / 0.24)) * 0.4
    )

    # 6. Paraphraser / word-spinner footprint
    para_hits = sum(lower_text.count(m) for m in _PARAPHRASE_MARKERS)
    para_rate = (para_hits / n_words) * 100.0
    paraphrase_score = max(0.0, min(1.0, para_rate / 2.2))

    # Human & empirical grounding discount (anecdotes, concrete data, regulations)
    human_hits = sum(1 for sig in _PERSONAL_FIELD_SIGNALS if sig in lower_text)
    empirical_hits = len(_EMPIRICAL_DATA_RE.findall(block.text))
    has_dialogue_or_exclaim = (
        ("!" in block.text) or ('"' in block.text) or ("\u201c" in block.text)
    )
    human_discount = min(
        0.34,
        human_hits * 0.065
        + min(0.18, empirical_hits * 0.06)
        + (0.09 if has_dialogue_or_exclaim else 0.0),
    )

    raw_prob = (
        0.36 * discourse_score
        + 0.24 * uniformity_score
        + 0.14 * formality_score
        + 0.12 * starter_score
        + 0.08 * predictability_score
        + 0.06 * paraphrase_score
        - human_discount
    )
    elevated_signals = sum(
        1
        for s in (
            discourse_score >= 0.40,
            uniformity_score >= 0.45,
            formality_score >= 0.45,
            starter_score >= 0.40,
            predictability_score >= 0.45,
            paraphrase_score >= 0.45,
        )
        if s
    )
    if elevated_signals < 2:
        raw_prob *= 0.58
    if is_id and discourse_score < 0.20 and paraphrase_score < 0.35:
        # Formal Indonesian prose with low cliché rate must not trigger on cadence alone
        raw_prob *= 0.65

    prob = max(0.0, min(0.99, raw_prob))
    category: AiHighlightCategory = (
        "AI_PARAPHRASED"
        if paraphrase_score >= 0.45 and para_hits >= 2
        else "AI_GENERATED"
    )

    ev_labels: list[str] = []
    if discourse_score >= 0.40:
        ev_labels.append("LLM Discourse Density")
    if uniformity_score >= 0.45:
        ev_labels.append("Low Sentence Burstiness")
    if formality_score >= 0.50:
        ev_labels.append("Uniform Formal Lexicon")
    if starter_score >= 0.40:
        ev_labels.append("Repetitive Clause Starters")
    if paraphrase_score >= 0.45:
        ev_labels.append("AI-Paraphrase Footprint")

    metrics = {
        "burstiness_cv": round(cv, 3),
        "compression_ratio": round(comp_ratio, 3),
        "discourse_score": round(discourse_score, 3),
        "formality_score": round(formality_score, 3),
        "paraphrase_score": round(paraphrase_score, 3),
    }
    return (prob, category, ev_labels, metrics)


def _with_non_neural_caveat(result: AiDetectionResult) -> AiDetectionResult:
    """Attach explicit non-neural heuristic disclosure for transparency."""
    note = (
        f"{NON_NEURAL_DISCLOSURE}{result.caveat_note}"
        if NON_NEURAL_DISCLOSURE not in result.caveat_note
        else result.caveat_note
    )
    return AiDetectionResult(
        status=result.status,
        overall_ai_pct=result.overall_ai_pct,
        raw_ai_pct=result.raw_ai_pct,
        display_label=result.display_label,
        ai_generated_pct=result.ai_generated_pct,
        ai_paraphrased_pct=result.ai_paraphrased_pct,
        qualifying_word_count=result.qualifying_word_count,
        total_word_count=result.total_word_count,
        language=result.language,
        provider=result.provider,
        caveat_note=note or f"{NON_NEURAL_DISCLOSURE}{TURNITIN_AI_CAVEAT}",
        signals=result.signals,
        highlighted_spans=result.highlighted_spans,
    )


def analyze_ai_writing(
    raw_text: str,
    *,
    min_qualifying_words: int = MIN_QUALIFYING_WORDS,
) -> AiDetectionResult:
    """Analyze manuscript prose locally with language-calibrated v2 heuristics."""
    blocks, total_words = extract_qualifying_prose_blocks(raw_text)
    all_words = [w for b in blocks for w in b.words]
    qualifying_words = len(all_words)
    lang = detect_language(
        all_words or [w.lower() for w in _WORD_RE.findall(raw_text[:4000])]
    )

    if not blocks:
        res = apply_turnitin_ai_calibration(
            raw_ai_pct=0,
            ai_generated_pct=0,
            ai_paraphrased_pct=0,
            qualifying_word_count=0,
            total_word_count=total_words,
            language=lang,
            provider=LOCAL_PROVIDER_NAME,
            signals={},
            candidate_spans=[],
            min_qualifying_words=min_qualifying_words,
        )
        return _with_non_neural_caveat(res)

    flagged_spans: list[AiHighlightSpan] = []
    ai_gen_words = 0
    ai_para_words = 0
    agg_burst: list[float] = []
    agg_comp: list[float] = []
    agg_disc: list[float] = []
    agg_form: list[float] = []
    agg_para: list[float] = []

    for blk in blocks:
        prob, cat, ev_labels, m = _score_prose_block(blk, doc_lang=lang)
        agg_burst.append(m["burstiness_cv"])
        agg_comp.append(m["compression_ratio"])
        agg_disc.append(m["discourse_score"])
        agg_form.append(m["formality_score"])
        agg_para.append(m["paraphrase_score"])

        blk_threshold = 0.56 if blk.language == "id" else 0.52
        if prob >= blk_threshold:
            w_cnt = len(blk.words)
            if cat == "AI_PARAPHRASED":
                ai_para_words += w_cnt
            else:
                ai_gen_words += w_cnt
            digest = hashlib.blake2b(
                f"ai:{blk.char_start}:{blk.char_end}".encode(),
                digest_size=6,
            ).hexdigest()
            flagged_spans.append(
                AiHighlightSpan(
                    span_id=f"ai-{digest}",
                    char_start=blk.char_start,
                    char_end=blk.char_end,
                    word_count=w_cnt,
                    probability=round(prob, 3),
                    category=cat,
                    text_excerpt=blk.text[:360],
                    signals=tuple(ev_labels),
                )
            )

    flagged_words = ai_gen_words + ai_para_words
    raw_pct = (
        round((flagged_words / qualifying_words) * 100.0)
        if qualifying_words > 0
        else 0
    )
    gen_pct = (
        round((ai_gen_words / qualifying_words) * 100.0)
        if qualifying_words > 0
        else 0
    )
    para_pct = (
        round((ai_para_words / qualifying_words) * 100.0)
        if qualifying_words > 0
        else 0
    )
    signals = {
        "burstiness_cv": round(statistics.fmean(agg_burst), 3),
        "compression_ratio": round(statistics.fmean(agg_comp), 3),
        "discourse_score": round(statistics.fmean(agg_disc), 3),
        "formality_score": round(statistics.fmean(agg_form), 3),
        "paraphrase_score": round(statistics.fmean(agg_para), 3),
    }

    calibrated = apply_turnitin_ai_calibration(
        raw_ai_pct=raw_pct,
        ai_generated_pct=gen_pct,
        ai_paraphrased_pct=para_pct,
        qualifying_word_count=qualifying_words,
        total_word_count=total_words,
        language=lang,
        provider=LOCAL_PROVIDER_NAME,
        signals=signals,
        candidate_spans=flagged_spans,
        min_qualifying_words=min_qualifying_words,
    )
    return _with_non_neural_caveat(calibrated)

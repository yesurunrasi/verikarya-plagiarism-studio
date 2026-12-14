"""Pluggable SSRF-guarded commercial AI writing detection API adapters (v2)."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx

from .analyzer import (
    MIN_QUALIFYING_WORDS,
    _ProseBlock,
    analyze_ai_writing,
    detect_language,
    extract_qualifying_prose_blocks,
)
from .models import (
    AiDetectionResult,
    AiHighlightSpan,
    AiLanguageCode,
    AiProviderConfig,
    apply_turnitin_ai_calibration,
)

AI_PROVIDER_ALLOWED_HOSTS = frozenset(
    {
        "api.gptzero.me",
        "text.api.pangram.com",
        "text.external-api.pangram.com",
        "api.originality.ai",
        "api.sapling.ai",
        "api.gowinston.ai",
        "id.copyleaks.com",
        "api.copyleaks.com",
    }
)


async def _guard_provider_url(url: str, *, skip_dns: bool = False) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if (
        parsed.scheme != "https"
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
        or host not in AI_PROVIDER_ALLOWED_HOSTS
    ):
        raise ValueError(f"Host AI provider tidak diizinkan: {url}")
    if skip_dns:
        return
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    if not infos:
        raise ValueError(f"DNS gagal untuk host AI provider '{host}'.")
    for info in infos:
        ip_obj = ipaddress.ip_address(info[4][0])
        if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
            ip_obj = ip_obj.ipv4_mapped
        if not ip_obj.is_global or ip_obj.is_private or ip_obj.is_loopback:
            raise ValueError(f"Blocked non-global IP for AI provider: {ip_obj}")


def _map_spans_to_raw_text(
    raw_text: str,
    blocks: list[_ProseBlock],
    items: list[tuple[str, float, str]],
    provider: str,
) -> list[AiHighlightSpan]:
    """Map provider snippets back to raw_text char offsets via prose blocks."""
    spans: list[AiHighlightSpan] = []
    block_min_start = blocks[0].char_start if blocks else 0
    cursor = block_min_start
    seen_ranges: set[tuple[int, int]] = set()

    for snippet, prob, cat in items:
        clean = snippet.strip()
        if len(clean) < 20 or prob < 0.55:
            continue
        needle = clean[:96]
        pos = -1

        # Prefer locating snippet inside qualifying prose blocks (avoids TOC hits)
        for blk in blocks:
            if blk.char_end <= cursor:
                continue
            rel = blk.text.find(needle)
            if rel >= 0:
                pos = blk.char_start + rel
                break

        if pos < 0:
            pos = raw_text.find(needle, cursor)
        if pos < 0:
            pos = raw_text.find(needle, block_min_start)
        if pos < 0:
            pos = raw_text.find(needle)
        if pos < 0:
            continue

        end_pos = min(len(raw_text), pos + len(clean))
        if (pos, end_pos) in seen_ranges:
            continue
        seen_ranges.add((pos, end_pos))
        cursor = max(cursor, end_pos)

        digest = hashlib.blake2b(
            f"{provider}:{pos}:{end_pos}".encode(), digest_size=6
        ).hexdigest()
        spans.append(
            AiHighlightSpan(
                span_id=f"ai-{digest}",
                char_start=pos,
                char_end=end_pos,
                word_count=len(clean.split()),
                probability=round(min(1.0, max(0.0, prob)), 3),
                category=(
                    "AI_PARAPHRASED" if cat == "AI_PARAPHRASED" else "AI_GENERATED"
                ),
                text_excerpt=clean[:360],
                signals=(f"Verified via {provider}",),
            )
        )
    return spans


async def _call_gptzero(
    client: httpx.AsyncClient,
    prose_text: str,
    raw_text: str,
    blocks: list[_ProseBlock],
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    """Call GPTZero v2 predict/text API (supports ID & EN, zero retention)."""
    url = "https://api.gptzero.me/v2/predict/text"
    await _guard_provider_url(url, skip_dns=skip_dns)
    resp = await client.post(
        url,
        headers={
            "x-api-key": api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        json={
            "document": prose_text[:50_000],
            "multilingual": True,
        },
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    docs = data.get("documents", [])
    doc_obj = (
        docs[0]
        if isinstance(docs, list) and docs and isinstance(docs[0], dict)
        else data
    )
    comp_prob = float(
        doc_obj.get(
            "completely_generated_prob",
            doc_obj.get("average_generated_prob", 0.0),
        )
        or 0.0
    )
    raw_pct = round(min(1.0, max(0.0, comp_prob)) * 100.0)
    items: list[tuple[str, float, str]] = []
    sentences = doc_obj.get("sentences", [])
    for sent in sentences if isinstance(sentences, list) else []:
        if not isinstance(sent, dict):
            continue
        s_txt = str(sent.get("sentence") or "")
        s_prob = float(sent.get("generated_prob", 0.0) or 0.0)
        flagged = bool(sent.get("highlight_sentence_for_ai", s_prob >= 0.65))
        if s_txt and flagged and s_prob >= 0.55:
            items.append((s_txt, s_prob, "AI_GENERATED"))
    spans = _map_spans_to_raw_text(raw_text, blocks, items, "gptzero")
    return (raw_pct, raw_pct, 0, spans)


async def _call_pangram(
    client: httpx.AsyncClient,
    prose_text: str,
    raw_text: str,
    blocks: list[_ProseBlock],
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    """Call Pangram AI detector (top EN accuracy; skipped for ID in auto mode)."""
    url = "https://text.api.pangram.com/v3"
    await _guard_provider_url(url, skip_dns=skip_dns)
    resp = await client.post(
        url,
        headers={"x-api-key": api_key},
        json={"text": prose_text[:60_000]},
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    frac_ai = float(data.get("fraction_ai", data.get("ai_likelihood", 0.0)) or 0.0)
    frac_assisted = float(data.get("fraction_ai_assisted", 0.0) or 0.0)
    raw_pct = round(min(1.0, max(0.0, frac_ai + frac_assisted)) * 100.0)
    gen_pct = round(min(1.0, max(0.0, frac_ai)) * 100.0)
    para_pct = round(min(1.0, max(0.0, frac_assisted)) * 100.0)
    win_items: list[tuple[str, float, str]] = []
    for w in data.get("windows", []) if isinstance(data.get("windows"), list) else []:
        if not isinstance(w, dict):
            continue
        w_text = str(w.get("text") or "")
        w_score = float(w.get("ai_assistance_score", w.get("score", 0.0)) or 0.0)
        label = str(w.get("label") or "").lower()
        cat = (
            "AI_PARAPHRASED"
            if "assisted" in label or "mixed" in label
            else "AI_GENERATED"
        )
        if w_text and w_score >= 0.55:
            win_items.append((w_text, w_score, cat))
    spans = _map_spans_to_raw_text(raw_text, blocks, win_items, "pangram")
    return (raw_pct, gen_pct, para_pct, spans)


async def _call_originality(
    client: httpx.AsyncClient,
    prose_text: str,
    raw_text: str,
    blocks: list[_ProseBlock],
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    """Call Originality.ai v3 scan using model-5.0 (supports Bahasa Indonesia)."""
    url = "https://api.originality.ai/api/v3/scan"
    await _guard_provider_url(url, skip_dns=skip_dns)
    resp = await client.post(
        url,
        headers={"X-OAI-API-KEY": api_key},
        json={
            "content": prose_text[:60_000],
            "check_ai": True,
            "check_plagiarism": False,
            "aiModelVersion": "model-5.0",
            "storeScan": False,
        },
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    ai_block = (
        data.get("results", {}).get("ai", {})
        if isinstance(data.get("results"), dict)
        else data.get("ai", {})
    )
    score_obj = ai_block.get("score", {}) if isinstance(ai_block, dict) else {}
    fake_score = float(score_obj.get("fake", score_obj.get("ai", 0.0)) or 0.0)
    raw_pct = round(min(1.0, max(0.0, fake_score)) * 100.0)
    ai_blocks = ai_block.get("blocks", []) if isinstance(ai_block, dict) else []
    items: list[tuple[str, float, str]] = []
    for blk in ai_blocks if isinstance(ai_blocks, list) else []:
        if not isinstance(blk, dict):
            continue
        b_txt = str(blk.get("text") or "")
        b_sc = float(
            (blk.get("result", {}) or {}).get("fake", blk.get("score", 0.0)) or 0.0
        )
        if b_txt and b_sc >= 0.55:
            items.append((b_txt, b_sc, "AI_GENERATED"))
    spans = _map_spans_to_raw_text(raw_text, blocks, items, "originality")
    return (raw_pct, raw_pct, 0, spans)


async def _call_sapling(
    client: httpx.AsyncClient,
    prose_text: str,
    raw_text: str,
    blocks: list[_ProseBlock],
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    url = "https://api.sapling.ai/api/v1/aidetect"
    await _guard_provider_url(url, skip_dns=skip_dns)
    resp = await client.post(
        url,
        json={"key": api_key, "text": prose_text[:60_000], "sent_scores": True},
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    score = float(data.get("score", 0.0) or 0.0)
    raw_pct = round(min(1.0, max(0.0, score)) * 100.0)
    items: list[tuple[str, float, str]] = []
    sent_rows = data.get("sentence_scores", [])
    for row in sent_rows if isinstance(sent_rows, list) else []:
        if isinstance(row, dict):
            s_txt = str(row.get("sentence") or "")
            s_sc = float(row.get("score", 0.0) or 0.0)
            if s_txt and s_sc >= 0.60:
                items.append((s_txt, s_sc, "AI_GENERATED"))
    spans = _map_spans_to_raw_text(raw_text, blocks, items, "sapling")
    return (raw_pct, raw_pct, 0, spans)


async def _call_winston(
    client: httpx.AsyncClient,
    prose_text: str,
    raw_text: str,
    blocks: list[_ProseBlock],
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    url = "https://api.gowinston.ai/v2/ai-content-detection"
    await _guard_provider_url(url, skip_dns=skip_dns)
    resp = await client.post(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"text": prose_text[:60_000], "sentences": True, "language": "auto"},
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    human_score = float(data.get("score", 100.0) or 100.0)
    raw_pct = max(0, min(100, round(100.0 - human_score)))
    items: list[tuple[str, float, str]] = []
    w_rows = data.get("sentences", [])
    for row in w_rows if isinstance(w_rows, list) else []:
        if isinstance(row, dict):
            s_txt = str(row.get("text") or "")
            s_human = float(row.get("score", 100.0) or 100.0)
            s_ai = max(0.0, min(1.0, (100.0 - s_human) / 100.0))
            if s_txt and s_ai >= 0.60:
                items.append((s_txt, s_ai, "AI_GENERATED"))
    spans = _map_spans_to_raw_text(raw_text, blocks, items, "winston")
    return (raw_pct, raw_pct, 0, spans)


async def _call_copyleaks(
    client: httpx.AsyncClient,
    prose_text: str,
    email: str,
    api_key: str,
    *,
    skip_dns: bool,
) -> tuple[int, int, int, list[AiHighlightSpan]]:
    login_url = "https://id.copyleaks.com/v3/account/login/api"
    await _guard_provider_url(login_url, skip_dns=skip_dns)
    login_resp = await client.post(login_url, json={"email": email, "key": api_key})
    login_resp.raise_for_status()
    access_token = str(login_resp.json().get("access_token") or "").strip()
    if not access_token:
        raise ValueError("Copyleaks token kosong.")

    scan_id = f"vk-{uuid.uuid4().hex[:16]}"
    check_url = f"https://api.copyleaks.com/v2/writer-detector/{scan_id}/check"
    await _guard_provider_url(check_url, skip_dns=skip_dns)
    resp = await client.post(
        check_url,
        headers={"Authorization": f"Bearer {access_token}"},
        json={"text": prose_text[:60_000], "sensitivity": 2},
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    summary = data.get("summary", {}) if isinstance(data.get("summary"), dict) else {}
    ai_frac = float(summary.get("ai", 0.0) or 0.0)
    raw_pct = round(min(1.0, max(0.0, ai_frac)) * 100.0)
    return (raw_pct, raw_pct, 0, [])


def resolve_language_aware_providers(
    cfg: AiProviderConfig, language: AiLanguageCode
) -> list[str]:
    """Select commercial AI providers compatible with manuscript language."""
    pref = cfg.provider.strip().lower()
    if pref == "local":
        return []
    if pref != "auto":
        return [pref]

    order: list[str] = []
    if language in ("id", "mixed"):
        # ID/mixed: NEVER route to Pangram or Copyleaks AI (unsupported -> high FPR)
        if cfg.gptzero_api_key.strip():
            order.append("gptzero")
        if cfg.originality_api_key.strip():
            order.append("originality")
        if cfg.winston_api_key.strip():
            order.append("winston")
        if cfg.sapling_api_key.strip():
            order.append("sapling")
        return order

    # EN / other: Pangram 4.1 leads FPR, then GPTZero, Originality 5.0, Copyleaks
    if cfg.pangram_api_key.strip():
        order.append("pangram")
    if cfg.gptzero_api_key.strip():
        order.append("gptzero")
    if cfg.originality_api_key.strip():
        order.append("originality")
    if cfg.copyleaks_email.strip() and cfg.copyleaks_api_key.strip():
        order.append("copyleaks")
    if cfg.winston_api_key.strip():
        order.append("winston")
    if cfg.sapling_api_key.strip():
        order.append("sapling")
    return order


async def detect_ai_writing_async(
    raw_text: str,
    *,
    config: AiProviderConfig | None = None,
    enable_live: bool = True,
    min_qualifying_words: int = MIN_QUALIFYING_WORDS,
    transport: httpx.AsyncBaseTransport | None = None,
    skip_ssrf_dns_for_test: bool = False,
) -> tuple[AiDetectionResult, list[str]]:
    """Run language-aware AI API with exact raw_text offsets & local v2 fallback."""
    cfg = config or AiProviderConfig()
    blocks, total_words = extract_qualifying_prose_blocks(raw_text)
    all_words = [w for b in blocks for w in b.words]
    qualifying_words = len(all_words)
    lang = detect_language(all_words)

    if qualifying_words < min_qualifying_words or not enable_live:
        return (
            analyze_ai_writing(raw_text, min_qualifying_words=min_qualifying_words),
            [],
        )

    candidates = resolve_language_aware_providers(cfg, lang)
    if not candidates:
        return (
            analyze_ai_writing(raw_text, min_qualifying_words=min_qualifying_words),
            [],
        )

    prose_joined = "\n\n".join(b.text for b in blocks)
    warnings: list[str] = []
    async with httpx.AsyncClient(
        timeout=cfg.timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        for prov in candidates:
            try:
                if prov == "gptzero" and cfg.gptzero_api_key.strip():
                    raw_p, gen_p, para_p, spans = await _call_gptzero(
                        client,
                        prose_joined,
                        raw_text,
                        blocks,
                        cfg.gptzero_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                elif prov == "pangram" and cfg.pangram_api_key.strip():
                    raw_p, gen_p, para_p, spans = await _call_pangram(
                        client,
                        prose_joined,
                        raw_text,
                        blocks,
                        cfg.pangram_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                elif prov == "originality" and cfg.originality_api_key.strip():
                    raw_p, gen_p, para_p, spans = await _call_originality(
                        client,
                        prose_joined,
                        raw_text,
                        blocks,
                        cfg.originality_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                elif prov == "sapling" and cfg.sapling_api_key.strip():
                    raw_p, gen_p, para_p, spans = await _call_sapling(
                        client,
                        prose_joined,
                        raw_text,
                        blocks,
                        cfg.sapling_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                elif prov == "winston" and cfg.winston_api_key.strip():
                    raw_p, gen_p, para_p, spans = await _call_winston(
                        client,
                        prose_joined,
                        raw_text,
                        blocks,
                        cfg.winston_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                elif (
                    prov == "copyleaks"
                    and cfg.copyleaks_email.strip()
                    and cfg.copyleaks_api_key.strip()
                ):
                    raw_p, gen_p, para_p, spans = await _call_copyleaks(
                        client,
                        prose_joined,
                        cfg.copyleaks_email.strip(),
                        cfg.copyleaks_api_key.strip(),
                        skip_dns=skip_ssrf_dns_for_test,
                    )
                else:
                    continue

                result = apply_turnitin_ai_calibration(
                    raw_ai_pct=raw_p,
                    ai_generated_pct=gen_p,
                    ai_paraphrased_pct=para_p,
                    qualifying_word_count=qualifying_words,
                    total_word_count=total_words,
                    language=lang,
                    provider=prov,
                    signals={"provider_confidence": 1.0},
                    candidate_spans=spans,
                    min_qualifying_words=min_qualifying_words,
                )
                return (result, warnings)
            except (httpx.HTTPError, ValueError, TypeError, OSError):
                warnings.append(
                    f"AI Detector API '{prov}' tidak tersedia; beralih otomatis "
                    "ke mesin lokal VeriKarya Stylometric v2 (Heuristik Non-Neural)."
                )

    local_res = analyze_ai_writing(raw_text, min_qualifying_words=min_qualifying_words)
    return (local_res, warnings)

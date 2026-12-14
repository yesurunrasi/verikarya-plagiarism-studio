"""Intra-cohort peer collusion detection via body-only Winnowing fingerprints."""

from __future__ import annotations

from dataclasses import dataclass

from .winnowing import compute_winnowing_hashes
from .zoning import find_bibliography_start, tokenize_document


@dataclass(frozen=True)
class PeerSubmissionDoc:
    """Minimal submission snapshot for peer collusion comparison."""

    submission_id: str
    title: str
    author_name: str
    raw_text: str
    user_id: str | None = None


@dataclass(frozen=True)
class PeerCollusionPair:
    """Detected cross-submission lexical overlap excluding bibliography."""

    submission_a_id: str
    submission_a_title: str
    submission_a_author: str
    submission_b_id: str
    submission_b_title: str
    submission_b_author: str
    shared_fingerprints: int
    similarity_pct: int
    sample_shared_phrase: str
    body_overlap_pct: int = 0
    matched_word_count: int = 0


def _strip_bibliography(raw_text: str) -> str:
    match = find_bibliography_start(raw_text)
    if match:
        return raw_text[: match.start()]
    return raw_text


def compute_peer_collusion_pairs(
    docs: list[PeerSubmissionDoc],
    *,
    k: int = 5,
    window: int = 4,
    min_similarity_pct: int = 10,
    max_pairs: int = 50,
    exclude_same_author: bool = True,
    max_doc_freq: int | None = None,
) -> list[PeerCollusionPair]:
    """Compute pairwise Winnowing fingerprint overlap across cohort documents."""
    if len(docs) < 2:
        return []

    doc_tokens: list[list[str]] = []
    doc_fp_pos: list[dict[int, int]] = []
    inverted: dict[int, list[int]] = {}

    for idx, doc in enumerate(docs):
        body = _strip_bibliography(doc.raw_text)
        tokens = tokenize_document(body)
        norms = [t.normalized for t in tokens]
        doc_tokens.append(norms)
        fps = compute_winnowing_hashes(tokens, k=k, window=window)
        fp_map: dict[int, int] = {}
        for h_val, pos in fps:
            if h_val not in fp_map:
                fp_map[h_val] = pos
        doc_fp_pos.append(fp_map)
        for h_val in fp_map:
            inverted.setdefault(h_val, []).append(idx)

    if max_doc_freq is not None:
        freq_cap = max(2, max_doc_freq)
        skip_hashes = {
            h for h, idxs in inverted.items() if len(idxs) > freq_cap
        }
    elif len(docs) >= 5:
        # Distinguish small shared campus templates (<45% of doc hashes) from
        # mass cohort cheating where many students copy the majority of a paper.
        ubiq_thresh = max(4, int(len(docs) * 0.6))
        ubiq_hashes = {
            h for h, idxs in inverted.items() if len(idxs) >= ubiq_thresh
        }
        if ubiq_hashes:
            ratios = sorted(
                sum(1 for h in fp_map if h in ubiq_hashes)
                / max(1, len(fp_map))
                for fp_map in doc_fp_pos
                if fp_map
            )
            median_ratio = ratios[len(ratios) // 2] if ratios else 0.0
            skip_hashes = ubiq_hashes if median_ratio <= 0.45 else set()
        else:
            skip_hashes = set()
    else:
        skip_hashes = set()

    pair_hits: dict[tuple[int, int], list[int]] = {}
    for h_val, doc_indices in inverted.items():
        if len(doc_indices) < 2 or h_val in skip_hashes:
            continue
        for i in range(len(doc_indices)):
            a = doc_indices[i]
            da = docs[a]
            for j in range(i + 1, len(doc_indices)):
                b = doc_indices[j]
                db = docs[b]
                if (
                    exclude_same_author
                    and da.user_id
                    and db.user_id
                    and da.user_id == db.user_id
                ):
                    continue
                pair_hits.setdefault((a, b), []).append(h_val)

    results: list[PeerCollusionPair] = []
    for (a, b), shared_hashes in pair_hits.items():
        shared_cnt = len(shared_hashes)
        if shared_cnt < 3:
            continue
        min_fps = min(len(doc_fp_pos[a]), len(doc_fp_pos[b]))
        if min_fps < 4:
            continue
        overlap_pct = min(100, round((shared_cnt / max(1, min_fps)) * 100))
        if overlap_pct < min_similarity_pct:
            continue

        # Estimate unique matched words from shared fingerprint token intervals
        covered_positions: set[int] = set()
        for sh in shared_hashes:
            p0 = doc_fp_pos[a][sh]
            for off in range(p0, min(len(doc_tokens[a]), p0 + k)):
                covered_positions.add(off)
        matched_words = len(covered_positions)

        sample_hash = shared_hashes[0]
        pos_a = doc_fp_pos[a][sample_hash]
        phrase = " ".join(doc_tokens[a][pos_a : pos_a + k]).strip()
        da = docs[a]
        db = docs[b]
        results.append(
            PeerCollusionPair(
                submission_a_id=da.submission_id,
                submission_a_title=da.title,
                submission_a_author=da.author_name,
                submission_b_id=db.submission_id,
                submission_b_title=db.title,
                submission_b_author=db.author_name,
                shared_fingerprints=shared_cnt,
                similarity_pct=overlap_pct,
                sample_shared_phrase=phrase,
                body_overlap_pct=overlap_pct,
                matched_word_count=matched_words,
            )
        )

    results.sort(
        key=lambda p: (
            -p.similarity_pct,
            -p.shared_fingerprints,
            p.submission_a_id,
            p.submission_b_id,
        )
    )
    return results[:max_pairs]

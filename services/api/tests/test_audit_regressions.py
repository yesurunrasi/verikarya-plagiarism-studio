"""Regression tests covering every Critical & High audit finding (Cycle 2)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from citation_auditor import audit_citation_consistency, extract_citations_from_text
from fastapi.testclient import TestClient
from similarity_core import (
    PeerSubmissionDoc,
    compute_peer_collusion_pairs,
    detect_forensic_flags,
    tokenize_document,
)
from similarity_core.forensics import MAX_FORENSIC_FLAGS
from similarity_core.zoning import find_bibliography_start
from tca_adapter.webhook import parse_tca_webhook_event, verify_tca_signature

from verikarya_api.core.config import settings
from verikarya_api.core.rate_limit import _is_trusted_proxy
from verikarya_api.main import create_app


def test_forensics_dos_cap_and_anti_evasion_bypasses_closed() -> None:
    # 1. Critical O(N^2) DoS fix: 100 KB adversarial zero-width payload finishes fast & capped
    t0 = time.monotonic()
    evil = "a\u200b" * 50_000
    dos_flags = detect_forensic_flags(evil)
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0
    assert len(dos_flags) == MAX_FORENSIC_FLAGS
    assert all(f.expected_char == "" and f.expected_codepoint == "None" for f in dos_flags)

    # 2. Zero-width split inside word MUST still flag inner HOMOGLYPH
    zw_homoglyph = "Penelitian akademik tentang p\u200b\u0430\u200bper ilmiah modern."
    flags_zwh = detect_forensic_flags(zw_homoglyph)
    types_zwh = {f.flag_type for f in flags_zwh}
    assert "ZERO_WIDTH" in types_zwh
    assert "HOMOGLYPH" in types_zwh

    # 3. All-confusable lookalike word in predominantly Latin text MUST be flagged
    all_conf = (
        "Analisis metodologi penelitian ini menjelaskan \u0430\u0440\u0430 "
        "yang dimaksud dengan deteksi plagiarisme akademik."
    )
    flags_all = detect_forensic_flags(all_conf)
    assert any(f.flag_type == "HOMOGLYPH" and f.word == "apa" for f in flags_all)

    # 4. U+2060 Word Joiner & uppercase Cyrillic C/s must NOT bypass flagging or Winnowing
    obf = "Pengembangan \u0421omputer \u0455istem pembel\u2060ajaran berbasis web."
    flags_obf = detect_forensic_flags(obf)
    assert any(f.flag_type == "ZERO_WIDTH" and "U+2060" in f.bad_char for f in flags_obf)
    assert sum(1 for f in flags_obf if f.flag_type == "HOMOGLYPH") >= 2
    norms = [t.normalized for t in tokenize_document(obf)]
    assert "computer" in norms
    assert "sistem" in norms
    assert "pembelajaran" in norms


def test_toc_bibliography_heading_never_truncates_manuscript_or_citations() -> None:
    thesis = (
        "DAFTAR ISI\n"
        "BAB I PENDAHULUAN\n"
        "DAFTAR PUSTAKA\n\n"
        "BAB I PENDAHULUAN\n"
        + ("Penelitian sistem informasi berbasis web untuk evaluasi akademik. " * 25)
        + "\nMenurut Li (2024) dan Smith (2024) pendekatan Winnowing sangat efektif.\n\n"
        "DAFTAR PUSTAKA\n"
        "Li, W. (2024). Efficient Plagiarism Detection.\n"
        "  Journal of Computing, pp. 1985-1999.\n"
        "  https://doi.org/10.1000/abc(2024)\n"
        "Smith, J. (2019). Legacy Text Indexing, pp. 1980-1995, 2019.\n\n"
        "LAMPIRAN\n"
        "Lampiran kode sumber tidak boleh dianggap entri daftar pustaka panjang.\n"
    )
    bib_m = find_bibliography_start(thesis)
    assert bib_m is not None
    assert bib_m.start() > thesis.index("BAB I PENDAHULUAN\nPenelitian")

    cites = extract_citations_from_text(thesis)
    assert len(cites) == 2
    assert cites[0].doi == "10.1000/abc(2024)"
    assert cites[0].claimed_year == 2024
    assert cites[1].claimed_year == 2019

    consistency = audit_citation_consistency(thesis, cites)
    # Li (2024) matched; Smith (2024) flagged missing because bib only has Smith (2019)!
    assert "Smith (2024)" in consistency.missing_in_bibliography
    assert "Li (2024)" not in consistency.missing_in_bibliography


def test_ieee_numeric_citations_and_collusion_author_and_cohort_fixes() -> None:
    ieee_doc = (
        "Algoritma fingerprinting lokal dijelaskan secara mendalam pada [1] dan [2].\n\n"
        "References\n"
        "[1] S. Schleimer, D. Wilkerson, and A. Aiken, \"Winnowing\", 2003.\n"
        "[2] M. Potthast, \"Overview of Plagiarism Detection\", 2010.\n"
        "[3] K. Tanaka, \"Unused Reference Not Cited\", 2022.\n"
    )
    cites = extract_citations_from_text(ieee_doc)
    assert len(cites) == 3
    report = audit_citation_consistency(ieee_doc, cites)
    assert report.missing_in_bibliography == ()
    assert len(report.uncited_in_body) == 1
    assert "Tanaka" in report.uncited_in_body[0]

    shared_body = (
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mampu "
        "mendeteksi salinan leksikal lintas dokumen pada repositori kampus modern "
        "menggunakan indeks terbalik deterministik berkinerja tinggi di Indonesia."
    )
    # Same-author revisions must NOT be flagged as peer collusion
    same_author_pairs = compute_peer_collusion_pairs(
        [
            PeerSubmissionDoc("s1", "Draft 1", "Raka", shared_body, user_id="u-raka"),
            PeerSubmissionDoc("s2", "Draft 2", "Raka", shared_body, user_id="u-raka"),
        ],
        min_similarity_pct=15,
    )
    assert same_author_pairs == []

    # 26 distinct students copying the same text MUST still be detected (no >25 blind spot)
    cohort_26 = [
        PeerSubmissionDoc(
            f"sub-{i}", f"Tugas {i}", f"Mahasiswa {i}", shared_body, user_id=f"u-{i}"
        )
        for i in range(26)
    ]
    mass_pairs = compute_peer_collusion_pairs(cohort_26, min_similarity_pct=15)
    assert len(mass_pairs) > 0


def test_tca_webhook_non_ascii_signature_replay_and_type_guards() -> None:
    payload = b'{"event_type":"SIMILARITY_COMPLETE","submission_id":"sub-1","status":"COMPLETE"}'
    # Non-ASCII header MUST return False cleanly instead of raising TypeError
    assert verify_tca_signature(payload, "sha256=\u00e9" + ("a" * 63), "secret-key") is False
    assert verify_tca_signature(payload, "a" * 64, "   ") is False

    # Stale timestamp fails anti-replay guard
    old_ts = (datetime.now(UTC) - timedelta(minutes=15)).isoformat()
    stale_payload = json.dumps(
        {
            "event_type": "SIMILARITY_COMPLETE",
            "submission_id": "sub-1",
            "timestamp": old_ts,
        }
    ).encode()
    with pytest.raises(ValueError, match="kedaluwarsa"):
        parse_tca_webhook_event(stale_payload)

    # Non-string submission_id / list coercion rejected
    bad_type = json.dumps(
        {"event_type": "SIMILARITY_COMPLETE", "submission_id": ["bad"]}
    ).encode()
    with pytest.raises(ValueError, match="string"):
        parse_tca_webhook_event(bad_type)


def test_health_no_env_leak_ready_db_probe_and_cidr_trusted_proxy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1,::1,172.16.0.0/12")
    assert _is_trusted_proxy("172.18.0.5") is True
    assert _is_trusted_proxy("203.0.113.9") is False

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'health.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads", seed_demo=False)
    with TestClient(app) as client:
        h = client.get("/v1/health")
        assert h.status_code == 200
        assert "env" not in h.json()

        r = client.get("/v1/ready")
        assert r.status_code == 200
        assert r.json() == {"status": "ready", "database": "ok"}

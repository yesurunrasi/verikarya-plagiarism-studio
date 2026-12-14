"""End-to-end API workflow tests: upload, filters, exclusions, exports, corpus, collusion."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from pypdf import PdfReader

from verikarya_api.core.config import settings
from verikarya_api.main import create_app


def _make_sample_docx_bytes(text: str) -> bytes:
    doc = DocxDocument()
    for para in text.split("\n\n"):
        doc.add_paragraph(para)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_full_end_to_end_turnitin_workflow(tmp_path: Path) -> None:
    old_live = settings.enable_live_external_apis
    settings.enable_live_external_apis = False
    try:
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'e2e.db').as_posix()}"
        app = create_app(
            database_url=db_url,
            storage_dir=tmp_path / "uploads",
            rate_limit_requests=200,
            seed_demo=True,
        )

        with TestClient(app) as client:
            # 1. Authenticate as instructor
            auth_res = client.post("/v1/auth/demo-session?role=instructor")
            assert auth_res.status_code == 200
            headers = {"Authorization": f"Bearer {auth_res.json()['access_token']}"}

            # 2. Seeded submissions exist with real computed scores & homoglyph flag
            subs = client.get("/v1/submissions", headers=headers).json()
            assert len(subs) == 2
            skripsi = next(s for s in subs if "Skripsi" in s["filename"])
            report_id = skripsi["report_id"]

            report = client.get(f"/v1/reports/{report_id}", headers=headers).json()
            assert report["similarity_index_pct"] > 0
            assert len(report["forensic_flags"]) >= 1
            assert report["forensic_flags"][0]["flag_type"] == "HOMOGLYPH"
            assert len(report["ranked_sources"]) >= 3
            assert len(report["citations"]) == 4

            # 2b. SSE events endpoint returns text/event-stream snapshot
            sse_res = client.get(
                f"/v1/submissions/{skripsi['submission_id']}/events", headers=headers
            )
            assert sse_res.status_code == 200
            assert "text/event-stream" in sse_res.headers["content-type"]
            assert "event: status" in sse_res.text
            assert skripsi["submission_id"] in sse_res.text

            # 2c. Dedicated GET /v1/reports/{report_id}/citations endpoint
            cites_res = client.get(
                f"/v1/reports/{report_id}/citations", headers=headers
            )
            assert cites_res.status_code == 200
            assert len(cites_res.json()) == 4

            # 2d. Seeded student (Raka Pratama) sees own submission
            stu_auth = client.post("/v1/auth/demo-session?role=student")
            assert stu_auth.status_code == 200
            stu_headers = {
                "Authorization": f"Bearer {stu_auth.json()['access_token']}"
            }
            stu_subs = client.get("/v1/submissions", headers=stu_headers).json()
            assert len(stu_subs) == 1
            assert "Skripsi" in stu_subs[0]["filename"]

            # 3. Real-time Filter PATCH reduces score cleanly
            base_score = report["similarity_index_pct"]
            filtered = client.patch(
                f"/v1/reports/{report_id}/filters",
                headers=headers,
                json={"exclude_quotes": True, "exclude_bibliography": True},
            ).json()
            assert filtered["similarity_index_pct"] < base_score

            # 4. Exclude top source with audit reason -> score drops -> Restore!
            top_src_id = filtered["ranked_sources"][0]["corpus_id"]
            excluded = client.post(
                f"/v1/reports/{report_id}/sources/{top_src_id}/exclude",
                headers=headers,
                json={
                    "reason": (
                        "Preprint resmi milik penulis sendiri di repositori kampus."
                    )
                },
            ).json()
            assert top_src_id in excluded["excluded_source_ids"]
            assert excluded["similarity_index_pct"] < filtered["similarity_index_pct"]
            assert len(excluded["audit_logs"]) == 1

            restored = client.delete(
                f"/v1/reports/{report_id}/sources/{top_src_id}/exclude",
                headers=headers,
            ).json()
            assert top_src_id not in restored["excluded_source_ids"]
            assert (
                restored["similarity_index_pct"] == filtered["similarity_index_pct"]
            )

            # 5. Export 1:1 Turnitin Current View Originality Report PDF
            pdf_res = client.get(
                f"/v1/reports/{report_id}/export/pdf", headers=headers
            )
            assert pdf_res.status_code == 200
            assert pdf_res.headers["content-type"] == "application/pdf"
            assert pdf_res.content.startswith(b"%PDF-")
            reader = PdfReader(io.BytesIO(pdf_res.content))
            full_pdf_txt = "\n".join(p.extract_text() or "" for p in reader.pages)
            assert "Overall Similarity" in full_pdf_txt
            assert "Top Sources" in full_pdf_txt
            assert "trn:oid:::3618:" in full_pdf_txt
            assert "Exclude quotes" in full_pdf_txt

            # 6. Export 1:1 Turnitin Digital Receipt PDF
            rcpt_res = client.get(
                f"/v1/reports/{report_id}/export/receipt", headers=headers
            )
            assert rcpt_res.status_code == 200
            assert rcpt_res.content.startswith(b"%PDF-")

            # 7. Public QR Certificate Verification (unauthenticated!)
            pub_res = client.get(f"/v1/verify/{report['receipt_code']}")
            assert pub_res.status_code == 200
            assert pub_res.json()["valid"] is True
            assert pub_res.json()["sha256_hash"] == report["sha256_hash"]

            # 8. Upload real DOCX with INSTITUTION_ONLY -> triggers STUDENT_PAPER
            docx_text = (
                "Abstrak\n"
                "Pengembangan arsitektur pemrosesan paralel untuk klasifikasi "
                "dokumen hukum berbahasa Indonesia menggunakan graf pengetahuan "
                "terdistribusi dan evaluasi akurasi berjenjang pada sistem "
                "perguruan tinggi negeri."
            )
            docx_bytes = _make_sample_docx_bytes(docx_text)
            mime_docx = (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
            up1 = client.post(
                "/v1/submissions",
                headers=headers,
                files={"file": ("Naskah_Institusi_A.docx", docx_bytes, mime_docx)},
                data={
                    "deposit_policy": "INSTITUTION_ONLY",
                    "faculty": "Fakultas Hukum",
                },
            )
            assert up1.status_code == 201
            sub1_id = up1.json()["submission_id"]

            # Download original DOCX file (Turnitin Option 3)
            dl_orig = client.get(
                f"/v1/submissions/{sub1_id}/download", headers=headers
            )
            assert dl_orig.status_code == 200
            assert dl_orig.content == docx_bytes

            # Submit matching text -> MUST trigger STUDENT_PAPER match!
            up2 = client.post(
                "/v1/submissions/text",
                headers=headers,
                json={
                    "title": "Uji Deteksi Student Paper",
                    "filename": "Uji_Student_Paper.txt",
                    "text_content": (
                        docx_text
                        + " Kalimat tambahan baru untuk pengujian rasio kemiripan."
                    ),
                    "deposit_policy": "NO_REPOSITORY",
                },
            )
            assert up2.status_code == 201
            assert up2.json()["student_papers_pct"] > 50

            # 9. UU PDP Permanent Deletion removes submission & indexed corpus
            del_res = client.delete(
                f"/v1/submissions/{sub1_id}", headers=headers
            )
            assert del_res.status_code == 200
            dl_after = client.get(
                f"/v1/submissions/{sub1_id}/download", headers=headers
            )
            assert dl_after.status_code == 404
    finally:
        settings.enable_live_external_apis = old_live


def test_v2_turnitin_parity_endpoints_corpus_collusion_and_rescan(
    tmp_path: Path,
) -> None:
    old_live = settings.enable_live_external_apis
    settings.enable_live_external_apis = False
    try:
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'v2_e2e.db').as_posix()}"
        app = create_app(
            database_url=db_url,
            storage_dir=tmp_path / "uploads_v2",
            rate_limit_requests=250,
            seed_demo=True,
        )

        with TestClient(app) as client:
            auth_res = client.post("/v1/auth/demo-session?role=instructor")
            assert auth_res.status_code == 200
            headers = {"Authorization": f"Bearer {auth_res.json()['access_token']}"}

            # 1. Upload .md manuscript & verify v2 FullReportResponse fields
            md_body = (
                "Abstrak\n"
                "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
                "mampu mendeteksi salinan leksikal lintas dokumen secara deterministik "
                "dengan kompleksitas komputasi yang tetap terjaga pada skala repositori "
                "kampus.\n\n"
                "Bab I Pendahuluan\n"
                "Evaluasi integritas akademik sangat penting pada publikasi kampus "
                "(Santoso, 2024; Kemenristek, 2023).\n\n"
                "Daftar Pustaka\n"
                "Santoso, B. (2024). Pedoman Integritas Akademik Nasional.\n"
                "Kurniawan, D. (2026). Zero-Shot Semantic Plagiarism Graph.\n"
            )
            up_md = client.post(
                "/v1/submissions",
                headers=headers,
                files={
                    "file": (
                        "Naskah_Uji.md",
                        md_body.encode("utf-8"),
                        "text/markdown",
                    )
                },
                data={"deposit_policy": "NO_REPOSITORY", "faculty": "Ilmu Komputer"},
            )
            assert up_md.status_code == 201
            rep = up_md.json()
            report_id = rep["report_id"]
            sub_id = rep["submission_id"]
            assert isinstance(rep["all_sources"], list)
            assert rep["tenant_threshold_pct"] == 20.0
            assert rep["max_exclude_small_match_words"] == 40
            assert "citation_consistency" in rep
            cc = rep["citation_consistency"]
            assert any("Kemenristek" in m for m in cc["missing_in_bibliography"])
            assert any("Kurniawan" in u for u in cc["uncited_in_body"])

            # 2. 4-stage SSE events stream
            sse = client.get(f"/v1/submissions/{sub_id}/events", headers=headers)
            assert sse.status_code == 200
            assert sse.text.count("event: stage") == 4
            assert "event: status" in sse.text

            # 3. Single-span exclude, restore, and restore-all
            assert len(rep["active_spans"]) >= 1
            span_id = rep["active_spans"][0]["span_id"]
            ex_sp = client.post(
                f"/v1/reports/{report_id}/spans/{span_id}/exclude",
                headers=headers,
                json={"reason": "Kutipan metodologi umum program studi."},
            )
            assert ex_sp.status_code == 200
            assert span_id in ex_sp.json()["excluded_span_ids"]
            assert any(
                log["action_type"] == "EXCLUDE_SPAN"
                for log in ex_sp.json()["audit_logs"]
            )

            rest_sp = client.delete(
                f"/v1/reports/{report_id}/spans/{span_id}/exclude",
                headers=headers,
            )
            assert rest_sp.status_code == 200
            assert span_id not in rest_sp.json()["excluded_span_ids"]

            # Exclude both source and span, then restore-all
            src_id = rep["ranked_sources"][0]["corpus_id"]
            client.post(
                f"/v1/reports/{report_id}/sources/{src_id}/exclude",
                headers=headers,
                json={"reason": "Preprint milik penulis untuk uji restore all."},
            )
            client.post(
                f"/v1/reports/{report_id}/spans/{span_id}/exclude",
                headers=headers,
                json={"reason": "Blok metode standar untuk uji restore all."},
            )
            rest_all = client.post(
                f"/v1/reports/{report_id}/exclusions/restore-all",
                headers=headers,
            )
            assert rest_all.status_code == 200
            assert rest_all.json()["excluded_source_ids"] == []
            assert rest_all.json()["excluded_span_ids"] == []
            assert any(
                log["action_type"] == "RESTORE_ALL"
                for log in rest_all.json()["audit_logs"]
            )

            # 4. Exclude abstract & exclude_small_match_pct filter PATCH
            f_res = client.patch(
                f"/v1/reports/{report_id}/filters",
                headers=headers,
                json={"exclude_abstract": True, "exclude_small_match_pct": 5},
            )
            assert f_res.status_code == 200
            assert f_res.json()["filters"]["exclude_abstract"] is True
            assert f_res.json()["filters"]["exclude_small_match_pct"] == 5

            # 5. TCA v1 compatible JSON report contract
            tca_res = client.get(
                f"/v1/reports/{report_id}/tca-format", headers=headers
            )
            assert tca_res.status_code == 200
            tca_data = tca_res.json()
            assert "overall_match_percentage" in tca_data
            assert "internet_match_percentage" in tca_data
            assert "publication_match_percentage" in tca_data
            assert "submitted_works_match_percentage" in tca_data
            assert "top_source_largest_matched_word_count" in tca_data
            assert isinstance(tca_data["top_matches"], list)

            # 6. POST /v1/reports/{id}/rescan
            rescan = client.post(
                f"/v1/reports/{report_id}/rescan", headers=headers
            )
            assert rescan.status_code == 200
            assert any(
                log["action_type"] == "RESCAN_REPORT"
                for log in rescan.json()["audit_logs"]
            )

            # 7. Institutional Corpus CRUD (tenant-scoped; global delete blocked -> 404)
            list_c = client.get("/v1/corpus", headers=headers)
            assert list_c.status_code == 200
            global_doc = next(d for d in list_c.json() if d["is_global"] is True)
            assert (
                client.delete(
                    f"/v1/corpus/{global_doc['corpus_id']}", headers=headers
                ).status_code
                == 404
            )

            created_c = client.post(
                "/v1/corpus",
                headers=headers,
                json={
                    "title": "Pedoman Penulisan Skripsi Prodi Informatika 2026",
                    "domain": "repository.univ-nusantara.ac.id",
                    "source_category": "STUDENT_PAPER",
                    "full_text": (
                        "Pedoman resmi penulisan tugas akhir mahasiswa mencakup "
                        "sistematika bab pendahuluan tinjauan pustaka metodologi "
                        "hasil pembahasan dan daftar pustaka sesuai standar kampus."
                    ),
                },
            )
            assert created_c.status_code == 201
            cid = created_c.json()["corpus_id"]
            assert created_c.json()["is_global"] is False

            del_c = client.delete(f"/v1/corpus/{cid}", headers=headers)
            assert del_c.status_code == 200

            # 8. Peer Collusion Matrix across 2 submissions sharing body prose
            shared_para = (
                "Bab I Pendahuluan\n"
                "Arsitektur deteksi anomali transaksi akademik berbasis graf "
                "relasional memungkinkan inspeksi cepat terhadap kolusi antar "
                "naskah mahasiswa pada satu angkatan yang sama secara objektif "
                "tanpa memperhitungkan kecocokan daftar pustaka."
            )
            for idx in (1, 2):
                r_sub = client.post(
                    "/v1/submissions/text",
                    headers=headers,
                    json={
                        "title": f"Naskah Kolusi {idx}",
                        "filename": f"Kolusi_{idx}.txt",
                        "author_name": f"Mahasiswa {idx}",
                        "text_content": shared_para + f" Variasi kalimat ke-{idx}.",
                        "deposit_policy": "NO_REPOSITORY",
                    },
                )
                assert r_sub.status_code == 201

            col_res = client.get(
                "/v1/submissions/collusion?min_similarity_pct=15", headers=headers
            )
            assert col_res.status_code == 200
            pairs = col_res.json()
            assert len(pairs) >= 1
            assert pairs[0]["shared_fingerprints"] >= 3
            assert pairs[0]["similarity_pct"] >= 15
    finally:
        settings.enable_live_external_apis = old_live

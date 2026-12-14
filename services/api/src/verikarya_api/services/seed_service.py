"""Idempotent startup seeder: institutional tenants, corpora & baselines."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthenticatedUser, hash_password
from ..infrastructure.database import (
    apply_rls_auth_lookup_context,
    apply_rls_tenant_context,
)
from ..infrastructure.models import Submission, Tenant, User
from ..infrastructure.storage import SubmissionFileStore
from ..repositories.corpus_repo import index_corpus_document
from .scan_service import execute_full_scan

DEMO_TENANT_ID = "11111111-1111-4111-8111-111111111111"
SECOND_TENANT_ID = "22222222-2222-4222-8222-222222222222"
DEMO_INSTRUCTOR_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
DEMO_STUDENT_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

# Realistic Indonesian academic manuscript containing homoglyph U+0430 in
# 'metodologi', direct quotes, uncited matches, bibliography, and 4 DOIs.
SAMPLE_SKRIPSI_TEXT = (
    "Abstrak\n"
    "Peningkatan publikasi tugas akhir di perguruan tinggi menuntut sistem "
    "pemeriksaan orisinalitas yang transparan dan akurat. "
    "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
    "mampu mendeteksi salinan leksikal lintas dokumen secara deterministik "
    "dengan kompleksitas komputasi yang tetap terjaga pada skala repositori "
    "kampus. Penelitian ini menggabungkan indeks sidik jari lokal dengan "
    "representasi semantik untuk menangkap parafrase tingkat lanjut.\n\n"
    "Bab I. Pendahuluan\n"
    "Pemeriksaan kemiripan konvensional sering menghasilkan positif palsu "
    "ketika kutipan langsung dan daftar pustaka tidak dipisahkan secara "
    "struktural. "
    '"Integritas akademik tidak diukur semata dari angka persentase agregat, '
    "melainkan dari ketepatan atribusi sumber dan transparansi kutipan dalam "
    'argumen ilmiah" (Santoso & Wibowo, 2024). '
    "Oleh sebab itu, antarmuka audit harus memungkinkan dosen pembimbing "
    "memfilter kutipan secara langsung tanpa pemindaian ulang.\n\n"
    "Pada praktiknya, banyak mahasiswa mengunggah draf bab awal ke layanan "
    "pemeriksa daring tanpa memahami kebijakan penyimpanan repositori. "
    "Ketika naskah draf terlanjur masuk ke basis data repositori standar, "
    "pemeriksaan revisi final akan memicu swa-plagiarisme hingga sembilan "
    "puluh persen terhadap dokumen milik penulis sendiri "
    "(Kemenristek, 2023).\n\n"
    "Bab II. Tinjauan Pustaka\n"
    "Dalam perancangan metodologi\u0430 pencocokan berlapis, sistem "
    "memisahkan tahap normalisasi teks dari tahap penilaian kemiripan. "
    "Penghitungan skor akhir wajib menerapkan penyatuan interval karakter "
    "agar fragmen kalimat yang cocok dengan lebih dari satu sumber tidak "
    "terhitung ganda. Strategi ini menjamin keterulangan hasil audit "
    "akademik secara objektif.\n\n"
    "Selain pembandingan leksikal, pencocokan semantik memakai model "
    "transformer multibahasa. "
    '"Representasi vektor kalimat BGE-M3 mempertahankan kesamaan makna '
    'lintas parafrase bahasa Indonesia dan Inggris secara stabil." '
    "Pengujian awal memperlihatkan penurunan kesalahan klasifikasi pada "
    "paragraf tinjauan literatur.\n\n"
    "Daftar Pustaka\n"
    "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). Winnowing: Local "
    "Algorithms for Document Fingerprinting. Proceedings of the 2003 ACM "
    "SIGMOD International Conference on Management of Data, 76-85. "
    "DOI: 10.1145/872757.872770\n"
    "Santoso, B., & Wibowo, A. (2025). Pedoman Evaluasi Integritas Akademik "
    "Jurnal SINTA. Jurnal Pendidikan Tinggi Indonesia. "
    "DOI: 10.21009/jpti.2024.0812\n"
    "Kurniawan, D., & Pratama, F. (2026). Zero-Shot Semantic Plagiarism "
    "Graph for Nusantara Manuscripts. IEEE Access. "
    "DOI: 10.1109/ACCESS.2026.9948120\n"
    "Chen, J., Xiao, S., Zhang, P., Luo, K., Lian, D., & Liu, Z. (2024). "
    "BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity "
    "Text Embeddings. arXiv. DOI: 10.48550/arXiv.2402.03216\n"
)

SAMPLE_JOURNAL_TEXT = (
    "Abstrak\n"
    "Penerapan model bahasa berukuran besar pada server kampus dengan "
    "keterbatasan akselerator grafis membutuhkan teknik kompresi yang "
    "terukur dan hemat daya. "
    '"Kuantisasi pasca-pelatihan dinamis 8-bit mampu memangkas jejak memori '
    "hingga 68 persen dengan penurunan F1-score di bawah nol koma tujuh "
    'poin pada korpus bahasa Indonesia" (Wijaya et al., 2024). '
    "Studi ini mengevaluasi kelayakan inferensi kuantisasi pada "
    "infrastruktur universitas negeri.\n\n"
    "Hasil dan Pembahasan\n"
    "Pengujian latensi dilakukan terhadap dua belas ribu abstrak jurnal "
    "terakreditasi nasional SINTA 1 sampai SINTA 3 dengan skenario beban "
    "konkuren. Penggunaan runtime ONNX dengan akselerasi AVX-512 "
    "menghasilkan throughput tiga kali lebih tinggi dibandingkan inferensi "
    "PyTorch standar pada perangkat keras CPU kampus (Prasetyo, 2023). "
    "Temuan empiris ini membuktikan bahwa institusi pendidikan tinggi dapat "
    "mengoperasikan layanan klasifikasi teks ilmiah tanpa biaya klaster "
    "akselerator khusus.\n\n"
    "Daftar Pustaka\n"
    "Wijaya, H., & Lestari, P. (2024). Dynamic Post-Training Quantization "
    "Benchmarks on Indonesian Transformer Models. ACL Anthology. "
    "DOI: 10.18653/v1/2024.sealp-1.14\n"
    "Prasetyo, E. (2023). Optimasi Inferensi ONNX Runtime AVX-512 pada "
    "Infrastruktur Akademik. Jurnal ICT ITB. "
    "DOI: 10.5614/itbj.ict.res.appl.2023.17.2\n"
)


async def seed_initial_workspace(
    session: AsyncSession, file_store: SubmissionFileStore
) -> None:
    """Seed tenants, reference corpus, and 2 real scanned manuscripts once."""
    await apply_rls_auth_lookup_context(session, mode="seed")
    await apply_rls_tenant_context(session, DEMO_TENANT_ID)

    existing_tenant = (
        await session.execute(
            select(Tenant).where(
                or_(Tenant.id == DEMO_TENANT_ID, Tenant.slug == "univ-nusantara")
            )
        )
    ).scalars().first()
    active_tenant_id = existing_tenant.id if existing_tenant else DEMO_TENANT_ID
    if existing_tenant is None:
        session.add(
            Tenant(
                id=DEMO_TENANT_ID,
                slug="univ-nusantara",
                name="Universitas Nusantara",
                default_similarity_threshold=20.0,
            )
        )
    second_tenant = (
        await session.execute(
            select(Tenant).where(
                or_(Tenant.id == SECOND_TENANT_ID, Tenant.slug == "univ-merdeka")
            )
        )
    ).scalars().first()
    if second_tenant is None:
        session.add(
            Tenant(
                id=SECOND_TENANT_ID,
                slug="univ-merdeka",
                name="Universitas Merdeka",
                default_similarity_threshold=25.0,
            )
        )
    await session.flush()
    await apply_rls_tenant_context(session, active_tenant_id)

    existing_user = (
        await session.execute(
            select(User).where(
                or_(
                    User.id == DEMO_INSTRUCTOR_ID,
                    User.email == "dosen@univ-nusantara.ac.id",
                )
            )
        )
    ).scalars().first()
    if existing_user is None:
        session.add_all(
            [
                User(
                    id=DEMO_INSTRUCTOR_ID,
                    tenant_id=active_tenant_id,
                    email="dosen@univ-nusantara.ac.id",
                    full_name="Dr. Hendra Wijaya, M.Kom.",
                    role="instructor",
                    password_hash=hash_password("VeriKaryaDosen2026!"),
                ),
                User(
                    id=DEMO_STUDENT_ID,
                    tenant_id=active_tenant_id,
                    email="raka@univ-nusantara.ac.id",
                    full_name="Raka Pratama (NIM 2206019482)",
                    role="student",
                    password_hash=hash_password("VeriKaryaMhs2026!"),
                ),
            ]
        )
        await session.flush()

    # Reference Corpus across all 3 Turnitin Categories
    corpus_seeds = [
        (
            None,
            "PUBLICATION",
            "Hybrid Winnowing and Transformer Retrieval for Plagiarism Audit",
            "ieeexplore.ieee.org/document/10492184",
            "https://ieeexplore.ieee.org/document/10492184",
            (
                "Pendekatan berbasis k-gram dan algoritma Winnowing secara "
                "konsisten mampu mendeteksi salinan leksikal lintas dokumen "
                "secara deterministik dengan kompleksitas komputasi yang tetap "
                "terjaga pada skala repositori kampus. Penghitungan skor akhir "
                "wajib menerapkan penyatuan interval karakter agar fragmen "
                "kalimat yang cocok dengan lebih dari satu sumber tidak "
                "terhitung ganda."
            ),
        ),
        (
            None,
            "PUBLICATION",
            "Pedoman Evaluasi Integritas Akademik dan Atribusi Kutipan SINTA",
            "jurnal.dikti.kemdikbud.go.id/sinta/2024",
            "https://sinta.kemdikbud.go.id",
            (
                "Integritas akademik tidak diukur semata dari angka persentase "
                "agregat, melainkan dari ketepatan atribusi sumber dan "
                "transparansi kutipan dalam argumen ilmiah. Evaluasi publikasi "
                "ilmiah Indonesia menekankan kejelasan sumber rujukan."
            ),
        ),
        (
            active_tenant_id,
            "STUDENT_PAPER",
            "Submitted to Universitas Nusantara (Repositori Tugas Akhir 2023)",
            "Submitted to Universitas Nusantara",
            None,
            (
                "Ketika naskah draf terlanjur masuk ke basis data repositori "
                "standar, pemeriksaan revisi final akan memicu swa-plagiarisme "
                "hingga sembilan puluh persen terhadap dokumen milik penulis "
                "sendiri."
            ),
        ),
        (
            None,
            "INTERNET",
            "Multilingual Dense Embeddings for Cross-Lingual Paraphrase",
            "arxiv.org/abs/2402.03216",
            "https://arxiv.org/abs/2402.03216",
            (
                "Representasi vektor kalimat BGE-M3 mempertahankan kesamaan "
                "makna lintas parafrase bahasa Indonesia dan Inggris secara "
                "stabil. Model embedding multibahasa memudahkan deteksi "
                "kemiripan lintas dokumen akademik."
            ),
        ),
        (
            None,
            "INTERNET",
            "ACM SIGMOD 2003: Winnowing Local Algorithms for Fingerprinting",
            "dl.acm.org/doi/10.1145/872757.872770",
            "https://dl.acm.org/doi/10.1145/872757.872770",
            (
                "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). "
                "Winnowing: Local Algorithms for Document Fingerprinting. "
                "Proceedings of the 2003 ACM SIGMOD International Conference "
                "on Management of Data, 76-85."
            ),
        ),
        (
            None,
            "PUBLICATION",
            "Dynamic Post-Training Quantization on Indonesian Transformers",
            "aclanthology.org/2024.sealp-1.14",
            "https://aclanthology.org/2024.sealp-1.14",
            (
                "Kuantisasi pasca-pelatihan dinamis 8-bit mampu memangkas "
                "jejak memori hingga 68 persen dengan penurunan F1-score di "
                "bawah nol koma tujuh poin pada korpus bahasa Indonesia."
            ),
        ),
        (
            None,
            "INTERNET",
            "Optimasi Inferensi ONNX Runtime AVX-512 pada Infrastruktur Kampus",
            "jurnal.itb.ac.id/jict/article/2023",
            "https://jurnal.itb.ac.id",
            (
                "Penggunaan runtime ONNX dengan akselerasi AVX-512 menghasilkan "
                "throughput tiga kali lebih tinggi dibandingkan inferensi "
                "PyTorch standar pada perangkat keras CPU kampus."
            ),
        ),
    ]

    for tid, cat, title, domain, url, full_text in corpus_seeds:
        await index_corpus_document(
            session,
            tenant_id=tid,
            source_category=cat,  # type: ignore[arg-type]
            title=title,
            domain=domain,
            source_url=url,
            full_text=full_text,
        )

    await session.commit()
    await apply_rls_tenant_context(session, active_tenant_id)

    existing_sub = (
        await session.execute(select(Submission.id).limit(1))
    ).scalars().first()
    if existing_sub is None:
        demo_student = AuthenticatedUser(
            user_id=DEMO_STUDENT_ID,
            tenant_id=active_tenant_id,
            email="raka@univ-nusantara.ac.id",
            full_name="Raka Pratama (NIM 2206019482)",
            role="student",
        )
        demo_instructor = AuthenticatedUser(
            user_id=DEMO_INSTRUCTOR_ID,
            tenant_id=active_tenant_id,
            email="dosen@univ-nusantara.ac.id",
            full_name="Dr. Hendra Wijaya, M.Kom.",
            role="instructor",
        )
        await execute_full_scan(
            session,
            file_store,
            demo_student,
            title=(
                "Implementasi Arsitektur Hibrida Winnowing dan IndoBERT untuk "
                "Deteksi Kemiripan Teks Karya Ilmiah Berbahasa Indonesia"
            ),
            author_name="Raka Pratama (NIM 2206019482)",
            faculty="Fakultas Ilmu Komputer, Universitas Nusantara",
            original_filename="Skripsi_Bab1-2_Final.txt",
            mime_type="text/plain",
            raw_bytes=SAMPLE_SKRIPSI_TEXT.encode("utf-8"),
            extracted_text=SAMPLE_SKRIPSI_TEXT,
            page_count=4,
            deposit_policy="NO_REPOSITORY",
            enable_live_external=False,
        )
        await execute_full_scan(
            session,
            file_store,
            demo_instructor,
            title=(
                "Evaluasi Efisiensi Kuantisasi Int8 IndoBERT untuk Klasifikasi "
                "Abstrak Publikasi Ilmiah Indonesia"
            ),
            author_name="Nadia Kusuma, M.T.",
            faculty="Jurnal Rekayasa Sistem & Teknologi Informasi (SINTA 2)",
            original_filename="Artikel_SINTA2_BERT.txt",
            mime_type="text/plain",
            raw_bytes=SAMPLE_JOURNAL_TEXT.encode("utf-8"),
            extracted_text=SAMPLE_JOURNAL_TEXT,
            page_count=2,
            deposit_policy="NO_REPOSITORY",
            enable_live_external=False,
        )

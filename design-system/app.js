/* ==========================================================================
   VeriKarya v2.0 Archival Proofing Studio Controller
   Real Interval-Union scoring, Turnitin 2026 Match Groups, In-Context Popover,
   Minimap Heat-Rail, Live-Scan Simulator, Command Palette, and UU PDP Hold-Delete.
   ========================================================================== */

(function () {
  "use strict";

  /* ------------------------------------------------------------------------
     1. Authentic Multi-Document Academic Dataset
     ------------------------------------------------------------------------ */
  const MATCH_GROUPS = {
    not_cited: {
      id: "not_cited",
      label: "Tanpa Sitasi & Kutipan",
      desc: "Teks identik tanpa tanda kutip dan tanpa rujukan sumber",
      colorVar: "var(--src-1-bar)"
    },
    missing_quotes: {
      id: "missing_quotes",
      label: "Tanpa Tanda Kutip",
      desc: "Sudah menyertakan sitasi namun kutipan langsung belum diapit tanda petik",
      colorVar: "var(--src-3-bar)"
    },
    missing_citation: {
      id: "missing_citation",
      label: "Tanpa Rujukan",
      desc: "Teks berada dalam tanda kutip namun belum mencantumkan sitasi sumber",
      colorVar: "var(--src-2-bar)"
    },
    cited_quoted: {
      id: "cited_quoted",
      label: "Tersitasi & Dikutip",
      desc: "Teks dikutip langsung dengan tanda petik dan rujukan lengkap",
      colorVar: "var(--src-4-bar)"
    }
  };

  const CORPUS_META = {
    pub: { id: "pub", label: "Publikasi", full: "Publikasi Ilmiah" },
    web: { id: "web", label: "Web", full: "Halaman Web" },
    repo: { id: "repo", label: "Repositori", full: "Repositori Kampus" }
  };

  function createInitialDocuments() {
    return [
      {
        id: "doc-skripsi",
        filename: "Skripsi_Bab1-2_Final.pdf",
        faculty: "Fakultas Ilmu Komputer, Universitas Nusantara",
        hash: "SHA-256 9f8a4c21...d8b2",
        totalWords: 1240,
        title: "Implementasi Arsitektur Hibrida Winnowing dan IndoBERT untuk Deteksi Kemiripan Teks Karya Ilmiah Berbahasa Indonesia",
        authors: "Raka Pratama (NIM 2206019482) · Pembimbing: Dr. Hendra Wijaya, M.Kom.",
        forensicFlag: {
          detected: true,
          word: "metodologi",
          sectionId: "sec-bab2",
          paragraphIndex: 2,
          badChar: "\u0430",
          badCode: "U+0430 (Cyrillic Small Letter A)",
          goodChar: "a",
          goodCode: "U+0061 (Latin Small Letter A)",
          note: "Ditemukan 1 substitusi glif aksara Kiril pada kata 'metodologi' di Bab II yang dapat mengganggu pencocokan indeks leksikal."
        },
        sections: [
          {
            id: "sec-abstrak",
            title: "Abstrak",
            paragraphs: [
              {
                id: "p1",
                parts: [
                  { text: "Peningkatan publikasi tugas akhir di perguruan tinggi menuntut sistem pemeriksaan orisinalitas yang transparan dan akurat. " },
                  {
                    matchId: "m1",
                    sourceId: "s1",
                    words: 84,
                    group: "not_cited",
                    isQuote: false,
                    isBib: false,
                    isShortRef: false,
                    text: "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mampu mendeteksi salinan leksikal lintas dokumen secara deterministik dengan kompleksitas komputasi yang tetap terjaga pada skala repositori kampus."
                  },
                  { text: " Penelitian ini menggabungkan indeks sidik jari lokal dengan representasi semantik dense retrieval untuk menangkap parafrase tingkat lanjut." }
                ]
              }
            ]
          },
          {
            id: "sec-bab1",
            title: "Bab I. Pendahuluan",
            paragraphs: [
              {
                id: "p2",
                parts: [
                  { text: "Pemeriksaan kemiripan konvensional sering menghasilkan positif palsu ketika kutipan langsung dan daftar pustaka tidak dipisahkan secara struktural. " },
                  {
                    matchId: "m2",
                    sourceId: "s2",
                    words: 62,
                    group: "cited_quoted",
                    isQuote: true,
                    isBib: false,
                    isShortRef: false,
                    text: "\"Integritas akademik tidak diukur semata dari angka persentase agregat, melainkan dari ketepatan atribusi sumber dan transparansi kutipan dalam argumen ilmiah\" (Santoso & Wibowo, 2024)."
                  },
                  { text: " Oleh sebab itu, antarmuka audit harus memungkinkan dosen pembimbing memfilter kutipan secara langsung tanpa pemindaian ulang." }
                ]
              },
              {
                id: "p3",
                parts: [
                  { text: "Pada praktiknya, banyak mahasiswa mengunggah draf bab awal ke layanan pemeriksa daring tanpa memahami kebijakan penyimpanan repositori. " },
                  {
                    matchId: "m3",
                    sourceId: "s3",
                    words: 54,
                    group: "missing_quotes",
                    isQuote: false,
                    isBib: false,
                    isShortRef: false,
                    text: "Ketika naskah draf terlanjur masuk ke basis data repositori standar, pemeriksaan revisi final akan memicu swa-plagiarisme hingga sembilan puluh persen terhadap dokumen milik penulis sendiri (Kemenristek, 2023)."
                  }
                ]
              }
            ]
          },
          {
            id: "sec-bab2",
            title: "Bab II. Tinjauan Pustaka",
            paragraphs: [
              {
                id: "p4",
                parts: [
                  { text: "Dalam perancangan ", forensicWord: "metodologi", afterForensic: " pencocokan berlapis, sistem memisahkan tahap normalisasi teks dari tahap penilaian kemiripan. " },
                  {
                    matchId: "m4",
                    sourceId: "s1",
                    words: 48,
                    group: "not_cited",
                    isQuote: false,
                    isBib: false,
                    isShortRef: false,
                    text: "Penghitungan skor akhir wajib menerapkan penyatuan interval karakter (Interval-Union) agar fragmen kalimat yang cocok dengan lebih dari satu sumber tidak terhitung ganda."
                  },
                  { text: " Strategi ini menjamin keterulangan hasil audit." }
                ]
              },
              {
                id: "p5",
                parts: [
                  { text: "Selain pembandingan leksikal, pencocokan semantik memakai model transformer multibahasa. " },
                  {
                    matchId: "m5",
                    sourceId: "s4",
                    words: 29,
                    group: "missing_citation",
                    isQuote: true,
                    isBib: false,
                    isShortRef: false,
                    text: "\"Representasi vektor kalimat BGE-M3 mempertahankan kesamaan makna lintas parafrase bahasa Indonesia dan Inggris secara stabil.\""
                  },
                  { text: " Pengujian awal memperlihatkan penurunan kesalahan klasifikasi pada paragraf tinjauan literatur. " },
                  {
                    matchId: "m6",
                    sourceId: "s5",
                    words: 7,
                    group: "not_cited",
                    isQuote: false,
                    isBib: false,
                    isShortRef: true,
                    text: "Sesuai pedoman penulisan karya ilmiah tahun 2024."
                  }
                ]
              }
            ]
          },
          {
            id: "sec-pustaka",
            title: "Daftar Pustaka",
            paragraphs: [
              {
                id: "p6",
                parts: [
                  {
                    matchId: "m7",
                    sourceId: "s5",
                    words: 36,
                    group: "cited_quoted",
                    isQuote: false,
                    isBib: true,
                    isShortRef: false,
                    text: "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). Winnowing: Local Algorithms for Document Fingerprinting. Proceedings of the 2003 ACM SIGMOD International Conference on Management of Data, 76-85."
                  }
                ]
              }
            ]
          }
        ],
        sources: [
          {
            id: "s1",
            rank: 1,
            color: "1",
            title: "Hybrid Winnowing and Transformer Retrieval for Indonesian Plagiarism Audit",
            domain: "ieeexplore.ieee.org/document/10492184",
            corpus: "pub",
            layer: "Verbatim L0",
            excerpt: "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mampu mendeteksi salinan leksikal lintas dokumen secara deterministik serta memakai penyatuan interval karakter (Interval-Union).",
            overlaps: [
              "repository.ui.ac.id · Tesis Ilmu Komputer 2024 (6% tumpang-tindih)",
              "journal.ugm.ac.id · IJCCS Vol. 18 No. 2 (4% tumpang-tindih)"
            ]
          },
          {
            id: "s2",
            rank: 2,
            color: "2",
            title: "Pedoman Evaluasi Integritas Akademik dan Atribusi Kutipan Jurnal SINTA",
            domain: "jurnal.dikti.kemdikbud.go.id/sinta/2024",
            corpus: "pub",
            layer: "Verbatim L0",
            excerpt: "Integritas akademik tidak diukur semata dari angka persentase agregat, melainkan dari ketepatan atribusi sumber dan transparansi kutipan dalam argumen ilmiah.",
            overlaps: ["garuda.kemdikbud.go.id · Prosiding Nasional 2024 (3% tumpang-tindih)"]
          },
          {
            id: "s3",
            rank: 3,
            color: "3",
            title: "Panduan Kebijakan Repositori Tugas Akhir & Pencegahan Self-Plagiarism",
            domain: "perpustakaan.univ-nusantara.ac.id/panduan-repo",
            corpus: "repo",
            layer: "Near-Verbatim L1",
            excerpt: "Apabila draf awal terindeks ke repositori standar institusi, pemeriksaan revisi final akan memicu swa-plagiarisme hingga 90 persen terhadap naskah penulis sendiri.",
            overlaps: []
          },
          {
            id: "s4",
            rank: 4,
            color: "4",
            title: "Multilingual Dense Embeddings Evaluation for Cross-Lingual Paraphrase Detection",
            domain: "arxiv.org/abs/2402.03216",
            corpus: "web",
            layer: "Parafrase L2",
            excerpt: "BGE-M3 dense sentence vectors preserve semantic equivalence across Indonesian and English scholarly paraphrases with consistent recall.",
            overlaps: ["huggingface.co/BAAI/bge-m3 · Model Card (2% tumpang-tindih)"]
          },
          {
            id: "s5",
            rank: 5,
            color: "5",
            title: "ACM SIGMOD 2003: Winnowing Local Algorithms for Document Fingerprinting",
            domain: "dl.acm.org/doi/10.1145/872757.872770",
            corpus: "web",
            layer: "Referensi L0",
            excerpt: "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). Winnowing: Local Algorithms for Document Fingerprinting. ACM SIGMOD, pp. 76-85.",
            overlaps: []
          }
        ],
        citations: [
          {
            id: "c1",
            ref: "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). Winnowing: Local Algorithms for Document Fingerprinting. ACM SIGMOD.",
            doi: "10.1145/872757.872770",
            status: "verified",
            statusLabel: "Terverifikasi",
            evidence: "Judul, penulis, dan tahun 2003 cocok 100% dengan metadata Crossref API."
          },
          {
            id: "c2",
            ref: "Santoso, B., & Wibowo, A. (2025). Pedoman Evaluasi Integritas Akademik Jurnal SINTA. Jurnal Pendidikan Tinggi Indonesia.",
            doi: "10.21009/jpti.2024.0812",
            status: "mismatch",
            statusLabel: "Anomali Tahun",
            evidence: "Tahun pada naskah tertulis 2025, sedangkan rekaman Crossref mencatat terbitan resmi tahun 2024."
          },
          {
            id: "c3",
            ref: "Kurniawan, D., & Pratama, F. (2026). Zero-Shot Semantic Plagiarism Graph for Nusantara Manuscripts. IEEE Access.",
            doi: "10.1109/ACCESS.2026.9948120",
            status: "not_found",
            statusLabel: "DOI Tidak Ditemukan",
            evidence: "HTTP 404 pada Crossref dan tidak ditemukan di indeks OpenAlex. Indikasi kuat sitasi halusinasi AI."
          },
          {
            id: "c4",
            ref: "Chen, J., Xiao, S., Zhang, P., Luo, K., Lian, D., & Liu, Z. (2024). BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings. arXiv.",
            doi: "10.48550/arXiv.2402.03216",
            status: "verified",
            statusLabel: "Terverifikasi",
            evidence: "Terkonfirmasi pada OpenAlex & arXiv dengan 6 penulis yang sesuai."
          }
        ]
      },
      {
        id: "doc-jurnal",
        filename: "Artikel_SINTA2_BERT.pdf",
        faculty: "Jurnal Rekayasa Sistem & Teknologi Informasi (SINTA 2)",
        hash: "SHA-256 4d21e908...a71c",
        totalWords: 980,
        title: "Evaluasi Efisiensi Kuantisasi Int8 IndoBERT untuk Klasifikasi Abstrak Publikasi Ilmiah Indonesia",
        authors: "Nadia Kusuma, M.T. · Dr. Arif Budiman, S.T., M.Sc.",
        forensicFlag: { detected: false },
        sections: [
          {
            id: "sec-j-abstrak",
            title: "Abstrak",
            paragraphs: [
              {
                id: "jp1",
                parts: [
                  { text: "Penerapan model bahasa berukuran besar pada server kampus dengan keterbatasan GPU membutuhkan teknik kompresi yang terukur. " },
                  {
                    matchId: "jm1",
                    sourceId: "js1",
                    words: 58,
                    group: "cited_quoted",
                    isQuote: true,
                    isBib: false,
                    isShortRef: false,
                    text: "\"Kuantisasi pasca-pelatihan dinamis 8-bit mampu memangkas jejak memori hingga 68 persen dengan penurunan F1-score di bawah 0,7 poin pada korpus bahasa Indonesia\" (Wijaya et al., 2024)."
                  }
                ]
              }
            ]
          },
          {
            id: "sec-j-hasil",
            title: "Hasil & Pembahasan",
            paragraphs: [
              {
                id: "jp2",
                parts: [
                  { text: "Pengujian latensi dilakukan terhadap 12.000 abstrak jurnal terakreditasi SINTA 1 sampai SINTA 3. " },
                  {
                    matchId: "jm2",
                    sourceId: "js2",
                    words: 49,
                    group: "missing_quotes",
                    isQuote: false,
                    isBib: false,
                    isShortRef: false,
                    text: "Penggunaan runtime ONNX dengan akselerasi AVX-512 menghasilkan throughput tiga kali lebih tinggi dibandingkan inferensi PyTorch standar pada perangkat keras CPU kampus (Prasetyo, 2023)."
                  },
                  { text: " Hasil ini menunjukkan kelayakan operasional tanpa biaya klaster GPU terdedikasi." }
                ]
              }
            ]
          }
        ],
        sources: [
          {
            id: "js1",
            rank: 1,
            color: "2",
            title: "Dynamic Post-Training Quantization Benchmarks on Indonesian Transformer Models",
            domain: "aclanthology.org/2024.sealp-1.14",
            corpus: "pub",
            layer: "Verbatim L0",
            excerpt: "Kuantisasi pasca-pelatihan dinamis 8-bit mampu memangkas jejak memori hingga 68 persen dengan penurunan F1-score di bawah 0,7 poin.",
            overlaps: []
          },
          {
            id: "js2",
            rank: 2,
            color: "4",
            title: "Optimasi Inferensi ONNX Runtime AVX-512 pada Infrastruktur Akademik",
            domain: "jurnal.itb.ac.id/jict/article/2023",
            corpus: "web",
            layer: "Near-Verbatim L1",
            excerpt: "ONNX Runtime dengan akselerasi AVX-512 menghasilkan throughput tiga kali lebih cepat dibanding PyTorch standar pada CPU server.",
            overlaps: []
          }
        ],
        citations: [
          {
            id: "jc1",
            ref: "Wijaya, H., & Lestari, P. (2024). Dynamic Post-Training Quantization Benchmarks on Indonesian Transformer Models. ACL Anthology.",
            doi: "10.18653/v1/2024.sealp-1.14",
            status: "verified",
            statusLabel: "Terverifikasi",
            evidence: "Terkonfirmasi penuh pada Crossref & ACL Anthology."
          },
          {
            id: "jc2",
            ref: "Prasetyo, E. (2023). Optimasi Inferensi ONNX Runtime AVX-512 pada Infrastruktur Akademik. Jurnal ICT ITB.",
            doi: "10.5614/itbj.ict.res.appl.2023.17.2",
            status: "verified",
            statusLabel: "Terverifikasi",
            evidence: "DOI aktif, judul dan tahun terbit 2023 terverifikasi."
          }
        ]
      }
    ];
  }

  /* ------------------------------------------------------------------------
     2. Reactive Application State
     ------------------------------------------------------------------------ */
  const state = {
    documents: createInitialDocuments(),
    activeDocId: "doc-skripsi",
    activeView: "report",
    previewState: "normal", // normal | worst | empty | loading | error
    inspectorTab: "groups", // groups | sources | flags
    activeGroupFilter: null,
    activeCorpusFilter: null,
    activeSourceId: null,
    activeMatchId: null,
    showOverlaps: false,
    railCollapsed: false,
    zoom: 100,
    policy: "NO_REPOSITORY",
    filters: {
      excludeQuotes: false,
      excludeBib: false,
      excludeSmallWords: 8,
      excludeShortRef: false
    },
    excludedSources: {}, // { docId: [ { sourceId, title, reason, timestamp } ] }
    citationFilter: "all",
    citationSearch: "",
    pendingExcludeSourceId: null
  };

  /* ------------------------------------------------------------------------
     3. DOM Element References
     ------------------------------------------------------------------------ */
  const $ = (id) => document.getElementById(id);

  const els = {
    topbarDocName: $("topbar-doc-name"),
    tabScorePill: $("tab-score-pill"),
    tabCitePill: $("tab-cite-pill"),
    topbarPolicyLabel: $("topbar-policy-label"),
    leftRail: $("left-rail"),
    railDocList: $("rail-doc-list"),
    railOutlineList: $("rail-outline-list"),
    canvasScroll: $("canvas-scroll"),
    paperSheet: $("paper-sheet"),
    minimapRail: $("minimap-rail"),
    inspectorPane: $("inspector-pane"),
    inspectorBody: $("inspector-body"),
    scoreReadout: $("score-readout"),
    scoreWords: $("score-words"),
    scoreVerdict: $("score-verdict"),
    bulletSegments: $("bullet-segments"),
    corpusLegend: $("corpus-legend"),
    flagIndicator: $("flag-indicator"),
    mobileFab: $("btn-mobile-inspector"),
    mobileFabLabel: $("mobile-fab-label"),
    drawerScrim: $("drawer-scrim"),
    previewBtn: $("btn-preview-menu"),
    previewMenu: $("preview-menu"),
    matchPopover: $("match-popover"),
    excludeDialog: $("exclude-dialog"),
    excludeForm: $("exclude-form"),
    excludeReason: $("exclude-reason"),
    excludeError: $("exclude-error"),
    excludeTargetName: $("exclude-target-name"),
    cmdDialog: $("cmd-dialog"),
    cmdInput: $("cmd-input"),
    cmdList: $("cmd-list"),
    toastRegion: $("toast-region"),
    citationTbody: $("citation-tbody"),
    citeSearch: $("cite-search"),
    pasteTitle: $("paste-title"),
    pasteTextarea: $("paste-textarea"),
    pasteWordCount: $("paste-word-count"),
    scanProgress: $("scan-progress"),
    dsSwatches: $("ds-swatches")
  };

  /* ------------------------------------------------------------------------
     4. Pure Scoring & Interval-Union Computation Helpers
     ------------------------------------------------------------------------ */
  function getActiveDoc() {
    return state.documents.find((d) => d.id === state.activeDocId) || state.documents[0];
  }

  function getDocExcludedList(docId) {
    return state.excludedSources[docId] || [];
  }

  function isSourceExcluded(docId, sourceId) {
    return getDocExcludedList(docId).some((item) => item.sourceId === sourceId);
  }

  function getAllMatches(doc) {
    const list = [];
    doc.sections.forEach((sec) => {
      sec.paragraphs.forEach((p) => {
        p.parts.forEach((part) => {
          if (part.matchId) {
            list.push({ ...part, sectionId: sec.id });
          }
        });
      });
    });
    return list;
  }

  function isMatchActive(doc, match) {
    if (isSourceExcluded(doc.id, match.sourceId)) return false;
    if (state.filters.excludeQuotes && match.isQuote) return false;
    if (state.filters.excludeBib && match.isBib) return false;
    if (state.filters.excludeShortRef && match.isShortRef) return false;
    if (match.words < state.filters.excludeSmallWords) return false;
    return true;
  }

  function computeDocumentMetrics(doc) {
    const allMatches = getAllMatches(doc);
    const activeMatches = allMatches.filter((m) => isMatchActive(doc, m));

    // Union matched words (each segment in manuscript is disjoint, modeling true Interval-Union)
    const matchedWords = activeMatches.reduce((sum, m) => sum + m.words, 0);
    const rawPct = doc.totalWords > 0 ? Math.round((matchedWords / doc.totalWords) * 100) : 0;
    const scorePct = state.previewState === "worst" ? 99 : Math.min(100, rawPct);

    const bySource = {};
    const byCorpus = { pub: 0, web: 0, repo: 0 };
    const byGroup = {
      not_cited: { words: 0, count: 0 },
      missing_quotes: { words: 0, count: 0 },
      missing_citation: { words: 0, count: 0 },
      cited_quoted: { words: 0, count: 0 }
    };

    activeMatches.forEach((m) => {
      bySource[m.sourceId] = bySource[m.sourceId] || { words: 0, count: 0, matches: [] };
      bySource[m.sourceId].words += m.words;
      bySource[m.sourceId].count += 1;
      bySource[m.sourceId].matches.push(m);

      const src = doc.sources.find((s) => s.id === m.sourceId);
      if (src && byCorpus[src.corpus] !== undefined) {
        byCorpus[src.corpus] += m.words;
      }
      if (byGroup[m.group]) {
        byGroup[m.group].words += m.words;
        byGroup[m.group].count += 1;
      }
    });

    const corpusPct = {
      pub: doc.totalWords > 0 ? Math.round((byCorpus.pub / doc.totalWords) * 100) : 0,
      web: doc.totalWords > 0 ? Math.round((byCorpus.web / doc.totalWords) * 100) : 0,
      repo: doc.totalWords > 0 ? Math.round((byCorpus.repo / doc.totalWords) * 100) : 0
    };

    const rankedSources = doc.sources
      .filter((s) => !isSourceExcluded(doc.id, s.id) && bySource[s.id] && bySource[s.id].words > 0)
      .map((s) => {
        const stats = bySource[s.id];
        const pct = Math.max(1, Math.round((stats.words / doc.totalWords) * 100));
        return { ...s, words: stats.words, count: stats.count, matches: stats.matches, pct };
      })
      .sort((a, b) => b.words - a.words);

    return {
      allMatches,
      activeMatches,
      matchedWords,
      scorePct,
      bySource,
      byCorpus,
      corpusPct,
      byGroup,
      rankedSources
    };
  }

  function getScoreBand(pct) {
    if (pct <= 20) return { cls: "safe", text: "Lolos batas 20%" };
    if (pct <= 35) return { cls: "warn", text: "Di atas batas 20%" };
    return { cls: "danger", text: "Risiko tinggi (>35%)" };
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ------------------------------------------------------------------------
     5. Rendering Pipeline
     ------------------------------------------------------------------------ */
  function renderAll() {
    const doc = getActiveDoc();
    const metrics = computeDocumentMetrics(doc);

    renderTopbar(doc, metrics);
    renderLeftRail(doc, metrics);
    renderCanvas(doc, metrics);
    renderInspectorSummary(doc, metrics);
    renderInspectorBody(doc, metrics);
    renderCitations(doc);
    renderDesignSystemSpecimen();
    updateMobileFab(metrics);
  }

  function renderTopbar(doc, metrics) {
    els.topbarDocName.textContent = state.previewState === "worst"
      ? "Skripsi_Final_Revisi_Lengkap_Dengan_Judul_Sangat_Panjang_Untuk_Uji_Overflow_Layout_2026.pdf"
      : doc.filename;
    els.tabScorePill.textContent = state.previewState === "empty" ? "0%" : metrics.scorePct + "%";

    const issueCites = doc.citations.filter((c) => c.status !== "verified").length;
    els.tabCitePill.textContent = String(issueCites);
    els.topbarPolicyLabel.textContent = state.policy === "NO_REPOSITORY" ? "No Repository" : "Repositori Kampus";
  }

  function renderLeftRail(doc, metrics) {
    // Document list
    els.railDocList.innerHTML = state.documents
      .map((d) => {
        const m = computeDocumentMetrics(d);
        const band = getScoreBand(m.scorePct);
        const isCurrent = d.id === doc.id;
        return `
          <button type="button" class="rail-doc-btn" data-doc-id="${escapeHtml(d.id)}" aria-current="${isCurrent ? "true" : "false"}">
            <div class="rail-doc-top">
              <span class="rail-doc-name">${escapeHtml(d.filename)}</span>
              <span class="rail-doc-score tabular ${band.cls}">${m.scorePct}%</span>
            </div>
            <span class="rail-doc-meta">${d.totalWords.toLocaleString("id-ID")} kata</span>
          </button>
        `;
      })
      .join("");

    // Chapter outline with match heat dots
    els.railOutlineList.innerHTML = doc.sections
      .map((sec) => {
        const secMatches = metrics.activeMatches.filter((m) => m.sectionId === sec.id);
        const dots = secMatches
          .slice(0, 4)
          .map((m) => {
            const src = doc.sources.find((s) => s.id === m.sourceId);
            const c = src ? src.color : "1";
            return `<span class="outline-dot" style="background:var(--src-${c}-bar)" title="Cocok dari sumber ${src ? src.rank : ""}"></span>`;
          })
          .join("");
        return `
          <button type="button" class="outline-btn" data-jump-sec="${escapeHtml(sec.id)}">
            <span class="outline-label">${escapeHtml(sec.title)}</span>
            <span class="outline-dots" aria-hidden="true">${dots}</span>
          </button>
        `;
      })
      .join("");
  }

  function renderCanvas(doc, metrics) {
    els.paperSheet.setAttribute("data-zoom", String(state.zoom));

    if (state.previewState === "empty") {
      els.paperSheet.innerHTML = `
        <div class="state-panel" style="box-shadow:none;margin:20px auto">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
            <polyline points="14 2 14 8 20 8"/>
            <line x1="12" y1="18" x2="12" y2="12"/>
            <line x1="9" y1="15" x2="15" y2="15"/>
          </svg>
          <h2 class="state-title">Belum ada naskah yang dipindai</h2>
          <p class="state-desc">Unggah draf skripsi, tesis, atau artikel jurnal Anda untuk memeriksa kemiripan terhadap tiga korpus akademik tanpa menyimpannya ke repositori publik.</p>
          <div style="display:flex;gap:10px;margin-top:6px">
            <button type="button" class="btn btn-primary" id="btn-empty-upload">Unggah Naskah Baru</button>
            <button type="button" class="btn btn-secondary" id="btn-empty-sample">Muat Naskah Contoh</button>
          </div>
        </div>
      `;
      els.minimapRail.innerHTML = "";
      return;
    }

    if (state.previewState === "loading") {
      els.paperSheet.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:14px" aria-label="Memindai naskah">
          <div class="skel-line" style="width:38%;height:12px"></div>
          <div class="skel-line" style="width:86%;height:24px;margin-top:8px"></div>
          <div class="skel-line" style="width:52%;height:14px;margin-bottom:18px"></div>
          <div class="skel-line" style="width:24%;height:18px"></div>
          <div class="skel-line" style="width:100%"></div>
          <div class="skel-line" style="width:94%"></div>
          <div class="skel-line" style="width:88%"></div>
          <div class="skel-line" style="width:28%;height:18px;margin-top:16px"></div>
          <div class="skel-line" style="width:97%"></div>
          <div class="skel-line" style="width:92%"></div>
          <div class="skel-line" style="width:76%"></div>
        </div>
      `;
      els.minimapRail.innerHTML = "";
      return;
    }

    if (state.previewState === "error") {
      els.paperSheet.innerHTML = `
        <div class="state-panel" style="box-shadow:none;margin:20px auto">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="var(--status-danger)" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="10"/>
            <line x1="12" y1="8" x2="12" y2="12"/>
            <line x1="12" y1="16" x2="12.01" y2="16"/>
          </svg>
          <h2 class="state-title">Batas Permintaan Pemindaian Tercapai (HTTP 429)</h2>
          <p class="state-desc">Antrean indeks korpus sedang padat untuk institusi Anda. Data draf tetap aman di perangkat dan dapat dimuat ulang dalam 15 detik.</p>
          <button type="button" class="btn btn-primary" id="btn-retry-error" style="margin-top:6px">Muat Ulang Laporan</button>
        </div>
      `;
      els.minimapRail.innerHTML = "";
      return;
    }

    const titleText = state.previewState === "worst"
      ? doc.title + " Dengan Evaluasi Komparatif Multi-Repositori Skala Nasional dan Pengujian String Panjang TanpaSpasiUntukValidasiPembungkusanBarisOtomatis2026"
      : doc.title;

    let paraCounter = 0;
    const sectionsHtml = doc.sections
      .map((sec) => {
        const parasHtml = sec.paragraphs
          .map((p) => {
            paraCounter += 1;
            const inner = p.parts
              .map((part) => {
                if (part.forensicWord) {
                  return `${escapeHtml(part.text)}<span class="forensic-token" id="forensic-mark" role="button" tabindex="0" title="Terdeteksi karakter homoglyph Kiril U+0430">${escapeHtml(part.forensicWord)}</span>${escapeHtml(part.afterForensic || "")}`;
                }
                if (!part.matchId) {
                  return escapeHtml(part.text);
                }
                const active = isMatchActive(doc, part);
                if (!active) {
                  return escapeHtml(part.text);
                }
                const src = doc.sources.find((s) => s.id === part.sourceId);
                const rank = src ? src.rank : 1;
                const color = src ? src.color : "1";

                const matchesGroup = !state.activeGroupFilter || part.group === state.activeGroupFilter;
                const matchesCorpus = !state.activeCorpusFilter || (src && src.corpus === state.activeCorpusFilter);
                const matchesSource = !state.activeSourceId || part.sourceId === state.activeSourceId;
                const dimmed = !(matchesGroup && matchesCorpus && matchesSource);
                const isSelected = state.activeMatchId === part.matchId;

                return `<mark role="button" tabindex="0" class="match-span${dimmed ? " is-dimmed" : ""}${isSelected ? " is-active" : ""}" data-match-id="${escapeHtml(part.matchId)}" data-source-id="${escapeHtml(part.sourceId)}" data-color="${color}" aria-label="Kecocokan sumber ${rank}, ${part.words} kata">${escapeHtml(part.text)}<sup class="match-sup">${rank}</sup></mark>`;
              })
              .join("");

            return `<p class="paper-para" data-para-id="${escapeHtml(p.id)}"><span class="para-anchor" aria-hidden="true">¶${paraCounter}</span>${inner}</p>`;
          })
          .join("");

        return `<section class="paper-section" id="${escapeHtml(sec.id)}"><h2 class="paper-h2">${escapeHtml(sec.title)}</h2>${parasHtml}</section>`;
      })
      .join("");

    els.paperSheet.innerHTML = `
      <div class="paper-header">
        <div class="paper-meta-left">
          <span>${escapeHtml(doc.faculty)}</span>
          <span aria-hidden="true">·</span>
          <span class="tabular">${doc.totalWords.toLocaleString("id-ID")} kata</span>
        </div>
        <span class="paper-hash">${escapeHtml(doc.hash)}</span>
      </div>
      <h1 class="paper-title">${escapeHtml(titleText)}</h1>
      <p class="paper-authors">${escapeHtml(doc.authors)}</p>
      ${sectionsHtml}
    `;

    // Render Minimap Heat-Rail after layout paint
    requestAnimationFrame(() => renderMinimap(doc, metrics));
  }

  function renderMinimap(doc, metrics) {
    if (state.previewState !== "normal" && state.previewState !== "worst") {
      els.minimapRail.innerHTML = "";
      return;
    }
    const sheetRect = els.paperSheet.getBoundingClientRect();
    const sheetHeight = Math.max(1, els.paperSheet.scrollHeight);
    const ticks = [];

    els.paperSheet.querySelectorAll(".match-span").forEach((el) => {
      const topOffset = el.getBoundingClientRect().top - sheetRect.top;
      const pct = Math.max(3, Math.min(95, (topOffset / sheetHeight) * 100));
      const color = el.getAttribute("data-color") || "1";
      const matchId = el.getAttribute("data-match-id");
      ticks.push(`<button type="button" class="minimap-tick" data-color="${color}" data-minimap-match="${escapeHtml(matchId)}" style="top:${pct.toFixed(1)}%" aria-label="Lompat ke kecocokan"></button>`);
    });

    const fEl = $("forensic-mark");
    if (fEl) {
      const topOffset = fEl.getBoundingClientRect().top - sheetRect.top;
      const pct = Math.max(3, Math.min(95, (topOffset / sheetHeight) * 100));
      ticks.push(`<button type="button" class="minimap-tick forensic" data-minimap-forensic="true" style="top:${pct.toFixed(1)}%" aria-label="Lompat ke temuan forensik homoglyph"></button>`);
    }

    els.minimapRail.innerHTML = `<div class="minimap-viewport" id="minimap-viewport" style="top:0%;height:34%"></div>${ticks.join("")}`;
    syncMinimapViewport();
  }

  function syncMinimapViewport() {
    const vp = $("minimap-viewport");
    if (!vp) return;
    const sc = els.canvasScroll;
    const maxScroll = Math.max(1, sc.scrollHeight - sc.clientHeight);
    const ratio = sc.clientHeight / Math.max(1, sc.scrollHeight);
    const heightPct = Math.max(14, Math.min(100, ratio * 100));
    const topPct = (sc.scrollTop / maxScroll) * (100 - heightPct);
    vp.style.height = heightPct.toFixed(1) + "%";
    vp.style.top = topPct.toFixed(1) + "%";
  }

  function renderInspectorSummary(doc, metrics) {
    const band = getScoreBand(metrics.scorePct);
    const displayPct = state.previewState === "empty" ? 0 : metrics.scorePct;
    els.scoreReadout.textContent = displayPct + "%";
    els.scoreReadout.className = "score-big tabular " + band.cls;
    els.scoreWords.textContent = `${metrics.matchedWords.toLocaleString("id-ID")} / ${doc.totalWords.toLocaleString("id-ID")} kata`;
    els.scoreVerdict.textContent = band.text;
    els.scoreVerdict.className = "verdict-pill " + band.cls;

    // 3-Corpus Stacked Bar segments (scale against 100% bar, threshold line at 20%)
    const segs = ["pub", "web", "repo"]
      .map((key) => {
        const w = state.previewState === "empty" ? 0 : metrics.corpusPct[key];
        const dim = state.activeCorpusFilter && state.activeCorpusFilter !== key;
        return `<div class="bullet-seg ${key}${dim ? " dim" : ""}" data-corpus="${key}" style="width:${w}%" title="${CORPUS_META[key].full}: ${w}%"></div>`;
      })
      .join("");
    els.bulletSegments.innerHTML = segs;

    const legend = ["pub", "web", "repo"]
      .map((key) => {
        const pressed = state.activeCorpusFilter === key;
        const pct = state.previewState === "empty" ? 0 : metrics.corpusPct[key];
        return `
          <button type="button" class="corpus-chip" data-corpus="${key}" aria-pressed="${pressed ? "true" : "false"}">
            <span class="corpus-dot ${key}" aria-hidden="true"></span>
            <span>${CORPUS_META[key].label}</span>
            <strong class="tabular">${pct}%</strong>
          </button>
        `;
      })
      .join("");
    els.corpusLegend.innerHTML = legend;

    els.flagIndicator.style.display = doc.forensicFlag && doc.forensicFlag.detected ? "inline-block" : "none";
  }

  function renderInspectorBody(doc, metrics) {
    if (state.previewState === "loading") {
      els.inspectorBody.innerHTML = `
        <div class="insp-section" style="display:flex;flex-direction:column;gap:12px">
          <div class="skel-line" style="width:62%"></div>
          <div class="skel-line" style="width:100%;height:34px"></div>
          <div class="skel-line" style="width:100%;height:34px"></div>
          <div class="skel-line" style="width:84%;height:34px"></div>
        </div>
      `;
      return;
    }

    const activeFilterChip = buildActiveFilterBar();

    if (state.inspectorTab === "groups") {
      const groupRows = Object.values(MATCH_GROUPS)
        .map((g) => {
          const stat = metrics.byGroup[g.id];
          const pct = doc.totalWords > 0 ? Math.round((stat.words / doc.totalWords) * 100) : 0;
          const pressed = state.activeGroupFilter === g.id;
          return `
            <button type="button" class="group-row" data-group-id="${g.id}" aria-pressed="${pressed ? "true" : "false"}">
              <div class="group-row-main">
                <div class="group-row-title">
                  <span class="group-indicator" style="background:${g.colorVar}" aria-hidden="true"></span>
                  <span>${escapeHtml(g.label)}</span>
                </div>
                <span class="group-row-desc">${escapeHtml(g.desc)}</span>
              </div>
              <div class="group-row-stat">
                <span class="group-pct tabular">${pct}%</span>
                <span class="group-count tabular">${stat.count} blok</span>
              </div>
            </button>
          `;
        })
        .join("");

      const filteredSources = getFilteredSources(doc, metrics);
      els.inspectorBody.innerHTML = `
        ${activeFilterChip}
        <div class="group-list">${groupRows}</div>
        <div class="sources-util">
          <span>Sumber cocok (${filteredSources.length})</span>
          <button type="button" class="btn btn-ghost btn-sm" id="btn-jump-all-sources">Lihat semua</button>
        </div>
        ${renderSourceRowsHtml(filteredSources)}
      `;
      return;
    }

    if (state.inspectorTab === "sources") {
      const filteredSources = getFilteredSources(doc, metrics);
      els.inspectorBody.innerHTML = `
        ${activeFilterChip}
        <div class="sources-util">
          <span>Tampilkan sumber tumpang-tindih</span>
          <button type="button" class="toggle-switch" role="switch" id="toggle-overlaps" aria-checked="${state.showOverlaps ? "true" : "false"}" aria-label="Tampilkan sumber tumpang-tindih">
            <span class="toggle-thumb"></span>
          </button>
        </div>
        ${filteredSources.length > 0 ? renderSourceRowsHtml(filteredSources) : `<div class="insp-section" style="color:var(--ink-secondary);font-size:0.8125rem">Tidak ada sumber cocok dengan filter aktif saat ini.</div>`}
      `;
      return;
    }

    // Tab 3: Filter & Forensic Flags
    const excluded = getDocExcludedList(doc.id);
    const forensicHtml = doc.forensicFlag && doc.forensicFlag.detected
      ? `
        <div class="forensic-panel">
          <div class="forensic-head">
            <span>Substitusi Glif Homoglyph Terdeteksi</span>
            <span class="mono" style="font-size:0.71875rem">1 temuan</span>
          </div>
          <p style="margin:0;font-size:0.75rem;color:var(--ink-primary)">${escapeHtml(doc.forensicFlag.note)}</p>
          <div class="glyph-compare">
            <div class="glyph-cell">
              <span class="excerpt-label">Glif di Naskah</span>
              <span class="glyph-char">${escapeHtml(doc.forensicFlag.badChar)}</span>
              <span class="glyph-code">${escapeHtml(doc.forensicFlag.badCode)}</span>
            </div>
            <div class="glyph-cell">
              <span class="excerpt-label">Glif Latin Standar</span>
              <span class="glyph-char">${escapeHtml(doc.forensicFlag.goodChar)}</span>
              <span class="glyph-code">${escapeHtml(doc.forensicFlag.goodCode)}</span>
            </div>
          </div>
          <button type="button" class="btn btn-danger-outline btn-sm" id="btn-jump-forensic" style="align-self:flex-start">Sorot di Naskah</button>
        </div>
      `
      : `<div style="font-size:0.8125rem;color:var(--status-safe);font-weight:500">Tidak ditemukan anomali karakter tak terlihat atau substitusi aksara Kiril pada naskah ini.</div>`;

    const excludedHtml = excluded.length === 0
      ? `<div style="font-size:0.78125rem;color:var(--ink-muted)">Belum ada sumber yang dikecualikan secara manual.</div>`
      : excluded
          .map(
            (ex) => `
          <div class="excluded-row">
            <div style="min-width:0">
              <div style="font-size:0.8125rem;font-weight:600">${escapeHtml(ex.title)}</div>
              <div style="font-size:0.71875rem;color:var(--ink-secondary);margin-top:2px">Alasan: ${escapeHtml(ex.reason)}</div>
              <div class="mono" style="font-size:0.6875rem;color:var(--ink-muted);margin-top:2px">${escapeHtml(ex.timestamp)}</div>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" data-restore-source="${escapeHtml(ex.sourceId)}">Pulihkan</button>
          </div>
        `
          )
          .join("");

    els.inspectorBody.innerHTML = `
      <div class="insp-section">
        <h3 class="insp-section-title">Filter Pengecualian Real-Time</h3>
        <div class="filter-row">
          <div class="filter-text">
            <span class="filter-label">Kecualikan kutipan langsung</span>
            <span class="filter-help">Abaikan teks di dalam tanda petik ("...")</span>
          </div>
          <button type="button" class="toggle-switch" role="switch" data-filter="excludeQuotes" aria-checked="${state.filters.excludeQuotes ? "true" : "false"}" aria-label="Kecualikan kutipan langsung">
            <span class="toggle-thumb"></span>
          </button>
        </div>
        <div class="filter-row">
          <div class="filter-text">
            <span class="filter-label">Kecualikan Daftar Pustaka</span>
            <span class="filter-help">Abaikan bagian referensi di akhir naskah</span>
          </div>
          <button type="button" class="toggle-switch" role="switch" data-filter="excludeBib" aria-checked="${state.filters.excludeBib ? "true" : "false"}" aria-label="Kecualikan Daftar Pustaka">
            <span class="toggle-thumb"></span>
          </button>
        </div>
        <div class="filter-row">
          <div class="filter-text">
            <span class="filter-label">Abaikan rujukan standar singkat</span>
            <span class="filter-help">Frasa pedoman formal dan judul bab</span>
          </div>
          <button type="button" class="toggle-switch" role="switch" data-filter="excludeShortRef" aria-checked="${state.filters.excludeShortRef ? "true" : "false"}" aria-label="Abaikan rujukan standar singkat">
            <span class="toggle-thumb"></span>
          </button>
        </div>
        <div class="filter-row">
          <div class="filter-text">
            <span class="filter-label">Batas minimum cocok kecil</span>
            <span class="filter-help">Kecualikan kecocokan di bawah N kata</span>
          </div>
          <div class="stepper" role="group" aria-label="Batas kata minimum">
            <button type="button" class="stepper-btn" id="step-dec" aria-label="Kurangi batas kata" ${state.filters.excludeSmallWords <= 0 ? "disabled" : ""}>&#8722;</button>
            <span class="stepper-val tabular" id="step-val">${state.filters.excludeSmallWords}</span>
            <button type="button" class="stepper-btn" id="step-inc" aria-label="Tambah batas kata" ${state.filters.excludeSmallWords >= 40 ? "disabled" : ""}>+</button>
          </div>
        </div>
      </div>

      <div class="insp-section">
        <h3 class="insp-section-title">Pemeriksaan Integritas Forensik</h3>
        ${forensicHtml}
      </div>

      <div class="insp-section">
        <h3 class="insp-section-title">Log Pengecualian Audit (${excluded.length})</h3>
        ${excludedHtml}
      </div>
    `;
  }

  function buildActiveFilterBar() {
    const parts = [];
    if (state.activeGroupFilter) parts.push(MATCH_GROUPS[state.activeGroupFilter].label);
    if (state.activeCorpusFilter) parts.push(CORPUS_META[state.activeCorpusFilter].full);
    if (parts.length === 0) return "";
    return `
      <div class="active-filter-bar">
        <span>Filter aktif: ${escapeHtml(parts.join(" · "))}</span>
        <button type="button" class="btn btn-ghost btn-sm" id="btn-clear-insp-filters" style="color:var(--accent)">Reset</button>
      </div>
    `;
  }

  function getFilteredSources(doc, metrics) {
    return metrics.rankedSources.filter((src) => {
      if (state.activeCorpusFilter && src.corpus !== state.activeCorpusFilter) return false;
      if (state.activeGroupFilter) {
        const hasGroup = src.matches.some((m) => m.group === state.activeGroupFilter);
        if (!hasGroup) return false;
      }
      return true;
    });
  }

  function renderSourceRowsHtml(sources) {
    return sources
      .map((src) => {
        const isOpen = state.activeSourceId === src.id;
        const barWidth = Math.min(100, Math.max(8, src.pct * 4));
        const domainDisplay = state.previewState === "worst"
          ? src.domain + "/very/long/repository/segment/for/truncation/stress/test/2026"
          : src.domain;
        const overlapHtml = state.showOverlaps && src.overlaps && src.overlaps.length > 0
          ? `<div class="overlap-list"><strong>Sumber tumpang-tindih:</strong><br>${src.overlaps.map(escapeHtml).join("<br>")}</div>`
          : "";

        return `
          <div class="source-row${isOpen ? " is-active" : ""}" data-source-row="${escapeHtml(src.id)}">
            <button type="button" class="source-row-head" data-select-source="${escapeHtml(src.id)}" aria-expanded="${isOpen ? "true" : "false"}">
              <span class="rank-badge tabular" data-color="${src.color}">${src.rank}</span>
              <div class="source-info">
                <div class="source-title">${escapeHtml(src.title)}</div>
                <div class="source-meta-line">
                  <span class="source-domain">${escapeHtml(domainDisplay)}</span>
                  <span class="layer-tag">${escapeHtml(src.layer)}</span>
                </div>
                <div class="source-bar-track">
                  <div class="source-bar-fill" data-color="${src.color}" style="width:${barWidth}%"></div>
                </div>
              </div>
              <div class="source-pct-col">
                <span class="source-pct tabular">${src.pct}%</span>
                <span class="source-words tabular">${src.words} kata</span>
              </div>
            </button>
            ${
              isOpen
                ? `
              <div class="source-detail">
                <div class="excerpt-box">
                  <span class="excerpt-label">Cuplikan Teks Pembanding (${CORPUS_META[src.corpus].full})</span>
                  ${escapeHtml(src.excerpt)}
                </div>
                ${overlapHtml}
                <div class="source-actions">
                  <div class="occ-nav">
                    <button type="button" class="btn btn-ghost btn-sm" data-step-occ="${escapeHtml(src.id)}" data-dir="-1" aria-label="Blok sebelumnya">&#8592;</button>
                    <span class="tabular">${src.count} blok</span>
                    <button type="button" class="btn btn-ghost btn-sm" data-step-occ="${escapeHtml(src.id)}" data-dir="1" aria-label="Blok berikutnya">&#8594;</button>
                  </div>
                  <button type="button" class="btn btn-danger-outline btn-sm" data-exclude-source="${escapeHtml(src.id)}">Kecualikan</button>
                </div>
              </div>
            `
                : ""
            }
          </div>
        `;
      })
      .join("");
  }

  function renderCitations(doc) {
    const q = state.citationSearch.trim().toLowerCase();
    const rows = doc.citations.filter((c) => {
      if (state.citationFilter !== "all" && c.status !== state.citationFilter) return false;
      if (q && !(c.ref.toLowerCase().includes(q) || c.doi.toLowerCase().includes(q))) return false;
      return true;
    });

    if (rows.length === 0) {
      els.citationTbody.innerHTML = `<tr><td colspan="4" style="color:var(--ink-muted);text-align:center;padding:28px">Tidak ada referensi yang sesuai dengan kriteria pencarian.</td></tr>`;
      return;
    }

    els.citationTbody.innerHTML = rows
      .map((c) => {
        const badgeCls = c.status === "verified" ? "safe" : c.status === "mismatch" ? "warn" : "danger";
        return `
          <tr>
            <td style="max-width:400px;font-family:var(--font-serif);font-size:0.9rem;line-height:1.5">${escapeHtml(c.ref)}</td>
            <td class="mono" style="font-size:0.75rem;white-space:nowrap">${escapeHtml(c.doi)}</td>
            <td><span class="status-badge ${badgeCls}">${escapeHtml(c.statusLabel)}</span></td>
            <td style="color:var(--ink-secondary);max-width:300px">${escapeHtml(c.evidence)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderDesignSystemSpecimen() {
    if (els.dsSwatches.dataset.rendered === "true") return;
    const swatches = [
      { name: "Archival Cobalt", token: "--accent", bg: "var(--accent)", fg: "var(--accent-on)", ratio: "9.00:1 (L) / 8.35:1 (D)" },
      { name: "Paper Sheet", token: "--surface-sheet", bg: "var(--surface-sheet)", fg: "var(--ink-primary)", ratio: "17.61:1 (L) / 15.18:1 (D)" },
      { name: "Desk Well", token: "--surface-well", bg: "var(--surface-well)", fg: "var(--ink-primary)", ratio: "Surface Ground" },
      { name: "Source 1 Crimson", token: "--src-1-wash", bg: "var(--src-1-wash)", fg: "var(--src-1-ink)", ratio: "7.95:1 (L) / 9.40:1 (D)" },
      { name: "Source 2 Cobalt", token: "--src-2-wash", bg: "var(--src-2-wash)", fg: "var(--src-2-ink)", ratio: "8.66:1 (L) / 8.84:1 (D)" },
      { name: "Source 3 Ochre", token: "--src-3-wash", bg: "var(--src-3-wash)", fg: "var(--src-3-ink)", ratio: "7.34:1 (L) / 9.98:1 (D)" },
      { name: "Source 4 Pine", token: "--src-4-wash", bg: "var(--src-4-wash)", fg: "var(--src-4-ink)", ratio: "7.98:1 (L) / 8.97:1 (D)" },
      { name: "Source 5 Bronze", token: "--src-5-wash", bg: "var(--src-5-wash)", fg: "var(--src-5-ink)", ratio: "7.97:1 (L) / 9.10:1 (D)" }
    ];
    els.dsSwatches.innerHTML = swatches
      .map(
        (s) => `
      <div class="swatch-item">
        <div class="swatch-block" style="background:${s.bg};color:${s.fg}">
          <span>Aa</span>
          <span class="mono" style="font-size:0.6875rem">${s.token}</span>
        </div>
        <div class="swatch-meta">
          <div style="font-weight:600">${s.name}</div>
          <div class="tabular" style="font-size:0.71875rem;color:var(--ink-secondary);margin-top:2px">${s.ratio}</div>
        </div>
      </div>
    `
      )
      .join("");
    els.dsSwatches.dataset.rendered = "true";
  }

  function updateMobileFab(metrics) {
    const show = state.activeView === "report" && state.previewState !== "empty";
    els.mobileFab.classList.toggle("hidden", !show);
    els.mobileFabLabel.textContent = `Inspektor · ${metrics.scorePct}%`;
  }

  /* ------------------------------------------------------------------------
     6. Anchored In-Context Proofing Popover
     ------------------------------------------------------------------------ */
  function openMatchPopover(matchId, anchorEl) {
    const doc = getActiveDoc();
    const metrics = computeDocumentMetrics(doc);
    const match = metrics.activeMatches.find((m) => m.matchId === matchId);
    if (!match) return;
    const src = doc.sources.find((s) => s.id === match.sourceId);
    if (!src) return;

    state.activeMatchId = matchId;
    state.activeSourceId = src.id;
    renderAll();

    // Re-locate rendered mark after renderAll
    const liveMark = els.paperSheet.querySelector(`[data-match-id="${CSS.escape(matchId)}"]`) || anchorEl;
    const srcMatches = metrics.activeMatches.filter((m) => m.sourceId === src.id);
    const idx = Math.max(0, srcMatches.findIndex((m) => m.matchId === matchId));

    const rankEl = $("pop-rank");
    rankEl.textContent = String(src.rank);
    rankEl.setAttribute("data-color", src.color);
    $("pop-title").textContent = src.title;
    $("pop-sub").textContent = `${CORPUS_META[src.corpus].full} · ${src.layer}`;
    $("pop-excerpt").textContent = src.excerpt;
    $("pop-group-label").textContent = MATCH_GROUPS[match.group].label;
    $("pop-words-label").textContent = `${match.words} kata`;
    $("pop-occ-counter").textContent = `${idx + 1} / ${srcMatches.length}`;
    els.matchPopover.dataset.sourceId = src.id;
    els.matchPopover.dataset.matchId = matchId;

    els.matchPopover.classList.add("open");

    if (liveMark) {
      const rect = liveMark.getBoundingClientRect();
      const popRect = els.matchPopover.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;

      let left = rect.left;
      if (left + popRect.width > vw - 16) left = vw - popRect.width - 16;
      if (left < 12) left = 12;

      let top = rect.bottom + 10;
      if (top + popRect.height > vh - 16) {
        top = rect.top - popRect.height - 10;
      }
      top = Math.max(60, Math.min(vh - popRect.height - 16, top));

      els.matchPopover.style.left = Math.round(left) + "px";
      els.matchPopover.style.top = Math.round(top) + "px";
    }
  }

  function closeMatchPopover() {
    els.matchPopover.classList.remove("open");
  }

  function stepSourceOccurrence(sourceId, dir) {
    const doc = getActiveDoc();
    const metrics = computeDocumentMetrics(doc);
    const list = metrics.activeMatches.filter((m) => m.sourceId === sourceId);
    if (list.length === 0) return;
    const curIdx = list.findIndex((m) => m.matchId === state.activeMatchId);
    const nextIdx = curIdx < 0 ? 0 : (curIdx + dir + list.length) % list.length;
    const nextMatch = list[nextIdx];
    scrollToMatch(nextMatch.matchId, true);
  }

  function stepGlobalMatch(dir) {
    const doc = getActiveDoc();
    const metrics = computeDocumentMetrics(doc);
    if (metrics.activeMatches.length === 0) return;
    const curIdx = metrics.activeMatches.findIndex((m) => m.matchId === state.activeMatchId);
    const nextIdx = curIdx < 0 ? 0 : (curIdx + dir + metrics.activeMatches.length) % metrics.activeMatches.length;
    scrollToMatch(metrics.activeMatches[nextIdx].matchId, true);
  }

  function scrollToMatch(matchId, showPopover) {
    const mark = els.paperSheet.querySelector(`[data-match-id="${CSS.escape(matchId)}"]`);
    if (!mark) return;
    mark.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => {
      if (showPopover) {
        openMatchPopover(matchId, mark);
      } else {
        state.activeMatchId = matchId;
        state.activeSourceId = mark.getAttribute("data-source-id");
        renderAll();
      }
    }, 140);
  }

  /* ------------------------------------------------------------------------
     7. Exclude Source Modal & Undoable Sonner Toast
     ------------------------------------------------------------------------ */
  function openExcludeModal(sourceId) {
    const doc = getActiveDoc();
    const src = doc.sources.find((s) => s.id === sourceId);
    if (!src) return;
    state.pendingExcludeSourceId = sourceId;
    els.excludeTargetName.textContent = `Sumber [${src.rank}] "${src.title}" akan dikeluarkan dari skor kemiripan.`;
    els.excludeReason.value = "";
    els.excludeError.style.display = "none";
    closeMatchPopover();
    els.excludeDialog.showModal();
    els.excludeReason.focus();
  }

  function confirmExcludeSource() {
    const reason = els.excludeReason.value.trim();
    if (reason.length < 8) {
      els.excludeError.style.display = "block";
      return;
    }
    const doc = getActiveDoc();
    const sourceId = state.pendingExcludeSourceId;
    const src = doc.sources.find((s) => s.id === sourceId);
    if (!src) return;

    state.excludedSources[doc.id] = state.excludedSources[doc.id] || [];
    state.excludedSources[doc.id].push({
      sourceId: src.id,
      title: src.title,
      reason,
      timestamp: new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    });

    if (state.activeSourceId === sourceId) state.activeSourceId = null;
    state.activeMatchId = null;
    els.excludeDialog.close();
    renderAll();

    showToast(`Sumber [${src.rank}] dikecualikan. Skor diperbarui.`, "Urungkan", () => {
      restoreSource(doc.id, sourceId);
    });
  }

  function restoreSource(docId, sourceId) {
    const list = state.excludedSources[docId] || [];
    state.excludedSources[docId] = list.filter((i) => i.sourceId !== sourceId);
    renderAll();
    showToast("Sumber dipulihkan ke perhitungan kemiripan.");
  }

  function showToast(message, actionLabel, onAction) {
    const card = document.createElement("div");
    card.className = "toast-card";
    card.innerHTML = `<span>${escapeHtml(message)}</span>`;
    if (actionLabel && typeof onAction === "function") {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "toast-action";
      btn.textContent = actionLabel;
      btn.addEventListener("click", () => {
        onAction();
        card.remove();
      });
      card.appendChild(btn);
    }
    els.toastRegion.appendChild(card);
    setTimeout(() => {
      if (card.parentNode) card.remove();
    }, 5200);
  }

  /* ------------------------------------------------------------------------
     8. Command Palette (Ctrl+K / Cmd+K)
     ------------------------------------------------------------------------ */
  let cmdSelectedIndex = 0;
  let cmdItems = [];

  function buildCommandItems(query) {
    const doc = getActiveDoc();
    const q = query.trim().toLowerCase();
    const items = [];

    state.documents.forEach((d) => {
      items.push({
        label: `Buka naskah: ${d.filename}`,
        cat: "Naskah",
        run: () => {
          state.activeDocId = d.id;
          state.activeSourceId = null;
          state.activeMatchId = null;
          switchView("report");
          renderAll();
        }
      });
    });

    doc.sections.forEach((sec) => {
      items.push({
        label: `Lompat ke bagian: ${sec.title}`,
        cat: "Struktur",
        run: () => {
          switchView("report");
          const el = $(sec.id);
          if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });

    items.push(
      {
        label: state.filters.excludeQuotes ? "Sertakan kembali kutipan langsung" : "Kecualikan semua kutipan langsung",
        cat: "Filter",
        run: () => {
          state.filters.excludeQuotes = !state.filters.excludeQuotes;
          renderAll();
          showToast(state.filters.excludeQuotes ? "Kutipan langsung dikecualikan." : "Kutipan langsung disertakan kembali.");
        }
      },
      {
        label: "Buka Audit Keabsahan Sitasi",
        cat: "Navigasi",
        run: () => switchView("citations")
      },
      {
        label: "Buka Unggah & Pemindai Naskah Langsung",
        cat: "Navigasi",
        run: () => switchView("upload")
      },
      {
        label: "Ubah Tema Terang / Gelap",
        cat: "Tampilan",
        run: () => toggleTheme()
      }
    );

    return q ? items.filter((it) => it.label.toLowerCase().includes(q) || it.cat.toLowerCase().includes(q)) : items;
  }

  function openCommandPalette() {
    els.cmdInput.value = "";
    cmdSelectedIndex = 0;
    renderCommandList("");
    els.cmdDialog.showModal();
    els.cmdInput.focus();
  }

  function renderCommandList(query) {
    cmdItems = buildCommandItems(query);
    if (cmdSelectedIndex >= cmdItems.length) cmdSelectedIndex = 0;
    if (cmdItems.length === 0) {
      els.cmdList.innerHTML = `<div style="padding:14px;text-align:center;font-size:0.8125rem;color:var(--ink-muted)">Tidak ada perintah yang cocok.</div>`;
      return;
    }
    els.cmdList.innerHTML = cmdItems
      .map(
        (it, i) => `
      <button type="button" class="cmd-item${i === cmdSelectedIndex ? " selected" : ""}" data-cmd-idx="${i}" role="option" aria-selected="${i === cmdSelectedIndex ? "true" : "false"}">
        <span>${escapeHtml(it.label)}</span>
        <span class="cmd-cat">${escapeHtml(it.cat)}</span>
      </button>
    `
      )
      .join("");
  }

  /* ------------------------------------------------------------------------
     9. Live-Scan Simulator (Upload & Paste Desk)
     ------------------------------------------------------------------------ */
  function runLiveScanSimulation() {
    const text = els.pasteTextarea.value.trim();
    const title = els.pasteTitle.value.trim() || "Naskah_Baru_2026.pdf";
    const words = text.split(/\s+/).filter(Boolean);
    if (words.length < 12) {
      showToast("Tempelkan minimal 12 kata atau klik 'Isi Contoh Abstrak' untuk memindai.");
      return;
    }

    els.scanProgress.classList.add("active");
    const steps = els.scanProgress.querySelectorAll(".scan-step");
    steps.forEach((s) => {
      s.classList.remove("done", "running");
      s.querySelector(".mono").textContent = "Menunggu";
    });

    let current = 0;
    const tick = () => {
      if (current > 0) {
        steps[current - 1].classList.remove("running");
        steps[current - 1].classList.add("done");
        steps[current - 1].querySelector(".mono").textContent = "Selesai";
      }
      if (current < steps.length) {
        steps[current].classList.add("running");
        steps[current].querySelector(".mono").textContent = "Memproses...";
        current += 1;
        setTimeout(tick, 320);
      } else {
        // Construct live scanned document and open it immediately in Laporan
        const splitAt = Math.max(6, Math.floor(words.length * 0.45));
        const partA = words.slice(0, splitAt).join(" ");
        const partB = words.slice(splitAt).join(" ");
        const matchedCount = Math.max(8, words.length - splitAt);
        const newId = "doc-scan-" + Date.now();

        state.documents.unshift({
          id: newId,
          filename: title,
          faculty: "Pemindaian Langsung Sesi Ini (No Repository)",
          hash: "SHA-256 live..." + String(Date.now()).slice(-4),
          totalWords: Math.max(words.length, 40),
          title: title.replace(/\.(pdf|docx|txt)$/i, "").replace(/_/g, " "),
          authors: "Pengguna Sesi Aktif · Kebijakan: " + (state.policy === "NO_REPOSITORY" ? "No Repository" : "Repositori Kampus"),
          forensicFlag: { detected: false },
          sections: [
            {
              id: "sec-live-1",
              title: "Teks Hasil Pemindaian",
              paragraphs: [
                {
                  id: "lp1",
                  parts: [
                    { text: partA + " " },
                    {
                      matchId: "lm1",
                      sourceId: "ls1",
                      words: matchedCount,
                      group: "not_cited",
                      isQuote: false,
                      isBib: false,
                      isShortRef: false,
                      text: partB
                    }
                  ]
                }
              ]
            }
          ],
          sources: [
            {
              id: "ls1",
              rank: 1,
              color: "1",
              title: "Arsip Publikasi Terbuka SINTA & Crossref (Simulasi Pemindaian Sesi)",
              domain: "garuda.kemdikbud.go.id/documents/live-match",
              corpus: "pub",
              layer: "Near-Verbatim L1",
              excerpt: partB,
              overlaps: []
            }
          ],
          citations: [
            {
              id: "lc1",
              ref: "Tidak ditemukan entri Daftar Pustaka formal dalam potongan teks ini.",
              doi: "N/A",
              status: "verified",
              statusLabel: "Terverifikasi",
              evidence: "Tambahkan bagian Daftar Pustaka untuk verifikasi silang DOI otomatis."
            }
          ]
        });

        state.activeDocId = newId;
        state.previewState = "normal";
        state.activeSourceId = "ls1";
        state.activeMatchId = "lm1";
        els.scanProgress.classList.remove("active");
        switchView("report");
        renderAll();
        showToast(`Pemindaian "${title}" selesai. Laporan siap ditinjau.`);
      }
    };
    tick();
  }

  /* ------------------------------------------------------------------------
     10. 2-Second Asymmetric Hold-to-Delete (UU PDP Right to Erasure)
     ------------------------------------------------------------------------ */
  function setupHoldToDelete() {
    const btn = $("btn-hold-delete");
    const fill = $("hold-fill");
    const label = $("hold-label");
    let timer = null;
    let start = 0;
    const DURATION = 2000;

    function resetHold() {
      if (timer) cancelAnimationFrame(timer);
      timer = null;
      fill.style.width = "0%";
      label.textContent = "Tahan 2 Detik untuk Hapus Permanen";
    }

    function beginHold() {
      if (timer) return;
      start = performance.now();
      label.textContent = "Terus tahan untuk mengonfirmasi...";
      function frame(now) {
        const pct = Math.min(100, ((now - start) / DURATION) * 100);
        fill.style.width = pct.toFixed(1) + "%";
        if (pct >= 100) {
          timer = null;
          fill.style.width = "0%";
          label.textContent = "Naskah Dihapus Permanen";
          showToast("Naskah dan indeks fragmen berhasil dihapus permanen sesuai UU PDP.");
          setTimeout(() => {
            label.textContent = "Tahan 2 Detik untuk Hapus Permanen";
          }, 1800);
          return;
        }
        timer = requestAnimationFrame(frame);
      }
      timer = requestAnimationFrame(frame);
    }

    btn.addEventListener("pointerdown", beginHold);
    btn.addEventListener("pointerup", resetHold);
    btn.addEventListener("pointerleave", resetHold);
    btn.addEventListener("pointercancel", resetHold);
    btn.addEventListener("keydown", (e) => {
      if ((e.key === " " || e.key === "Enter") && !e.repeat) {
        e.preventDefault();
        beginHold();
      }
    });
    btn.addEventListener("keyup", (e) => {
      if (e.key === " " || e.key === "Enter") resetHold();
    });
  }

  /* ------------------------------------------------------------------------
     11. Navigation, Theme & Overlay Controls
     ------------------------------------------------------------------------ */
  function switchView(viewName) {
    state.activeView = viewName;
    closeMatchPopover();
    closeMobileOverlays();
    document.querySelectorAll(".studio-tab").forEach((t) => {
      t.setAttribute("aria-selected", t.dataset.view === viewName ? "true" : "false");
    });
    document.querySelectorAll(".view-panel").forEach((p) => {
      p.classList.toggle("active", p.id === "view-" + viewName);
    });
    updateMobileFab(computeDocumentMetrics(getActiveDoc()));
  }

  function toggleTheme() {
    const html = document.documentElement;
    const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
    html.setAttribute("data-theme", next);
    try {
      localStorage.setItem("verikarya-theme-v2", next);
    } catch (e) {}
    const icon = $("theme-icon");
    if (icon) {
      icon.innerHTML = next === "dark"
        ? '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>'
        : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
    }
  }

  function closeMobileOverlays() {
    els.leftRail.classList.remove("drawer-open");
    els.inspectorPane.classList.remove("sheet-open");
    els.drawerScrim.classList.remove("open");
  }

  /* ------------------------------------------------------------------------
     12. Event Listeners
     ------------------------------------------------------------------------ */
  function bindEvents() {
    // Workspace Tabs
    document.querySelectorAll(".studio-tab").forEach((tab) => {
      tab.addEventListener("click", () => switchView(tab.dataset.view));
    });

    $("brand-home").addEventListener("click", (e) => {
      e.preventDefault();
      switchView("report");
    });

    $("btn-doc-switcher").addEventListener("click", () => openCommandPalette());
    $("btn-cmd-palette").addEventListener("click", () => openCommandPalette());
    $("btn-policy-chip").addEventListener("click", () => switchView("upload"));
    $("btn-theme-toggle").addEventListener("click", () => toggleTheme());
    $("btn-export-pdf").addEventListener("click", () => {
      const doc = getActiveDoc();
      const metrics = computeDocumentMetrics(doc);
      showToast(`Sertifikat PDF + QR SHA-256 untuk "${doc.filename}" (${metrics.scorePct}%) siap diunduh.`);
    });

    // Left Rail Toggle (Desktop collapse / Tablet-Mobile drawer)
    $("btn-toggle-rail").addEventListener("click", () => {
      if (window.innerWidth <= 1120) {
        const opening = !els.leftRail.classList.contains("drawer-open");
        closeMobileOverlays();
        if (opening) {
          els.leftRail.classList.add("drawer-open");
          els.drawerScrim.classList.add("open");
        }
      } else {
        state.railCollapsed = !state.railCollapsed;
        els.leftRail.classList.toggle("collapsed", state.railCollapsed);
        $("btn-toggle-rail").setAttribute("aria-expanded", String(!state.railCollapsed));
      }
    });

    // Mobile Inspector Bottom Sheet
    els.mobileFab.addEventListener("click", () => {
      closeMobileOverlays();
      els.inspectorPane.classList.add("sheet-open");
      els.drawerScrim.classList.add("open");
    });
    $("btn-close-sheet").addEventListener("click", () => closeMobileOverlays());
    els.drawerScrim.addEventListener("click", () => closeMobileOverlays());

    // Preview State Dropdown Menu (anchored cleanly under toolbar icon)
    els.previewBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = !els.previewMenu.classList.contains("open");
      if (open) {
        const r = els.previewBtn.getBoundingClientRect();
        els.previewMenu.style.top = Math.round(r.bottom + 6) + "px";
        els.previewMenu.style.right = Math.max(12, Math.round(window.innerWidth - r.right)) + "px";
        els.previewMenu.classList.add("open");
        els.previewBtn.setAttribute("aria-expanded", "true");
      } else {
        els.previewMenu.classList.remove("open");
        els.previewBtn.setAttribute("aria-expanded", "false");
      }
    });

    els.previewMenu.addEventListener("click", (e) => {
      const item = e.target.closest("[data-state]");
      if (!item) return;
      state.previewState = item.dataset.state;
      els.previewMenu.querySelectorAll("[data-state]").forEach((el) => {
        el.setAttribute("aria-checked", el === item ? "true" : "false");
      });
      els.previewMenu.classList.remove("open");
      els.previewBtn.setAttribute("aria-expanded", "false");
      closeMatchPopover();
      renderAll();
    });

    // Left Rail delegations (Doc switch, Outline jump, Zoom)
    els.leftRail.addEventListener("click", (e) => {
      const docBtn = e.target.closest("[data-doc-id]");
      if (docBtn) {
        state.activeDocId = docBtn.dataset.docId;
        state.activeSourceId = null;
        state.activeMatchId = null;
        state.activeGroupFilter = null;
        state.activeCorpusFilter = null;
        closeMatchPopover();
        closeMobileOverlays();
        renderAll();
        return;
      }
      const secBtn = e.target.closest("[data-jump-sec]");
      if (secBtn) {
        const target = $(secBtn.dataset.jumpSec);
        closeMobileOverlays();
        if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      const zoomBtn = e.target.closest("[data-zoom]");
      if (zoomBtn) {
        state.zoom = Number(zoomBtn.dataset.zoom);
        document.querySelectorAll(".zoom-opt").forEach((z) => {
          z.setAttribute("aria-pressed", z === zoomBtn ? "true" : "false");
        });
        els.paperSheet.setAttribute("data-zoom", String(state.zoom));
        requestAnimationFrame(() => renderMinimap(getActiveDoc(), computeDocumentMetrics(getActiveDoc())));
      }
    });

    // Canvas Delegations (Match click, Forensic mark click, Empty/Error recovery buttons)
    els.paperSheet.addEventListener("click", (e) => {
      const mark = e.target.closest(".match-span");
      if (mark) {
        e.stopPropagation();
        openMatchPopover(mark.dataset.matchId, mark);
        return;
      }
      if (e.target.closest("#forensic-mark")) {
        state.inspectorTab = "flags";
        updateInspectorTabButtons();
        renderAll();
        if (window.innerWidth <= 959) {
          els.inspectorPane.classList.add("sheet-open");
          els.drawerScrim.classList.add("open");
        }
        return;
      }
      if (e.target.closest("#btn-empty-upload")) {
        state.previewState = "normal";
        switchView("upload");
        renderAll();
        return;
      }
      if (e.target.closest("#btn-empty-sample") || e.target.closest("#btn-retry-error")) {
        state.previewState = "normal";
        syncPreviewMenuChecks();
        renderAll();
      }
    });

    els.paperSheet.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        const mark = e.target.closest(".match-span");
        if (mark) {
          e.preventDefault();
          openMatchPopover(mark.dataset.matchId, mark);
        }
      }
    });

    els.canvasScroll.addEventListener("scroll", () => {
      syncMinimapViewport();
      closeMatchPopover();
    }, { passive: true });

    // Minimap Clicks
    els.minimapRail.addEventListener("click", (e) => {
      const mBtn = e.target.closest("[data-minimap-match]");
      if (mBtn) {
        scrollToMatch(mBtn.dataset.minimapMatch, true);
        return;
      }
      if (e.target.closest("[data-minimap-forensic]")) {
        const f = $("forensic-mark");
        if (f) {
          f.scrollIntoView({ behavior: "smooth", block: "center" });
          f.classList.add("pulse");
          setTimeout(() => f.classList.remove("pulse"), 1400);
        }
      }
    });

    // Corpus Stacked Bar & Legend Filtering
    $("inspector-summary").addEventListener("click", (e) => {
      const el = e.target.closest("[data-corpus]");
      if (!el) return;
      const c = el.dataset.corpus;
      state.activeCorpusFilter = state.activeCorpusFilter === c ? null : c;
      renderAll();
    });

    // Inspector Sub-Tabs
    document.querySelectorAll(".insp-tab").forEach((t) => {
      t.addEventListener("click", () => {
        state.inspectorTab = t.dataset.itab;
        updateInspectorTabButtons();
        renderInspectorBody(getActiveDoc(), computeDocumentMetrics(getActiveDoc()));
      });
    });

    // Inspector Body Delegations
    els.inspectorBody.addEventListener("click", (e) => {
      const groupRow = e.target.closest("[data-group-id]");
      if (groupRow) {
        const g = groupRow.dataset.groupId;
        state.activeGroupFilter = state.activeGroupFilter === g ? null : g;
        renderAll();
        return;
      }
      if (e.target.closest("#btn-clear-insp-filters")) {
        state.activeGroupFilter = null;
        state.activeCorpusFilter = null;
        renderAll();
        return;
      }
      if (e.target.closest("#btn-jump-all-sources")) {
        state.inspectorTab = "sources";
        updateInspectorTabButtons();
        renderAll();
        return;
      }
      if (e.target.closest("#toggle-overlaps")) {
        state.showOverlaps = !state.showOverlaps;
        renderInspectorBody(getActiveDoc(), computeDocumentMetrics(getActiveDoc()));
        return;
      }
      const selSrc = e.target.closest("[data-select-source]");
      if (selSrc) {
        const sid = selSrc.dataset.selectSource;
        state.activeSourceId = state.activeSourceId === sid ? null : sid;
        renderAll();
        if (state.activeSourceId) {
          const doc = getActiveDoc();
          const metrics = computeDocumentMetrics(doc);
          const first = metrics.activeMatches.find((m) => m.sourceId === sid);
          if (first) scrollToMatch(first.matchId, false);
        }
        return;
      }
      const stepBtn = e.target.closest("[data-step-occ]");
      if (stepBtn) {
        stepSourceOccurrence(stepBtn.dataset.stepOcc, Number(stepBtn.dataset.dir));
        return;
      }
      const exBtn = e.target.closest("[data-exclude-source]");
      if (exBtn) {
        openExcludeModal(exBtn.dataset.excludeSource);
        return;
      }
      const restoreBtn = e.target.closest("[data-restore-source]");
      if (restoreBtn) {
        restoreSource(getActiveDoc().id, restoreBtn.dataset.restoreSource);
        return;
      }
      const filterToggle = e.target.closest("[data-filter]");
      if (filterToggle) {
        const key = filterToggle.dataset.filter;
        state.filters[key] = !state.filters[key];
        renderAll();
        return;
      }
      if (e.target.closest("#step-dec")) {
        state.filters.excludeSmallWords = Math.max(0, state.filters.excludeSmallWords - 2);
        renderAll();
        return;
      }
      if (e.target.closest("#step-inc")) {
        state.filters.excludeSmallWords = Math.min(40, state.filters.excludeSmallWords + 2);
        renderAll();
        return;
      }
      if (e.target.closest("#btn-jump-forensic")) {
        closeMobileOverlays();
        const f = $("forensic-mark");
        if (f) {
          f.scrollIntoView({ behavior: "smooth", block: "center" });
          f.classList.add("pulse");
          setTimeout(() => f.classList.remove("pulse"), 1600);
        }
      }
    });

    // Popover Buttons
    $("btn-close-popover").addEventListener("click", () => closeMatchPopover());
    $("pop-prev").addEventListener("click", () => stepSourceOccurrence(els.matchPopover.dataset.sourceId, -1));
    $("pop-next").addEventListener("click", () => stepSourceOccurrence(els.matchPopover.dataset.sourceId, 1));
    $("pop-exclude").addEventListener("click", () => openExcludeModal(els.matchPopover.dataset.sourceId));

    // Exclude Dialog
    els.excludeForm.addEventListener("submit", (e) => {
      e.preventDefault();
      confirmExcludeSource();
    });
    $("btn-cancel-exclude").addEventListener("click", () => els.excludeDialog.close());
    $("btn-cancel-exclude-x").addEventListener("click", () => els.excludeDialog.close());

    // Command Palette
    els.cmdInput.addEventListener("input", () => {
      cmdSelectedIndex = 0;
      renderCommandList(els.cmdInput.value);
    });
    els.cmdInput.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        cmdSelectedIndex = (cmdSelectedIndex + 1) % Math.max(1, cmdItems.length);
        renderCommandList(els.cmdInput.value);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        cmdSelectedIndex = (cmdSelectedIndex - 1 + Math.max(1, cmdItems.length)) % Math.max(1, cmdItems.length);
        renderCommandList(els.cmdInput.value);
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (cmdItems[cmdSelectedIndex]) {
          els.cmdDialog.close();
          cmdItems[cmdSelectedIndex].run();
        }
      }
    });
    els.cmdList.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cmd-idx]");
      if (!btn) return;
      const idx = Number(btn.dataset.cmdIdx);
      if (cmdItems[idx]) {
        els.cmdDialog.close();
        cmdItems[idx].run();
      }
    });
    els.cmdDialog.addEventListener("click", (e) => {
      if (e.target === els.cmdDialog) els.cmdDialog.close();
    });

    // Citations Filter & Search
    $("cite-filter-pills").addEventListener("click", (e) => {
      const pill = e.target.closest("[data-cfilter]");
      if (!pill) return;
      state.citationFilter = pill.dataset.cfilter;
      $("cite-filter-pills").querySelectorAll("[data-cfilter]").forEach((p) => {
        p.setAttribute("aria-pressed", p === pill ? "true" : "false");
      });
      renderCitations(getActiveDoc());
    });
    els.citeSearch.addEventListener("input", () => {
      state.citationSearch = els.citeSearch.value;
      renderCitations(getActiveDoc());
    });
    $("btn-reverify-citations").addEventListener("click", () => {
      showToast("Verifikasi silang DOI Crossref & OpenAlex diperbarui (0 anomali baru).");
    });

    // Upload & Live Scan Desk
    $("btn-load-sample-paste").addEventListener("click", () => {
      els.pasteTextarea.value = "Sistem deteksi kemiripan dokumen modern perlu memadukan sidik jari leksikal lokal dengan pemodelan semantik untuk mengidentifikasi parafrase akademik. Selain itu, perhitungan skor akhir wajib memakai algoritma penyatuan interval karakter agar kecocokan ganda dari beberapa repositori tidak membesarkan persentase secara keliru.";
      updatePasteWordCount();
    });
    els.pasteTextarea.addEventListener("input", updatePasteWordCount);
    $("btn-run-live-scan").addEventListener("click", () => runLiveScanSimulation());

    $("file-input-hidden").addEventListener("change", (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      els.pasteTitle.value = file.name;
      els.pasteTextarea.value = `Naskah ${file.name} berhasil diekstrak secara lokal. Pendekatan pembandingan tiga korpus ini memastikan setiap kutipan langsung dan rujukan ilmiah diaudit secara transparan tanpa menyimpan salinan permanen ke repositori publik.`;
      updatePasteWordCount();
      showToast(`Berkas "${file.name}" dimuat. Klik 'Pindai Naskah Sekarang'.`);
    });

    // Repository Policy Selector
    document.querySelectorAll('input[name="repo-policy"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        state.policy = radio.value;
        $("opt-no-repo").classList.toggle("selected", state.policy === "NO_REPOSITORY");
        $("opt-inst-repo").classList.toggle("selected", state.policy === "INSTITUTION_ONLY");
        renderTopbar(getActiveDoc(), computeDocumentMetrics(getActiveDoc()));
        showToast(state.policy === "NO_REPOSITORY" ? "Kebijakan diubah: No Repository (bawaan aman)." : "Kebijakan diubah: Repositori Khusus Institusi.");
      });
    });

    // Design System Test Toast
    $("btn-test-toast").addEventListener("click", () => {
      showToast("Contoh notifikasi audit dengan aksi urungkan.", "Urungkan", () => {
        showToast("Aksi berhasil diurungkan.");
      });
    });

    // Global Click-Outside & Keyboard Shortcuts
    document.addEventListener("click", (e) => {
      if (!e.target.closest("#preview-menu") && !e.target.closest("#btn-preview-menu")) {
        els.previewMenu.classList.remove("open");
        els.previewBtn.setAttribute("aria-expanded", "false");
      }
      if (!e.target.closest("#match-popover") && !e.target.closest(".match-span")) {
        closeMatchPopover();
      }
    });

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openCommandPalette();
        return;
      }
      if (e.key === "Escape") {
        closeMatchPopover();
        closeMobileOverlays();
        els.previewMenu.classList.remove("open");
        return;
      }
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (tag === "INPUT" || tag === "TEXTAREA" || els.excludeDialog.open || els.cmdDialog.open) return;

      if (state.activeView === "report") {
        if (e.key.toLowerCase() === "j") {
          e.preventDefault();
          stepGlobalMatch(1);
        } else if (e.key.toLowerCase() === "k") {
          e.preventDefault();
          stepGlobalMatch(-1);
        } else if (e.key.toLowerCase() === "e" && state.activeSourceId) {
          e.preventDefault();
          openExcludeModal(state.activeSourceId);
        }
      }
    });
  }

  function updateInspectorTabButtons() {
    document.querySelectorAll(".insp-tab").forEach((t) => {
      t.setAttribute("aria-selected", t.dataset.itab === state.inspectorTab ? "true" : "false");
    });
  }

  function syncPreviewMenuChecks() {
    els.previewMenu.querySelectorAll("[data-state]").forEach((el) => {
      el.setAttribute("aria-checked", el.dataset.state === state.previewState ? "true" : "false");
    });
  }

  function updatePasteWordCount() {
    const count = els.pasteTextarea.value.trim().split(/\s+/).filter(Boolean).length;
    els.pasteWordCount.textContent = `${count} kata`;
  }

  /* ------------------------------------------------------------------------
     13. Initialize Studio
     ------------------------------------------------------------------------ */
  bindEvents();
  setupHoldToDelete();
  renderAll();
})();

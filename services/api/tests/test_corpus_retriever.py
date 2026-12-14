"""Unit tests for Multi-Corpus Live Retriever v3.0 (OpenAlex, Crossref, DOAJ, OpenAIRE)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from verikarya_api.infrastructure import corpus_clients
from verikarya_api.infrastructure.corpus_parsers import (
    classify_scholarly_source,
    dedupe_corpus_candidates,
    parse_doaj_results,
    parse_openaire_results,
)


def test_parse_doaj_results_extracts_indonesian_sinta_journals() -> None:
    payload: dict[str, Any] = {
        "results": [
            {
                "id": "doaj-rec-1",
                "bibjson": {
                    "title": "Perancangan Sistem Informasi Berbasis Web Model Waterfall",
                    "abstract": (
                        "<p>Penelitian ini merancang aplikasi kolaborasi berbasis web "
                        "dengan metode Software Development Life Cycle Waterfall dan "
                        "pengujian Black Box Testing.</p>"
                    ),
                    "link": [
                        {
                            "type": "fulltext",
                            "url": "https://jurnal.polinema.ac.id/index.php/jip/article/view/495",
                        }
                    ],
                    "identifier": [{"type": "doi", "id": "10.33795/jip.v5i2.495"}],
                    "journal": {"title": "Jurnal Informatika Polinema", "country": "ID"},
                },
            },
            {
                "id": "doaj-rec-short",
                "bibjson": {
                    "title": "Too short",
                    "abstract": "",
                },
            },
        ]
    }
    parsed = parse_doaj_results(payload)
    assert len(parsed) == 1
    cand = parsed[0]
    assert cand.corpus_id.startswith("doaj-")
    assert cand.domain == "jurnal.polinema.ac.id"
    assert cand.source_category == "PUBLICATION"
    assert "<p>" not in cand.full_text
    assert "Software Development Life Cycle Waterfall" in cand.full_text


def test_parse_openaire_results_handles_dict_and_list_and_classifies_repositories() -> None:
    payload: dict[str, Any] = {
        "response": {
            "results": {
                "result": [
                    {
                        "metadata": {
                            "oaf:entity": {
                                "oaf:result": {
                                    "title": {
                                        "$": "Implementasi Sistem Informasi Repositori Skripsi"
                                    },
                                    "description": {
                                        "$": (
                                            "<jats:p>Perkembangan teknologi informasi mendorong "
                                            "pembangunan repositori tugas akhir berbasis web "
                                            "pada perguruan tinggi.</jats:p>"
                                        )
                                    },
                                    "children": {
                                        "instance": {
                                            "webresource": {
                                                "url": {
                                                    "$": "https://eprints.upj.ac.id/id/eprint/412/"
                                                }
                                            }
                                        }
                                    },
                                }
                            }
                        }
                    },
                    {
                        "metadata": {
                            "oaf:entity": {
                                "oaf:result": {
                                    "title": [
                                        {"$": "Analisis Fungsionalitas Aplikasi Pembelajaran"}
                                    ],
                                    "description": [
                                        {
                                            "$": (
                                                "Pengujian fungsional memakai Black Box Testing "
                                                "dengan skenario pengujian input data sistem."
                                            )
                                        }
                                    ],
                                    "pid": [{"@classid": "doi", "$": "10.38204/tematik.v9i1.895"}],
                                    "children": {
                                        "instance": [
                                            {
                                                "webresource": [
                                                    {
                                                        "url": {
                                                            "$": "https://media.neliti.com/media/publications/123.pdf"
                                                        }
                                                    }
                                                ]
                                            }
                                        ]
                                    },
                                }
                            }
                        }
                    },
                ]
            }
        }
    }
    parsed = parse_openaire_results(payload)
    assert len(parsed) == 2
    assert parsed[0].corpus_id.startswith("oaire-")
    assert parsed[0].domain == "eprints.upj.ac.id"
    assert parsed[0].source_category == "INTERNET"
    assert "<jats:p>" not in parsed[0].full_text

    assert parsed[1].domain == "media.neliti.com"
    assert parsed[1].source_category == "INTERNET"


def test_classify_indonesian_repository_domains_and_dedupe_cross_api() -> None:
    assert classify_scholarly_source("media.neliti.com", "", "article") == "INTERNET"
    assert classify_scholarly_source("kc.umn.ac.id", "repository", "dissertation") == "INTERNET"
    assert classify_scholarly_source("dspace.uii.ac.id", "", "") == "INTERNET"
    assert classify_scholarly_source("hdl.handle.net", "", "") == "INTERNET"
    assert classify_scholarly_source("ieeexplore.ieee.org", "journal", "article") == "PUBLICATION"

    # Cross-API duplicates (same domain + normalized title) must collapse cleanly
    cands = parse_doaj_results(
        {
            "results": [
                {
                    "bibjson": {
                        "title": "Sistem Informasi Akademik Berbasis Web",
                        "abstract": (
                            "Perancangan sistem informasi akademik berbasis web memakai "
                            "metodologi Waterfall dan pengujian Black Box Testing."
                        ),
                        "link": [{"url": "https://ejournal.unib.ac.id/paper/1"}],
                    }
                }
            ]
        }
    )
    dup_openaire = parse_openaire_results(
        {
            "response": {
                "results": {
                    "result": [
                        {
                            "metadata": {
                                "oaf:entity": {
                                    "oaf:result": {
                                        "title": {"$": "Sistem Informasi Akademik Berbasis Web"},
                                        "description": {
                                            "$": (
                                                "Perancangan sistem informasi akademik berbasis web "
                                                "memakai metodologi Waterfall dan pengujian Black Box Testing."
                                            )
                                        },
                                        "children": {
                                            "instance": {
                                                "webresource": {
                                                    "url": {
                                                        "$": "https://ejournal.unib.ac.id/paper/1"
                                                    }
                                                }
                                            }
                                        },
                                    }
                                }
                            }
                        }
                    ]
                }
            }
        }
    )
    deduped = dedupe_corpus_candidates(cands + dup_openaire)
    assert len(deduped) == 1


def test_fetch_live_tricorpus_v3_fetches_doaj_openaire_and_degrades_gracefully(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _allow_host(url: str, allowed_hosts: frozenset[str] | None = None) -> str:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
        assert allowed_hosts is not None and host in allowed_hosts
        return url

    monkeypatch.setattr(corpus_clients, "validate_outbound_url_async", _allow_host)

    seen_hosts: set[str] = set()

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        seen_hosts.add(host)
        if host == "doaj.org":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "bibjson": {
                                "title": "Penerapan Metode SDLC Waterfall pada Sistem Informasi",
                                "abstract": (
                                    "Penelitian ini mengembangkan aplikasi web memakai metode "
                                    "Software Development Life Cycle model Waterfall dan UML."
                                ),
                                "link": [{"url": "https://jurnal.polinema.ac.id/art/10"}],
                            }
                        }
                    ]
                },
            )
        if host == "api.openaire.eu":
            return httpx.Response(
                200,
                json={
                    "response": {
                        "results": {
                            "result": [
                                {
                                    "metadata": {
                                        "oaf:entity": {
                                            "oaf:result": {
                                                "title": {
                                                    "$": "Skripsi Aplikasi Gamifikasi Berbasis Web"
                                                },
                                                "description": {
                                                    "$": (
                                                        "Aplikasi pembelajaran kolaboratif berbasis "
                                                        "web dengan pendekatan gamifikasi dan pengujian "
                                                        "skenario input data sistem."
                                                    )
                                                },
                                                "children": {
                                                    "instance": {
                                                        "webresource": {
                                                            "url": {
                                                                "$": "https://repository.ub.ac.id/12345"
                                                            }
                                                        }
                                                    }
                                                },
                                            }
                                        }
                                    }
                                }
                            ]
                        }
                    }
                },
            )
        if host == "api.openalex.org":
            return httpx.Response(429, json={"error": "rate_limited"})
        if host == "api.crossref.org":
            return httpx.Response(200, json={"message": {"items": []}})
        return httpx.Response(200, json={"query": {"search": [], "pages": {}}})

    transport = httpx.MockTransport(handler)
    candidates, warnings = asyncio.run(
        corpus_clients.fetch_live_tricorpus_candidates(
            ["penerapan metode sdlc waterfall pada sistem informasi web"],
            ["waterfall"],
            enable_live=True,
            transport=transport,
        )
    )
    assert "doaj.org" in seen_hosts
    assert "api.openaire.eu" in seen_hosts
    assert len(candidates) == 2
    assert {c.source_category for c in candidates} == {"PUBLICATION", "INTERNET"}
    assert any("429" in w for w in warnings)


def test_parse_datacite_and_openalex_extract_oa_pdf_urls() -> None:
    from verikarya_api.infrastructure.corpus_parsers import (
        parse_datacite_items,
        parse_openalex_works,
    )

    dc_payload: dict[str, Any] = {
        "data": [
            {
                "id": "10.5281/zenodo.998877",
                "attributes": {
                    "doi": "10.5281/zenodo.998877",
                    "titles": [
                        {
                            "title": (
                                "Perancangan Aplikasi Pembelajaran Gamifikasi "
                                "Berbasis Web"
                            )
                        }
                    ],
                    "descriptions": [
                        {
                            "description": (
                                "<p>Penelitian ini menguji sistem pembelajaran "
                                "interaktif berbasis web menggunakan skenario "
                                "pengujian black box testing dan analisis UML.</p>"
                            )
                        }
                    ],
                    "url": "https://zenodo.org/records/998877",
                    "publisher": "Zenodo",
                    "types": {"resourceTypeGeneral": "Text"},
                },
            }
        ]
    }
    dc_cands = parse_datacite_items(dc_payload)
    assert len(dc_cands) == 1
    assert dc_cands[0].corpus_id.startswith("dc-")
    assert dc_cands[0].domain == "zenodo.org"
    assert dc_cands[0].source_category == "INTERNET"
    assert "black box testing" in dc_cands[0].full_text.lower()

    oa_payload: dict[str, Any] = {
        "results": [
            {
                "id": "https://openalex.org/W123456789",
                "display_name": "Pengembangan Sistem Informasi Akademik Metode Waterfall",
                "abstract_inverted_index": {
                    "Pengembangan": [0],
                    "sistem": [1],
                    "informasi": [2],
                    "akademik": [3],
                    "berbasis": [4],
                    "web": [5],
                    "menggunakan": [6],
                    "metode": [7],
                    "waterfall": [8],
                },
                "type": "article",
                "primary_location": {
                    "landing_page_url": "https://ejournal.itn.ac.id/jati/article/view/16708",
                    "pdf_url": "https://ejournal.itn.ac.id/jati/article/download/16708/8837",
                    "source": {"type": "journal"},
                },
            }
        ]
    }
    oa_cands = parse_openalex_works(oa_payload)
    assert len(oa_cands) == 1
    assert (
        oa_cands[0].oa_pdf_url
        == "https://ejournal.itn.ac.id/jati/article/download/16708/8837"
    )


def test_oa_pdf_hydrator_enriches_fulltext_caches_and_blocks_ssrf_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from reportlab.pdfgen import canvas as rl_canvas
    from similarity_core.models import CorpusCandidate

    from verikarya_api.infrastructure import oa_hydrator

    oa_hydrator.clear_hydration_cache()

    pdf_buf = io.BytesIO()
    c = rl_canvas.Canvas(pdf_buf)
    c.setFont("Helvetica", 11)
    c.drawString(
        72,
        740,
        "Skenario Pengujian Input Data Hasil Yang Diharapkan Black Box Testing "
        "Validasi Login Mahasiswa Universitas Nusantara",
    )
    c.drawString(
        72,
        715,
        "Metode Software Development Life Cycle Waterfall terdiri dari analisis "
        "kebutuhan perancangan implementasi serta pengujian sistem web.",
    )
    c.save()
    valid_pdf = pdf_buf.getvalue()

    async def _guard_public_only(
        url: str, allowed_hosts: frozenset[str] | None = None
    ) -> str:
        from urllib.parse import urlparse

        p = urlparse(url)
        if p.scheme != "https" or p.hostname in {
            "127.0.0.1",
            "localhost",
            "169.254.169.254",
        }:
            raise ValueError(f"Blocked SSRF target: {url}")
        return url

    monkeypatch.setattr(
        oa_hydrator, "validate_outbound_url_async", _guard_public_only
    )

    call_counts: dict[str, int] = {"ok": 0, "redir": 0, "huge": 0, "html": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "ejournal.valid.ac.id/paper.pdf" in url_str:
            call_counts["ok"] += 1
            return httpx.Response(
                200,
                content=valid_pdf,
                headers={"content-type": "application/pdf"},
            )
        if "evil.redirect.example/step1.pdf" in url_str:
            call_counts["redir"] += 1
            return httpx.Response(
                302, headers={"location": "https://127.0.0.1/internal.pdf"}
            )
        if "oversized.example/huge.pdf" in url_str:
            call_counts["huge"] += 1
            return httpx.Response(
                200,
                content=b"%PDF-1.7\n" + (b"A" * (oa_hydrator.MAX_PDF_BYTES + 65_536)),
                headers={"content-type": "application/pdf"},
            )
        if "html.example/login.pdf" in url_str:
            call_counts["html"] += 1
            return httpx.Response(
                200,
                content=b"<html><body>Login required</body></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404)

    cands = [
        CorpusCandidate(
            corpus_id="oa-ok",
            title="Valid OJS Paper",
            domain="ejournal.valid.ac.id",
            source_category="PUBLICATION",
            source_url="https://ejournal.valid.ac.id/view/1",
            full_text="Valid OJS Paper. Abstrak singkat saja.",
            oa_pdf_url="https://ejournal.valid.ac.id/paper.pdf",
        ),
        CorpusCandidate(
            corpus_id="oa-ssrf",
            title="Redirect SSRF Paper",
            domain="evil.redirect.example",
            source_category="INTERNET",
            source_url="https://evil.redirect.example/view/1",
            full_text="Redirect SSRF Paper. Abstrak awal tetap aman.",
            oa_pdf_url="https://evil.redirect.example/step1.pdf",
        ),
        CorpusCandidate(
            corpus_id="oa-huge",
            title="Oversized PDF Paper",
            domain="oversized.example",
            source_category="PUBLICATION",
            source_url="https://oversized.example/view/1",
            full_text="Oversized PDF Paper. Abstrak awal tidak berubah.",
            oa_pdf_url="https://oversized.example/huge.pdf",
        ),
        CorpusCandidate(
            corpus_id="oa-html",
            title="HTML Gate Paper",
            domain="html.example",
            source_category="INTERNET",
            source_url="https://html.example/view/1",
            full_text="HTML Gate Paper. Abstrak awal dipertahankan.",
            oa_pdf_url="https://html.example/login.pdf",
        ),
    ]

    transport = httpx.MockTransport(handler)
    enriched = asyncio.run(
        oa_hydrator.hydrate_open_access_candidates(cands, transport=transport)
    )
    by_id = {item.corpus_id: item for item in enriched}
    assert "Black Box Testing" in by_id["oa-ok"].full_text
    assert "Validasi Login Mahasiswa" in by_id["oa-ok"].full_text
    assert by_id["oa-ssrf"].full_text == "Redirect SSRF Paper. Abstrak awal tetap aman."
    assert by_id["oa-huge"].full_text == "Oversized PDF Paper. Abstrak awal tidak berubah."
    assert by_id["oa-html"].full_text == "HTML Gate Paper. Abstrak awal dipertahankan."
    assert call_counts["ok"] == 1

    # Second run must hit bounded LRU cache without refetching the valid PDF
    enriched_cached = asyncio.run(
        oa_hydrator.hydrate_open_access_candidates([cands[0]], transport=transport)
    )
    assert "Black Box Testing" in enriched_cached[0].full_text
    assert call_counts["ok"] == 1


def test_fetch_live_tricorpus_v4_queries_fulltext_datacite_and_full_wiki(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _allow_host(
        url: str, allowed_hosts: frozenset[str] | None = None
    ) -> str:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
        if allowed_hosts is not None:
            assert host in allowed_hosts
        return url

    monkeypatch.setattr(corpus_clients, "validate_outbound_url_async", _allow_host)

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        host = request.url.host
        if host == "api.datacite.org":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "10.5281/zenodo.777",
                            "attributes": {
                                "doi": "10.5281/zenodo.777",
                                "titles": [
                                    {
                                        "title": (
                                            "Repositori DataCite Pengujian Sistem "
                                            "Informasi Berbasis Web"
                                        )
                                    }
                                ],
                                "descriptions": [
                                    {
                                        "description": (
                                            "Pengujian fungsional sistem informasi "
                                            "menggunakan skenario input data dan hasil "
                                            "yang diharapkan."
                                        )
                                    }
                                ],
                                "url": "https://zenodo.org/records/777",
                                "publisher": "Zenodo",
                            },
                        }
                    ]
                },
            )
        if host == "id.wikipedia.org" and "prop=extracts" in str(request.url):
            assert "exintro=1" not in str(request.url)
            assert "exchars=10000" in str(request.url)
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "42": {
                                "title": "Waterfall",
                                "extract": (
                                    "Model air terjun adalah metode pengembangan "
                                    "perangkat lunak berurutan yang terdiri dari "
                                    "analisis kebutuhan perancangan implementasi "
                                    "verifikasi dan pemeliharaan sistem."
                                ),
                            }
                        }
                    }
                },
            )
        if host == "id.wikipedia.org" and "list=search" in str(request.url):
            return httpx.Response(
                200, json={"query": {"search": [{"pageid": 42}]}}
            )
        return httpx.Response(
            200,
            json={
                "results": [],
                "message": {"items": []},
                "response": {"results": {"result": []}},
                "query": {"search": [], "pages": {}},
            },
        )

    transport = httpx.MockTransport(handler)
    candidates, _ = asyncio.run(
        corpus_clients.fetch_live_tricorpus_candidates(
            ["skenario pengujian input data hasil yang diharapkan black box"],
            ["waterfall"],
            enable_live=True,
            enable_oa_hydration=False,
            transport=transport,
        )
    )
    assert any("api.datacite.org/dois?" in u for u in seen_urls)
    assert any("fulltext.search" in u for u in seen_urls)
    assert any(c.corpus_id.startswith("dc-") for c in candidates)
    assert any(c.corpus_id == "wiki-id-42" for c in candidates)


def test_compact_keywords_and_europepmc_parser_and_429_circuit_breaker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from verikarya_api.infrastructure.corpus_parsers import parse_europepmc_results

    compact = corpus_clients._compact_keywords(
        "Transformasi pendidikan menuntut pergeseran paradigma pembelajaran kolaboratif gamifikasi",
        max_words=3,
    )
    assert len(compact.split()) == 3
    assert "transformasi" in compact

    epmc_parsed = parse_europepmc_results(
        {
            "resultList": {
                "result": [
                    {
                        "title": "Gamification and Peer Tutoring in Collaborative Learning",
                        "abstractText": (
                            "This empirical study investigates student engagement and "
                            "collaborative peer tutoring outcomes using token gamification."
                        ),
                        "doi": "10.3389/fpsyg.2025.1525192",
                        "pmcid": "PMC9999999",
                        "pubType": "journal article",
                        "fullTextUrlList": {
                            "fullTextUrl": [
                                {
                                    "url": "https://europepmc.org/articles/PMC9999999?pdf=render",
                                    "documentStyle": "pdf",
                                    "availability": "Open access",
                                }
                            ]
                        },
                    }
                ]
            }
        }
    )
    assert len(epmc_parsed) == 1
    assert epmc_parsed[0].corpus_id.startswith("epmc-")
    assert epmc_parsed[0].oa_pdf_url == "https://europepmc.org/articles/PMC9999999?pdf=render"

    async def _allow_host(url: str, allowed_hosts: frozenset[str] | None = None) -> str:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
        assert allowed_hosts is not None and host in allowed_hosts
        return url

    monkeypatch.setattr(corpus_clients, "validate_outbound_url_async", _allow_host)

    oa_calls = 0
    seen_epmc = False
    seen_cited_dc = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal oa_calls, seen_epmc, seen_cited_dc
        host = request.url.host
        if host == "api.openalex.org":
            oa_calls += 1
            return httpx.Response(429, headers={"Retry-After": "72000"}, json={"error": "Rate limit"})
        if host == "www.ebi.ac.uk":
            seen_epmc = True
            return httpx.Response(
                200,
                json={
                    "resultList": {
                        "result": [
                            {
                                "title": "Gamification Collaborative Learning Platforms",
                                "abstractText": (
                                    "Collaborative peer support platforms with gamified tokens "
                                    "improve voluntary academic participation across cohorts."
                                ),
                                "doi": "10.1000/epmc.1",
                                "pubType": "journal article",
                            }
                        ]
                    }
                },
            )
        if host == "api.datacite.org" and "/dois/10.5281%2Fzenodo.16534145" in str(request.url):
            seen_cited_dc = True
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "10.5281/zenodo.16534145",
                        "attributes": {
                            "doi": "10.5281/zenodo.16534145",
                            "titles": [{"title": "Peer Tutoring Digital Library Study"}],
                            "descriptions": [
                                {
                                    "description": (
                                        "Empirical evaluation of peer tutoring and digital library "
                                        "adoption in secondary international curriculum schools."
                                    )
                                }
                            ],
                            "url": "https://zenodo.org/records/16534145",
                        },
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "results": [],
                "data": [],
                "message": {"items": []},
                "response": {"results": {"result": []}},
                "query": {"search": [], "pages": {}},
            },
        )

    queries = [f"gamifikasi pembelajaran kolaboratif siswa topik {i}" for i in range(10)]
    cands, warns = asyncio.run(
        corpus_clients.fetch_live_tricorpus_candidates(
            queries,
            [],
            cited_dois=["10.5281/zenodo.16534145"],
            enable_live=True,
            enable_oa_hydration=False,
            transport=httpx.MockTransport(handler),
        )
    )
    assert seen_epmc is True
    assert seen_cited_dc is True
    assert oa_calls <= 4  # circuit-breaker prevents firing all 20 OpenAlex requests
    assert any(c.corpus_id.startswith("epmc-") for c in cands)
    assert any(c.corpus_id.startswith("dc-") for c in cands)
    assert any("OpenAlex" in w for w in warns)


def test_citation_verifier_routes_zenodo_to_datacite_and_survives_crossref_429() -> None:
    from citation_auditor.extractor import ExtractedCitation
    from citation_auditor.verifier import verify_citations

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "api.crossref.org":
            return httpx.Response(429, text="Too Many Requests")
        if host == "api.datacite.org" and "10.5281%2Fzenodo.16534145" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "attributes": {
                            "titles": [{"title": "Peer Tutoring Gamification Framework"}],
                            "publicationYear": 2025,
                        }
                    }
                },
            )
        return httpx.Response(404)

    cites = [
        ExtractedCitation(
            raw_reference="Maraganas, J. (2025). Peer Tutoring Gamification Framework. https://doi.org/10.5281/zenodo.16534145",
            doi="10.5281/zenodo.16534145",
            claimed_year=2025,
        ),
        ExtractedCitation(
            raw_reference="Author, B. (2024). Some Crossref Article Title Here. https://doi.org/10.4018/IJISMD.332865",
            doi="10.4018/IJISMD.332865",
            claimed_year=2024,
        ),
    ]
    res = asyncio.run(
        verify_citations(
            cites,
            enable_live_http=True,
            transport=httpx.MockTransport(handler),
        )
    )
    assert len(res) == 2
    assert res[0].status == "verified"
    assert "DataCite" in res[0].evidence
    # Crossref 429 must NOT emit a false-positive DOI Tidak Ditemukan
    assert res[1].status == "manual_review"


def test_v5_parsers_core_semantic_scholar_arxiv_and_serper() -> None:
    from verikarya_api.infrastructure.corpus_parsers import (
        parse_arxiv_atom,
        parse_core_results,
        parse_semantic_scholar_results,
        parse_web_search_items,
    )

    core = parse_core_results(
        {
            "results": [
                {
                    "id": 9901,
                    "title": "Implementasi Sistem Informasi Kampus Berbasis Web",
                    "abstract": "Abstrak singkat.",
                    "fullText": (
                        "Pengembangan sistem informasi kampus berbasis web menggunakan "
                        "metode Waterfall dan pengujian Black Box Testing secara penuh."
                    ),
                    "downloadUrl": "https://kc.umn.ac.id/1234/1/fulltext.pdf",
                    "documentType": "thesis",
                }
            ]
        }
    )
    assert len(core) == 1
    assert core[0].corpus_id.startswith("core-")
    assert core[0].domain == "kc.umn.ac.id"
    assert core[0].source_category == "INTERNET"
    assert core[0].oa_pdf_url == "https://kc.umn.ac.id/1234/1/fulltext.pdf"
    assert "Black Box Testing" in core[0].full_text

    s2 = parse_semantic_scholar_results(
        {
            "data": [
                {
                    "paperId": "abc123",
                    "title": "Hybrid Plagiarism Detection in Bilingual Theses",
                    "abstract": (
                        "This paper evaluates winnowing and lexical alignment across "
                        "Indonesian and English undergraduate theses."
                    ),
                    "openAccessPdf": {"url": "https://journals.example.org/p.pdf"},
                    "externalIds": {"DOI": "10.1000/s2.123"},
                    "publicationTypes": ["JournalArticle"],
                }
            ]
        }
    )
    assert len(s2) == 1
    assert s2[0].corpus_id.startswith("s2-")
    assert s2[0].oa_pdf_url == "https://journals.example.org/p.pdf"

    arxiv = parse_arxiv_atom(
        """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <id>http://arxiv.org/abs/2501.00001v1</id>
            <title>Benchmarking AI Writing Detectors on Academic Prose</title>
            <summary>We evaluate precision and false positive rates of modern AI
            text classifiers on scientific manuscripts.</summary>
            <link title="pdf" href="http://arxiv.org/pdf/2501.00001v1" type="application/pdf"/>
          </entry>
        </feed>"""
    )
    assert len(arxiv) == 1
    assert arxiv[0].corpus_id.startswith("arxiv-")
    assert arxiv[0].oa_pdf_url == "https://arxiv.org/pdf/2501.00001v1"

    serper = parse_web_search_items(
        [
            {
                "title": "Bab II Landasan Teori - Repository UMN",
                "link": "https://kc.umn.ac.id/5512/2/BAB_II.pdf",
                "snippet": (
                    "Software Development Life Cycle adalah kerangka kerja "
                    "pengembangan perangkat lunak terstruktur."
                ),
            }
        ],
        provider_prefix="serper",
        url_key="link",
        title_key="title",
        snippet_key="snippet",
    )
    assert len(serper) == 1
    assert serper[0].oa_pdf_url == "https://kc.umn.ac.id/5512/2/BAB_II.pdf"


def test_stage_1c_html_hydrator_extracts_prose_and_blocks_ssrf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from similarity_core.models import CorpusCandidate

    from verikarya_api.infrastructure import oa_hydrator

    oa_hydrator.clear_hydration_cache()

    async def _guard(url: str, allowed_hosts: frozenset[str] | None = None) -> str:
        from urllib.parse import urlparse

        if urlparse(url).hostname in {"127.0.0.1", "localhost"}:
            raise ValueError("SSRF blocked")
        return url

    monkeypatch.setattr(oa_hydrator, "validate_outbound_url_async", _guard)

    para = (
        "Implementasi sistem informasi manajemen berbasis web dengan metode "
        "waterfall dan pengujian black box testing untuk validasi fungsionalitas. "
    )
    html_page = (
        "<html><head><style>.x{color:red}</style><script>alert(1)</script></head>"
        "<body><nav>Menu Utama</nav><main><p>"
        + (para * 5)
        + "</p></main><footer>Copyright</footer></body></html>"
    ).encode("utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if "repository.uin-suska.ac.id" in str(request.url):
            return httpx.Response(
                200,
                content=html_page,
                headers={"content-type": "text/html; charset=utf-8"},
            )
        if "ssrf.example" in str(request.url):
            return httpx.Response(
                302, headers={"location": "https://127.0.0.1/secret"}
            )
        return httpx.Response(404)

    cands = [
        CorpusCandidate(
            corpus_id="web-1",
            title="Skripsi UIN",
            domain="repository.uin-suska.ac.id",
            source_category="INTERNET",
            source_url="https://repository.uin-suska.ac.id/101/",
            full_text="Skripsi UIN. Snippet pendek saja.",
        ),
        CorpusCandidate(
            corpus_id="web-ssrf",
            title="SSRF Host",
            domain="ssrf.example",
            source_category="INTERNET",
            source_url="https://ssrf.example/redir",
            full_text="SSRF Host. Snippet awal tetap.",
        ),
    ]
    enriched = asyncio.run(
        oa_hydrator.hydrate_web_html_candidates(
            cands, transport=httpx.MockTransport(handler)
        )
    )
    by_id = {c.corpus_id: c for c in enriched}
    assert "black box testing" in by_id["web-1"].full_text.lower()
    assert "alert(1)" not in by_id["web-1"].full_text
    assert "Menu Utama" not in by_id["web-1"].full_text
    assert by_id["web-ssrf"].full_text == "SSRF Host. Snippet awal tetap."

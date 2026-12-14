"""Curated seed registry of public Indonesian university OAI-PMH 2.0 endpoints."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OaiSeedRepository:
    """Verified public Indonesian institutional repository OAI-PMH endpoint."""

    name: str
    domain: str
    oai_base_url: str
    software_type: str


INDONESIA_OAI_SEEDS: tuple[OaiSeedRepository, ...] = (
    OaiSeedRepository(
        name="Repositori Universitas Gadjah Mada (ETD UGM)",
        domain="etd.repository.ugm.ac.id",
        oai_base_url="https://etd.repository.ugm.ac.id/oai",
        software_type="custom",
    ),
    OaiSeedRepository(
        name="Universitas Indonesia Library (UI-ana)",
        domain="lib.ui.ac.id",
        oai_base_url="https://lib.ui.ac.id/oai",
        software_type="custom",
    ),
    OaiSeedRepository(
        name="ITS Repository (Institut Teknologi Sepuluh Nopember)",
        domain="repository.its.ac.id",
        oai_base_url="https://repository.its.ac.id/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="IPB University Scientific Repository",
        domain="repository.ipb.ac.id",
        oai_base_url="https://repository.ipb.ac.id/oai/request",
        software_type="dspace",
    ),
    OaiSeedRepository(
        name="Universitas Diponegoro Institutional Repository",
        domain="eprints.undip.ac.id",
        oai_base_url="https://eprints.undip.ac.id/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="Universitas Airlangga Repository",
        domain="repository.unair.ac.id",
        oai_base_url="https://repository.unair.ac.id/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="Universitas Brawijaya Repository",
        domain="repository.ub.ac.id",
        oai_base_url="https://repository.ub.ac.id/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="Universitas Hasanuddin Repository",
        domain="repository.unhas.ac.id",
        oai_base_url="https://repository.unhas.ac.id/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="Universitas Sebelas Maret Digital Library",
        domain="digilib.uns.ac.id",
        oai_base_url="https://digilib.uns.ac.id/oai",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="Universitas Pendidikan Indonesia Repository",
        domain="repository.upi.edu",
        oai_base_url="https://repository.upi.edu/cgi/oai2",
        software_type="eprints",
    ),
    OaiSeedRepository(
        name="UIN Syarif Hidayatullah Jakarta Repository",
        domain="repository.uinjkt.ac.id",
        oai_base_url="https://repository.uinjkt.ac.id/dspace-oai/request",
        software_type="dspace",
    ),
    OaiSeedRepository(
        name="Universitas Muhammadiyah Yogyakarta Repository",
        domain="repository.umy.ac.id",
        oai_base_url="https://repository.umy.ac.id/oai/request",
        software_type="dspace",
    ),
)

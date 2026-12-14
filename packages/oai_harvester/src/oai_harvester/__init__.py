"""VeriKarya OAI-PMH 2.0 institutional repository harvester & UU Hak Cipta chunker."""

from .async_client import (
    OaiHarvestedRecord,
    OaiHarvesterClient,
    parse_oai_identify_xml,
    parse_oai_list_records_xml,
)
from .chunker import (
    CorpusChunkSpec,
    LicenseClass,
    chunk_text_for_corpus,
    classify_license_from_rights,
)
from .seed_indonesia import INDONESIA_OAI_SEEDS, OaiSeedRepository

__all__ = [
    "CorpusChunkSpec",
    "INDONESIA_OAI_SEEDS",
    "LicenseClass",
    "OaiHarvestedRecord",
    "OaiHarvesterClient",
    "OaiSeedRepository",
    "chunk_text_for_corpus",
    "classify_license_from_rights",
    "parse_oai_identify_xml",
    "parse_oai_list_records_xml",
]

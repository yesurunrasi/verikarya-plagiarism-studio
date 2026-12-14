"""VeriKarya External Commercial Plagiarism Provider Adapters (Copyleaks, DrillBit)."""

from .copyleaks_v3 import COPYLEAKS_ALLOWED_HOSTS, CopyleaksV3Adapter
from .drillbit_v1 import DEFAULT_DRILLBIT_BASE, DrillBitV1Adapter
from .port import (
    ExternalNormalizedResult,
    ExternalProviderCode,
    ExternalSourceHit,
    ExternalSubmissionHandle,
    SimilarityProviderPort,
)

__all__ = [
    "COPYLEAKS_ALLOWED_HOSTS",
    "CopyleaksV3Adapter",
    "DEFAULT_DRILLBIT_BASE",
    "DrillBitV1Adapter",
    "ExternalNormalizedResult",
    "ExternalProviderCode",
    "ExternalSourceHit",
    "ExternalSubmissionHandle",
    "SimilarityProviderPort",
]

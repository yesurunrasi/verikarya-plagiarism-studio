"""Turnitin-aligned high-contrast source highlight & badge palette (zero violet)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceColorSpec:
    """Color triplet for a ranked primary source in PDF annotations & overview."""

    badge_hex: str
    highlight_bg_hex: str
    text_ink_hex: str


# 5 crisp non-violet Turnitin-authentic editorial hues cycling for ranks 1..N
TURNITIN_PDF_PALETTE: tuple[SourceColorSpec, ...] = (
    SourceColorSpec(
        badge_hex="#CB1476", highlight_bg_hex="#FEDCE7", text_ink_hex="#6C083C"
    ),
    SourceColorSpec(
        badge_hex="#225EC6", highlight_bg_hex="#D6E5FB", text_ink_hex="#10326D"
    ),
    SourceColorSpec(
        badge_hex="#007546", highlight_bg_hex="#C1ECDF", text_ink_hex="#004428"
    ),
    SourceColorSpec(
        badge_hex="#B85D00", highlight_bg_hex="#FDE8CC", text_ink_hex="#633100"
    ),
    SourceColorSpec(
        badge_hex="#006D77", highlight_bg_hex="#C9F0F2", text_ink_hex="#003B40"
    ),
)


def color_for_rank(rank: int) -> SourceColorSpec:
    """Return deterministic palette spec for 1-based source rank."""
    return TURNITIN_PDF_PALETTE[(max(1, rank) - 1) % len(TURNITIN_PDF_PALETTE)]


def category_display_name(source_category: str) -> str:
    """Standard category display labels for PDF reports."""
    if source_category == "INTERNET":
        return "Internet Source"
    if source_category == "PUBLICATION":
        return "Publication"
    return "Student Paper"


def integrity_category_label(source_category: str) -> str:
    """Official Turnitin Integrity Overview Top Sources category labels."""
    if source_category == "INTERNET":
        return "Internet"
    if source_category == "PUBLICATION":
        return "Publication"
    return "Submitted works"

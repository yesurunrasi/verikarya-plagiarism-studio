"""Stage 0 anti-evasion forensic scanner: homoglyphs, zero-width & bidi chars."""

from __future__ import annotations

import re
import unicodedata

from .models import ForensicFlag

MAX_FORENSIC_FLAGS = 200

# Cyrillic & Greek visual lookalikes substituted into Latin academic words
CONFUSABLE_TO_LATIN: dict[str, tuple[str, str]] = {
    "\u0430": ("a", "Cyrillic Small Letter A"),
    "\u0410": ("A", "Cyrillic Capital Letter A"),
    "\u0412": ("B", "Cyrillic Capital Letter Ve"),
    "\u0435": ("e", "Cyrillic Small Letter Ie"),
    "\u0415": ("E", "Cyrillic Capital Letter Ie"),
    "\u041a": ("K", "Cyrillic Capital Letter Ka"),
    "\u041c": ("M", "Cyrillic Capital Letter Em"),
    "\u041d": ("H", "Cyrillic Capital Letter En"),
    "\u043e": ("o", "Cyrillic Small Letter O"),
    "\u041e": ("O", "Cyrillic Capital Letter O"),
    "\u0440": ("p", "Cyrillic Small Letter Er"),
    "\u0420": ("P", "Cyrillic Capital Letter Er"),
    "\u0441": ("c", "Cyrillic Small Letter Es"),
    "\u0421": ("C", "Cyrillic Capital Letter Es"),
    "\u0422": ("T", "Cyrillic Capital Letter Te"),
    "\u0443": ("y", "Cyrillic Small Letter U"),
    "\u0445": ("x", "Cyrillic Small Letter Ha"),
    "\u0425": ("X", "Cyrillic Capital Letter Ha"),
    "\u0456": ("i", "Cyrillic Small Letter Byelorussian-Ukrainian I"),
    "\u0406": ("I", "Cyrillic Capital Letter Byelorussian-Ukrainian I"),
    "\u0455": ("s", "Cyrillic Small Letter Dze"),
    "\u0458": ("j", "Cyrillic Small Letter Je"),
    "\u04bb": ("h", "Cyrillic Small Letter Shha"),
    "\u03b1": ("a", "Greek Small Letter Alpha"),
    "\u0391": ("A", "Greek Capital Letter Alpha"),
    "\u0392": ("B", "Greek Capital Letter Beta"),
    "\u0395": ("E", "Greek Capital Letter Epsilon"),
    "\u0397": ("H", "Greek Capital Letter Eta"),
    "\u0399": ("I", "Greek Capital Letter Iota"),
    "\u039a": ("K", "Greek Capital Letter Kappa"),
    "\u039c": ("M", "Greek Capital Letter Mu"),
    "\u039d": ("N", "Greek Capital Letter Nu"),
    "\u03bf": ("o", "Greek Small Letter Omicron"),
    "\u039f": ("O", "Greek Capital Letter Omicron"),
    "\u03a1": ("P", "Greek Capital Letter Rho"),
    "\u03a4": ("T", "Greek Capital Letter Tau"),
    "\u03a7": ("X", "Greek Capital Letter Chi"),
}

ZERO_WIDTH_CHARS: dict[str, str] = {
    "\u200b": "Zero Width Space",
    "\u200c": "Zero Width Non-Joiner",
    "\u200d": "Zero Width Joiner",
    "\u2060": "Word Joiner",
    "\u034f": "Combining Grapheme Joiner",
    "\ufeff": "Zero Width No-Break Space (BOM)",
    "\u00ad": "Soft Hyphen",
}

BIDI_CONTROL_CHARS: set[str] = {
    "\u200e",
    "\u200f",
    "\u061c",
    "\u202a",
    "\u202b",
    "\u202c",
    "\u202d",
    "\u202e",
    "\u2066",
    "\u2067",
    "\u2068",
    "\u2069",
}

_WORD_RE = re.compile(r"\S+")
_ALPHA_STEM_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u0370-\u03FF\u0400-\u04FF]+")


def fold_confusables(text: str) -> str:
    """Replace confusable homoglyphs and strip invisible zero-width/bidi chars."""
    out: list[str] = []
    for ch in text:
        if ch in ZERO_WIDTH_CHARS or ch in BIDI_CONTROL_CHARS:
            continue
        mapped = CONFUSABLE_TO_LATIN.get(ch)
        out.append(mapped[0] if mapped else ch)
    return unicodedata.normalize("NFKC", "".join(out))


def _is_predominantly_latin(text: str) -> bool:
    latin = 0
    other = 0
    for ch in text[:4000]:
        if not ch.isalpha():
            continue
        if "LATIN" in unicodedata.name(ch, ""):
            latin += 1
        else:
            other += 1
    return latin >= 10 and latin >= other * 3


def detect_forensic_flags(raw_text: str) -> list[ForensicFlag]:
    """Scan raw text before normalization in O(N) time with bounded flag output."""
    flags: list[ForensicFlag] = []
    seen_positions: set[int] = set()
    doc_is_latin = _is_predominantly_latin(raw_text)

    for match in _WORD_RE.finditer(raw_text):
        if len(flags) >= MAX_FORENSIC_FLAGS:
            break
        word = match.group(0)
        word_start = match.start()
        folded_cache: str | None = None

        def _folded_word(w: str = word) -> str:
            nonlocal folded_cache
            if folded_cache is None:
                folded_cache = fold_confusables(w)[:80]
            return folded_cache

        # Build stripped view preserving original offsets so mid-word ZW chars
        # cannot split a word to suppress homoglyph detection.
        visible_chars: list[str] = []
        visible_offsets: list[int] = []

        for idx, ch in enumerate(word):
            abs_pos = word_start + idx
            if ch in BIDI_CONTROL_CHARS:
                if abs_pos not in seen_positions and len(flags) < MAX_FORENSIC_FLAGS:
                    seen_positions.add(abs_pos)
                    cp = f"U+{ord(ch):04X}"
                    flags.append(
                        ForensicFlag(
                            flag_type="BIDI_OVERRIDE",
                            severity="HIGH",
                            word=_folded_word(),
                            char_offset=abs_pos,
                            bad_char=cp,
                            bad_codepoint=f"{cp} (Bidirectional Control)",
                            expected_char="",
                            expected_codepoint="None",
                            description=(
                                f"Terdeteksi karakter kontrol arah teks ({cp}) "
                                "yang dapat memanipulasi urutan pembacaan."
                            ),
                        )
                    )
            elif ch in ZERO_WIDTH_CHARS:
                if abs_pos not in seen_positions and len(flags) < MAX_FORENSIC_FLAGS:
                    seen_positions.add(abs_pos)
                    cp = f"U+{ord(ch):04X}"
                    name = ZERO_WIDTH_CHARS[ch]
                    fw = _folded_word()
                    flags.append(
                        ForensicFlag(
                            flag_type="ZERO_WIDTH",
                            severity="HIGH",
                            word=fw,
                            char_offset=abs_pos,
                            bad_char=cp,
                            bad_codepoint=f"{cp} ({name})",
                            expected_char="",
                            expected_codepoint="None",
                            description=(
                                f"Ditemukan karakter tak terlihat {cp} ({name}) "
                                f"di dalam kata '{fw}'."
                            ),
                        )
                    )
            else:
                visible_chars.append(ch)
                visible_offsets.append(abs_pos)

        if len(flags) >= MAX_FORENSIC_FLAGS or not visible_chars:
            continue

        visible_word = "".join(visible_chars)
        for stem_match in _ALPHA_STEM_RE.finditer(visible_word):
            if len(flags) >= MAX_FORENSIC_FLAGS:
                break
            stem = stem_match.group(0)
            has_latin = any("LATIN" in unicodedata.name(c, "") for c in stem)
            all_confusable_word = (
                doc_is_latin
                and len(stem) >= 2
                and all(c in CONFUSABLE_TO_LATIN for c in stem)
            )
            if not has_latin and not all_confusable_word:
                continue
            clean_word = fold_confusables(stem)[:80]
            base_idx = stem_match.start()
            for s_idx, ch in enumerate(stem):
                if len(flags) >= MAX_FORENSIC_FLAGS:
                    break
                if ch not in CONFUSABLE_TO_LATIN:
                    continue
                abs_pos = visible_offsets[base_idx + s_idx]
                if abs_pos in seen_positions:
                    continue
                seen_positions.add(abs_pos)
                expected, bad_name = CONFUSABLE_TO_LATIN[ch]
                bad_cp = f"U+{ord(ch):04X} ({bad_name})"
                exp_cp = f"U+{ord(expected):04X} (Latin Letter {expected.upper()})"
                flags.append(
                    ForensicFlag(
                        flag_type="HOMOGLYPH",
                        severity="HIGH",
                        word=clean_word,
                        char_offset=abs_pos,
                        bad_char=ch,
                        bad_codepoint=bad_cp,
                        expected_char=expected,
                        expected_codepoint=exp_cp,
                        description=(
                            f"Substitusi glif aksara asing ({bad_cp}) pada kata "
                            f"'{clean_word}' dapat mengelabui indeks leksikal."
                        ),
                    )
                )

    flags.sort(key=lambda f: f.char_offset)
    return flags

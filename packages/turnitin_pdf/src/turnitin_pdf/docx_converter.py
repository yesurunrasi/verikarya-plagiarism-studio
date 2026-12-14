"""Isolated DOCX-to-PDF converter for 1:1 Mode B Turnitin PDF overlay exports."""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_DOCX_BYTES = 50_000_000
MAX_CACHE_ITEMS = 8
DEFAULT_CONVERT_TIMEOUT_S = 45.0

_DOCX_PDF_CACHE: OrderedDict[str, bytes] = OrderedDict()
_DOCX_CACHE_LOCK = threading.Lock()

_WIN_WORD_PS_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "$word = New-Object -ComObject Word.Application; "
    "$word.Visible = $false; "
    "$word.DisplayAlerts = 0; "
    "$doc = $null; "
    "try { "
    "  $doc = $word.Documents.Open($env:VK_DOCX_IN, $false, $true); "
    "  $doc.SaveAs([ref]$env:VK_PDF_OUT, [ref]17); "
    "} finally { "
    "  if ($null -ne $doc) { $doc.Close($false) }; "
    "  $word.Quit(); "
    "}"
)


def clear_docx_pdf_cache() -> None:
    """Clear bounded LRU cache of converted DOCX->PDF documents."""
    with _DOCX_CACHE_LOCK:
        _DOCX_PDF_CACHE.clear()


def _find_soffice_executable() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "win32":
        for candidate in (
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ):
            if Path(candidate).is_file():
                return candidate
    return None


def _convert_via_soffice(
    soffice_bin: str,
    src_docx: Path,
    tmp_dir: Path,
    timeout_seconds: float,
) -> bytes | None:
    cmd = [
        soffice_bin,
        "--headless",
        "--norestore",
        "--nolockcheck",
        "--convert-to",
        "pdf",
        "--outdir",
        str(tmp_dir),
        str(src_docx),
    ]
    proc = subprocess.run(  # noqa: S603
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    if proc.returncode != 0:
        logger.debug("LibreOffice conversion failed (rc=%s)", proc.returncode)
        return None
    out_pdf = tmp_dir / f"{src_docx.stem}.pdf"
    if not out_pdf.is_file():
        return None
    data = out_pdf.read_bytes()
    return data if data.startswith(b"%PDF-") else None


def _convert_via_windows_word_com(
    src_docx: Path,
    out_pdf: Path,
    timeout_seconds: float,
) -> bytes | None:
    ps_bin = shutil.which("powershell.exe") or shutil.which("powershell")
    if not ps_bin:
        return None
    env = os.environ.copy()
    env["VK_DOCX_IN"] = str(src_docx)
    env["VK_PDF_OUT"] = str(out_pdf)
    cmd = [
        ps_bin,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        _WIN_WORD_PS_SCRIPT,
    ]
    proc = subprocess.run(  # noqa: S603
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        env=env,
        check=False,
    )
    if proc.returncode != 0 or not out_pdf.is_file():
        logger.debug("Windows Word COM conversion failed (rc=%s)", proc.returncode)
        return None
    data = out_pdf.read_bytes()
    return data if data.startswith(b"%PDF-") else None


def convert_docx_bytes_to_pdf_bytes(
    docx_bytes: bytes,
    *,
    enabled: bool = True,
    timeout_seconds: float = DEFAULT_CONVERT_TIMEOUT_S,
) -> bytes | None:
    """Convert DOCX bytes into PDF bytes in an isolated temp dir, else None."""
    if not enabled:
        return None
    if not docx_bytes or len(docx_bytes) > MAX_DOCX_BYTES:
        return None
    if not docx_bytes.startswith(b"PK\x03\x04"):
        return None

    digest = hashlib.sha256(docx_bytes).hexdigest()
    with _DOCX_CACHE_LOCK:
        cached = _DOCX_PDF_CACHE.get(digest)
        if cached is not None:
            _DOCX_PDF_CACHE.move_to_end(digest)
            return cached

    pdf_bytes: bytes | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="verikarya_docx_") as tmp_name:
            tmp_dir = Path(tmp_name)
            src_docx = tmp_dir / "manuscript.docx"
            out_pdf = tmp_dir / "manuscript.pdf"
            src_docx.write_bytes(docx_bytes)

            soffice = _find_soffice_executable()
            if soffice:
                pdf_bytes = _convert_via_soffice(
                    soffice, src_docx, tmp_dir, timeout_seconds
                )
            elif sys.platform == "win32":
                pdf_bytes = _convert_via_windows_word_com(
                    src_docx, out_pdf, timeout_seconds
                )
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        logger.debug("DOCX->PDF conversion unavailable, Mode A fallback: %s", exc)
        return None

    if pdf_bytes and pdf_bytes.startswith(b"%PDF-"):
        with _DOCX_CACHE_LOCK:
            _DOCX_PDF_CACHE[digest] = pdf_bytes
            _DOCX_PDF_CACHE.move_to_end(digest)
            while len(_DOCX_PDF_CACHE) > MAX_CACHE_ITEMS:
                _DOCX_PDF_CACHE.popitem(last=False)
        return pdf_bytes

    return None

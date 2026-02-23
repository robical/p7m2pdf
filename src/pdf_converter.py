"""Detect content type and convert to PDF."""

import io
import os
import zipfile
from typing import Optional

from PIL import Image
from fpdf import FPDF

from .utils import resource_path


# Magic bytes for format detection
_MAGIC = [
    (b"%PDF", "pdf"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"II\x2a\x00", "tiff"),   # little-endian TIFF
    (b"MM\x00\x2a", "tiff"),   # big-endian TIFF
    (b"BM", "bmp"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"PK\x03\x04", "zip"),
]


def detect_content_type(content: bytes, filename_hint: str = "") -> str:
    """Detect content type using magic bytes, then extension fallback."""
    # Magic bytes
    for magic, fmt in _MAGIC:
        if content[:len(magic)] == magic:
            if fmt == "zip":
                return _check_zip_subtype(content)
            return fmt

    # Extension fallback
    ext = os.path.splitext(filename_hint)[1].lower()
    ext_map = {
        ".pdf": "pdf",
        ".jpg": "jpeg", ".jpeg": "jpeg",
        ".png": "png",
        ".tif": "tiff", ".tiff": "tiff",
        ".bmp": "bmp",
        ".gif": "gif",
        ".txt": "text",
        ".xml": "xml",
        ".html": "text",
        ".htm": "text",
        ".csv": "text",
        ".docx": "docx",
    }
    return ext_map.get(ext, "unknown")


def _check_zip_subtype(content: bytes) -> str:
    """Check if a ZIP file is actually a DOCX."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            if "word/document.xml" in zf.namelist():
                return "docx"
    except Exception:
        pass
    return "zip"


def convert_to_pdf(content: bytes, content_type: str, output_path: str) -> Optional[str]:
    """Convert content to PDF at output_path. Returns error message or None on success."""
    try:
        if content_type == "pdf":
            return _save_pdf(content, output_path)
        elif content_type in ("jpeg", "png", "bmp", "gif"):
            return _image_to_pdf(content, output_path)
        elif content_type == "tiff":
            return _tiff_to_pdf(content, output_path)
        elif content_type in ("text", "xml"):
            return _text_to_pdf(content, output_path)
        elif content_type == "docx":
            return _docx_to_pdf(content, output_path)
        else:
            return _save_raw(content, output_path, content_type)
    except Exception as e:
        return f"Errore conversione: {e}"


def _save_pdf(content: bytes, output_path: str) -> Optional[str]:
    """Save PDF content directly."""
    with open(output_path, "wb") as f:
        f.write(content)
    return None


def _image_to_pdf(content: bytes, output_path: str) -> Optional[str]:
    """Convert a single image to PDF using Pillow."""
    img = Image.open(io.BytesIO(content))
    if img.mode in ("RGBA", "LA", "PA"):
        img = img.convert("RGB")
    elif img.mode != "RGB":
        img = img.convert("RGB")
    img.save(output_path, "PDF", resolution=150)
    return None


def _tiff_to_pdf(content: bytes, output_path: str) -> Optional[str]:
    """Convert TIFF (potentially multi-page) to PDF."""
    img = Image.open(io.BytesIO(content))
    pages = []
    try:
        n_frames = img.n_frames
    except Exception:
        n_frames = 1

    for i in range(n_frames):
        img.seek(i)
        frame = img.copy()
        if frame.mode in ("RGBA", "LA", "PA"):
            frame = frame.convert("RGB")
        elif frame.mode != "RGB":
            frame = frame.convert("RGB")
        pages.append(frame)

    if not pages:
        return "TIFF vuoto"

    pages[0].save(output_path, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return None


def _decode_text(content: bytes) -> str:
    """Decode text with encoding detection: BOM → UTF-8 → Latin-1."""
    # BOM detection
    if content[:3] == b"\xef\xbb\xbf":
        return content[3:].decode("utf-8", errors="replace")
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return content.decode("utf-16", errors="replace")

    # Try UTF-8
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        pass

    # Fallback to Latin-1 (never fails)
    return content.decode("latin-1")


def _get_font_path() -> str:
    """Get path to bundled DejaVuSans font."""
    return resource_path(os.path.join("fonts", "DejaVuSans.ttf"))


def _text_to_pdf(content: bytes, output_path: str) -> Optional[str]:
    """Render text/XML content to PDF using fpdf2."""
    text = _decode_text(content)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    font_path = _get_font_path()
    if os.path.isfile(font_path):
        pdf.add_font("DejaVu", "", font_path, uni=True)
        pdf.set_font("DejaVu", size=9)
    else:
        pdf.set_font("Courier", size=9)

    pdf.add_page()

    usable_width = pdf.w - pdf.l_margin - pdf.r_margin
    for line in text.splitlines():
        if not line.strip():
            pdf.ln(4)
        else:
            pdf.multi_cell(usable_width, 4.5, line)

    pdf.output(output_path)
    return None


def _docx_to_pdf(content: bytes, output_path: str) -> Optional[str]:
    """Extract text from DOCX and render to PDF."""
    try:
        from docx import Document
    except ImportError:
        return "python-docx non installato — impossibile convertire DOCX"

    doc = Document(io.BytesIO(content))
    lines = []

    for para in doc.paragraphs:
        lines.append(para.text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            lines.append(" | ".join(cells))

    combined = "\n".join(lines)
    return _text_to_pdf(combined.encode("utf-8"), output_path)


def _save_raw(content: bytes, output_path: str, content_type: str) -> Optional[str]:
    """Save raw content as-is for unknown formats."""
    # Change extension to match content type
    base = os.path.splitext(output_path)[0]
    raw_path = base + f".{content_type}" if content_type != "unknown" else base + ".bin"
    with open(raw_path, "wb") as f:
        f.write(content)
    return f"Formato non convertibile ({content_type}), salvato come file originale"

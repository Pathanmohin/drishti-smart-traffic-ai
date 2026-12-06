"""Lightweight pure-Python PDF 1.4 report exporter without native library overhead."""

from typing import Iterable, List


def _escape_pdf_text(text: str) -> str:
    safe = text.encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf_report(title: str, lines: Iterable[str]) -> bytes:
    """
    Generate a clean multi-line A4 PDF document for authorized department reports.
    Paginates automatically at 46 lines per page.
    """
    all_lines: List[str] = [title, "=" * min(len(title), 78), ""] + list(lines)
    lines_per_page = 46
    pages_chunks = [
        all_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(all_lines)), lines_per_page)
    ]

    objects: List[bytes] = []
    # Obj 1: Catalog, Obj 2: Pages (placeholder), Obj 3: Font
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(b"")  # placeholder for Pages
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n"
    )

    page_obj_ids: List[int] = []
    next_id = 4

    for page_lines in pages_chunks:
        stream_cmds = ["BT", "/F1 9.5 Tf", "40 800 Td", "14 TL"]
        for idx, line in enumerate(page_lines):
            escaped = _escape_pdf_text(line[:96])
            if idx == 0:
                stream_cmds.append(f"({escaped}) Tj")
            else:
                stream_cmds.append(f"T* ({escaped}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        objects.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode(
                "ascii"
            )
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n".encode(
                "ascii"
            )
        )

    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[1] = (
        f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >>\nendobj\n".encode(
            "ascii"
        )
    )

    buffer = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buffer))
        buffer.extend(obj)

    xref_pos = len(buffer)
    buffer.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buffer.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buffer.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    buffer.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(buffer)

"""Sending back files that people uploaded. The browser may display a file only when the file's own bytes
show it is a PDF or a picture; the type claimed at upload is never used."""
import re
from typing import Optional
from urllib.parse import quote

from fastapi import Response

_PICTURES = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"))


def viewable_type(data: bytes) -> Optional[str]:
    """Content type read from the bytes; None when the file is not a PDF or a picture."""
    for magic, ctype in _PICTURES:
        if data.startswith(magic):
            return ctype
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/pdf" if b"%PDF-" in data[:1024] else None  # PDF readers accept the marker in the first 1024 bytes


def stored_file_response(data: bytes, filename: str) -> Response:
    """PDFs and pictures open in the browser as before; every other file is a download and is never rendered."""
    ctype = viewable_type(data)
    name = re.sub(r'[\x00-\x1f\x7f"\\/]+', "_", filename or "").strip() or "file"
    plain = re.sub(r"[^A-Za-z0-9._ -]+", "_", name)  # header values must be Latin-1; the real name goes in filename*
    headers = {"Content-Disposition": f"{'inline' if ctype else 'attachment'}; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}",
               "X-Content-Type-Options": "nosniff"}
    if not ctype:
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return Response(content=data, media_type=ctype or "application/octet-stream", headers=headers)

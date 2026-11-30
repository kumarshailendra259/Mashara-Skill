"""Uploaded files are sent back by what their bytes are, never by the type the uploader claimed (SEC-001)."""
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stored_files import stored_file_response, viewable_type  # noqa: E402

HTML = b"<!doctype html><html><body><script>document.title='ran'</script></body></html>"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 20
XLSX = b"PK\x03\x04" + b"\x00" * 20


@pytest.mark.parametrize("data,expected", [
    (PDF, "application/pdf"), (b"\xef\xbb\xbf\n" + PDF, "application/pdf"), (PNG, "image/png"), (JPEG, "image/jpeg"),
    (b"GIF89a" + b"\x00" * 10, "image/gif"), (WEBP, "image/webp"),
    (HTML, None), (SVG, None), (XLSX, None), (b"plain text", None), (b"", None), (b"RIFF\x24\x00\x00\x00WAVEfmt ", None),
    (b"x" * 1024 + b"%PDF-1.4", None),
])
def test_type_comes_from_the_bytes(data, expected):
    assert viewable_type(data) == expected


@pytest.mark.parametrize("data,name", [(HTML, "page.html"), (HTML, "bill.pdf"), (HTML, "photo.png"), (SVG, "drawing.svg"),
                                       (XLSX, "sheet.xlsx"), (b"plain text", "note.txt"), (b"", "empty.pdf")])
def test_anything_else_is_a_download_and_never_rendered(data, name):
    r = stored_file_response(data, name)
    assert r.media_type == "application/octet-stream" and r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff" and "sandbox" in r.headers["content-security-policy"]
    assert r.body == data


@pytest.mark.parametrize("data,name,ctype", [(PDF, "bill.pdf", "application/pdf"), (PNG, "photo.png", "image/png"),
                                             (JPEG, "wrongly-named.html", "image/jpeg"), (PDF, "no-extension", "application/pdf")])
def test_real_pdfs_and_pictures_still_open_in_the_browser(data, name, ctype):
    r = stored_file_response(data, name)
    assert r.headers["content-type"] == ctype and r.headers["content-disposition"].startswith("inline;")
    assert r.headers["x-content-type-options"] == "nosniff" and "content-security-policy" not in r.headers
    assert r.body == data


@pytest.mark.parametrize("name,plain", [
    ("\u0930\u0938\u0940\u0926.pdf", "_.pdf"), ('a"b\r\nSet-Cookie: x=1.pdf', "a_b_Set-Cookie_ x_1.pdf"), ("../../etc/passwd", ".._.._etc_passwd"),
    ("", "file"), (None, "file"), ("Bill No 12 (March).pdf", "Bill No 12 _March_.pdf"),
])
def test_file_name_cannot_break_the_header(name, plain):
    value = stored_file_response(PDF, name).headers["content-disposition"]
    value.encode("latin-1")
    assert "\r" not in value and "\n" not in value
    first, star = value.split("; filename*=UTF-8''")
    assert first == f'inline; filename="{plain}"'
    assert "/" not in unquote(star) and '"' not in unquote(star)
    if name and name.isprintable() and "/" not in name and '"' not in name:
        assert unquote(star) == name

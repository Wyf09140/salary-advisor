"""download.py rejects HTML pages and other non-zip payloads for .zip/.xlsx files (no network)."""
import io
import zipfile

import pytest

from src.data import download

HTML = b"<!DOCTYPE html>\n<html><body>Access Denied</body></html>"


def _zip_bytes():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("a.txt", "hi")
    return b.getvalue()


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


@pytest.fixture
def served(monkeypatch):
    calls = []

    def serve(content):
        monkeypatch.setattr(download.requests, "get", lambda url, **kw: calls.append(url) or FakeResponse(content))
        return calls
    return serve


def test_html_instead_of_zip_fails_clearly_and_writes_nothing(served, sa_paths):
    served(HTML)
    with pytest.raises(download.DownloadError, match="returned an HTML page instead of oesm25ma.zip"):
        download.fetch("https://example.org/oesm25ma.zip")
    assert list(sa_paths.raw.iterdir()) == []


def test_non_zip_xlsx_fails(served, sa_paths):
    served(b"garbage")
    with pytest.raises(download.DownloadError, match="not a valid zip file"):
        download.fetch("https://example.org/LCA_FY2025_Q1.xlsx")
    assert list(sa_paths.raw.iterdir()) == []


def test_valid_zip_is_saved(served, sa_paths):
    served(_zip_bytes())
    download.fetch("https://example.org/db.zip")
    assert zipfile.is_zipfile(sa_paths.raw / "db.zip")


def test_existing_valid_file_is_skipped(served, sa_paths):
    (sa_paths.raw / "db.zip").write_bytes(_zip_bytes())
    calls = served(HTML)
    download.fetch("https://example.org/db.zip")
    assert calls == []


def test_existing_html_file_is_downloaded_again(served, sa_paths):
    (sa_paths.raw / "db.zip").write_bytes(HTML)
    calls = served(_zip_bytes())
    download.fetch("https://example.org/db.zip")
    assert calls == ["https://example.org/db.zip"] and zipfile.is_zipfile(sa_paths.raw / "db.zip")


def test_other_files_are_not_checked(served, sa_paths):
    served(b"a,b\n1,2\n")
    download.fetch("https://example.org/postings.csv")
    assert (sa_paths.raw / "postings.csv").read_bytes() == b"a,b\n1,2\n"

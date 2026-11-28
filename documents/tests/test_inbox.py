from unittest.mock import patch

import pytest

from documents.models import InboxIngest
from documents.services import inbox as inbox_service
from documents.services.inbox import scan_inbox_once
from documents.services.intake import IntakeResult

pytestmark = pytest.mark.django_db


_INBOX_KEYS = (
    "inbox_dir",
    "inbox_extra_dirs",
    "inbox_exclude_names",
    "inbox_recursive",
    "inbox_max_attempts",
    "inbox_settle_seconds",
)


@pytest.fixture(autouse=True)
def _clear_inbox_state(settings):
    inbox_service._settle_seen.clear()
    inbox_service._missing_warned.clear()
    snapshot = {key: settings.APP.get(key) for key in _INBOX_KEYS}
    yield
    for key, value in snapshot.items():
        settings.APP[key] = value
    inbox_service._settle_seen.clear()
    inbox_service._missing_warned.clear()


def _pdf_bytes() -> bytes:
    return b"%PDF-1.4 fake"


def test_scan_inbox_processes_file_without_moving_it(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    (tmp_path / "cert.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        handled = scan_inbox_once()

    assert handled == ["cert.pdf"]
    mock_process.assert_called_once()
    args = mock_process.call_args.args
    assert args[1] == "cert.pdf"
    # The inbox is read-only: the source file stays in place.
    assert (tmp_path / "cert.pdf").exists()
    record = InboxIngest.objects.get()
    assert record.status == InboxIngest.Status.INGESTED
    assert record.path == str(tmp_path / "cert.pdf")


def test_scan_inbox_does_not_reprocess_unchanged_file(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    (tmp_path / "cert.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == ["cert.pdf"]
        assert scan_inbox_once() == []
        assert scan_inbox_once() == []

    assert mock_process.call_count == 1


def test_scan_inbox_reprocesses_changed_file(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    target = tmp_path / "cert.pdf"
    target.write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == ["cert.pdf"]
        target.write_bytes(_pdf_bytes() + b"more")
        assert scan_inbox_once() == ["cert.pdf"]

    assert mock_process.call_count == 2


def test_scan_inbox_records_failures_and_retries(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    settings.APP["inbox_max_attempts"] = 2
    (tmp_path / "bad.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None, error="boom", error_code="x"),
    ) as mock_process:
        assert scan_inbox_once() == ["bad.pdf"]
        assert scan_inbox_once() == ["bad.pdf"]
        # Attempts exhausted: the unchanged file is skipped.
        assert scan_inbox_once() == []

    assert mock_process.call_count == 2
    record = InboxIngest.objects.get()
    assert record.status == InboxIngest.Status.FAILED
    assert record.attempts == 2
    assert record.last_error == "boom"
    assert (tmp_path / "bad.pdf").exists()


def test_scan_inbox_scans_subdirectories_recursively(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    nested = tmp_path / "2026" / "enero"
    nested.mkdir(parents=True)
    (nested / "cert.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == ["2026/enero/cert.pdf"]

    mock_process.assert_called_once()
    assert mock_process.call_args.args[1] == "cert.pdf"


def test_scan_inbox_non_recursive_when_disabled(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    settings.APP["inbox_recursive"] = False
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "cert.pdf").write_bytes(_pdf_bytes())
    (tmp_path / "top.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        handled = scan_inbox_once()

    assert handled == ["top.pdf"]
    assert mock_process.call_count == 1


def test_scan_inbox_excludes_names_at_any_depth(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    settings.APP["inbox_exclude_names"] = ["processed", "failed", "skipme.pdf"]
    (tmp_path / "processed").mkdir()
    (tmp_path / "processed" / "old.pdf").write_bytes(_pdf_bytes())
    nested = tmp_path / "sub" / "failed"
    nested.mkdir(parents=True)
    (nested / "old2.pdf").write_bytes(_pdf_bytes())
    (tmp_path / "skipme.pdf").write_bytes(_pdf_bytes())
    (tmp_path / "new.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == ["new.pdf"]

    mock_process.assert_called_once()
    assert mock_process.call_args.args[1] == "new.pdf"


def test_scan_inbox_scans_extra_dirs(tmp_path, settings):
    primary = tmp_path / "inbox"
    extra = tmp_path / "samba"
    primary.mkdir()
    extra.mkdir()
    settings.APP["inbox_dir"] = str(primary)
    settings.APP["inbox_extra_dirs"] = [str(extra)]
    settings.APP["inbox_settle_seconds"] = 0.0
    (primary / "a.pdf").write_bytes(_pdf_bytes())
    (extra / "b.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        handled = scan_inbox_once()

    assert sorted(handled) == ["a.pdf", "b.pdf"]
    assert mock_process.call_count == 2
    assert InboxIngest.objects.count() == 2


def test_scan_inbox_missing_dir_is_skipped(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path / "nope")
    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == []
    mock_process.assert_not_called()


def test_scan_inbox_ignores_non_certificate_files(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    (tmp_path / "notes.txt").write_text("hello")

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == []

    mock_process.assert_not_called()
    assert (tmp_path / "notes.txt").exists()
    assert InboxIngest.objects.count() == 0


def test_scan_inbox_waits_for_file_to_settle(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 60.0
    target = tmp_path / "cert.pdf"
    target.write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        assert scan_inbox_once() == []
        mock_process.assert_not_called()
        assert target.exists()

        # Still inside the window on the next scan.
        assert scan_inbox_once() == []
        mock_process.assert_not_called()
        assert target.exists()

        # Once the signature has been stable for the window it is processed.
        key = str(target)
        size, mtime_ns, _ = inbox_service._settle_seen[key]
        inbox_service._settle_seen[key] = (size, mtime_ns, 0.0)
        assert scan_inbox_once() == ["cert.pdf"]
        mock_process.assert_called_once()
        assert (tmp_path / "cert.pdf").exists()


def test_scan_inbox_settle_window_resets_on_change(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 60.0
    target = tmp_path / "cert.pdf"
    target.write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ) as mock_process:
        scan_inbox_once()
        # Simulate the file still being written: size changes between scans,
        # which resets the settle timer.
        target.write_bytes(_pdf_bytes() + b"more")
        assert scan_inbox_once() == []
        mock_process.assert_not_called()
        assert target.exists()


def test_scan_inbox_settle_window_is_configurable(tmp_path, settings):
    settings.APP["inbox_dir"] = str(tmp_path)
    settings.APP["inbox_settle_seconds"] = 0.0
    (tmp_path / "cert.pdf").write_bytes(_pdf_bytes())

    with patch(
        "documents.services.inbox.process_upload",
        return_value=IntakeResult(document=None),
    ):
        assert scan_inbox_once() == ["cert.pdf"]

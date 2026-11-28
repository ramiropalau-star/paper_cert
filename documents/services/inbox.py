"""Watched-folder intake: pick up dropped files and run the normal pipeline.

The inbox is treated as read-only: files are never moved, renamed or
deleted. ``InboxIngest`` rows act as the deduplication registry so each
file is processed once per (path, size, mtime) signature.
"""

from __future__ import annotations

import logging
import mimetypes
import os
import time
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from documents.models import InboxIngest
from documents.services.intake import process_upload
from documents.services.validation import ALLOWED_EXTENSIONS

logger = logging.getLogger(__name__)

# path -> (size, mtime_ns, first_seen_monotonic)
_settle_seen: dict[str, tuple[int, int, float]] = {}
_missing_warned: set[str] = set()


def inbox_roots(inbox_dir: Path | str | None = None) -> list[Path]:
    """Configured inbox roots: primary ``inbox_dir`` plus ``inbox_extra_dirs``."""
    roots = [Path(inbox_dir) if inbox_dir else Path(settings.APP["inbox_dir"])]
    seen = {str(roots[0])}
    for extra in settings.APP.get("inbox_extra_dirs") or []:
        path = Path(extra)
        if str(path) not in seen:
            seen.add(str(path))
            roots.append(path)
    return roots


def _is_settled(
    key: str, signature: tuple[int, int], settle_seconds: float, now: float
) -> bool:
    """True when the file's size and mtime stayed unchanged for the window."""
    if settle_seconds <= 0:
        return True
    seen = _settle_seen.get(key)
    if seen is None or seen[:2] != signature:
        _settle_seen[key] = (*signature, now)
        return False
    return now - seen[2] >= settle_seconds


def _content_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _iter_files(root: Path, recursive: bool, exclude_names: frozenset[str]):
    """Yield regular files under ``root``, skipping hidden and excluded names."""
    if not recursive:
        for path in sorted(root.iterdir()):
            if (
                path.is_file()
                and not path.name.startswith(".")
                and path.name not in exclude_names
            ):
                yield path
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in exclude_names
        )
        for name in sorted(filenames):
            if name.startswith(".") or name in exclude_names:
                continue
            yield Path(dirpath) / name


def _record_for(path: Path) -> InboxIngest | None:
    return InboxIngest.objects.filter(path=str(path)).first()


def _needs_processing(record: InboxIngest | None, size: int, mtime_ns: int,
                      max_attempts: int) -> bool:
    """A file is (re)processed when new, changed, or a retryable failure."""
    if record is None:
        return True
    if record.size != size or record.mtime_ns != mtime_ns:
        return True
    if record.status == InboxIngest.Status.INGESTED:
        return False
    return record.attempts < max_attempts


def retry_failed_inbox_ingests(path: Path | str | None = None) -> int:
    """Reset attempt counts on failed inbox ingests so they can be re-evaluated.

    If ``path`` is provided, resets only that record; otherwise resets all failed
    records. Also clears internal settle state for the matching paths.
    Returns the number of updated records.
    """
    qs = InboxIngest.objects.filter(status=InboxIngest.Status.FAILED)
    if path is not None:
        key = str(path)
        qs = qs.filter(path=key)
        _settle_seen.pop(key, None)
    else:
        _settle_seen.clear()
    return qs.update(attempts=0)


def scan_inbox_once(inbox_dir: Path | str | None = None) -> list[str]:
    """Process every eligible file in the inbox; returns handled relpaths."""
    settle_seconds = float(settings.APP.get("inbox_settle_seconds") or 0)
    recursive = bool(settings.APP.get("inbox_recursive", True))
    max_attempts = int(settings.APP.get("inbox_max_attempts") or 3)
    exclude_names = frozenset(settings.APP.get("inbox_exclude_names") or [])
    now = time.monotonic()

    candidates: list[tuple[Path, Path]] = []
    live_keys: set[str] = set()
    for root in inbox_roots(inbox_dir):
        if not root.is_dir():
            key = str(root)
            if key not in _missing_warned:
                _missing_warned.add(key)
                logger.warning("Inbox directory %s does not exist", root)
            continue
        _missing_warned.discard(str(root))
        try:
            for path in _iter_files(root, recursive, exclude_names):
                live_keys.add(str(path))
                candidates.append((root, path))
        except OSError:
            logger.exception("Could not list inbox directory %s", root)
    for stale in set(_settle_seen) - live_keys:
        _settle_seen.pop(stale, None)

    handled: list[str] = []
    for root, path in candidates:
        suffix = path.suffix.lower()
        # Extensionless files are still tried: validation sniffs the bytes
        # and assigns the right extension.
        if suffix and suffix not in ALLOWED_EXTENSIONS:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        signature = (stat.st_size, stat.st_mtime_ns)
        if not _is_settled(str(path), signature, settle_seconds, now):
            continue
        record = _record_for(path)
        if not _needs_processing(record, stat.st_size, stat.st_mtime_ns, max_attempts):
            continue
        max_bytes = int(settings.APP.get("upload_max_bytes") or 25 * 1024 * 1024)
        if stat.st_size > max_bytes:
            logger.warning(
                "Inbox file %s exceeds max upload size (%d > %d)",
                path,
                stat.st_size,
                max_bytes,
            )
            InboxIngest.objects.update_or_create(
                path=str(path),
                defaults={
                    "size": stat.st_size,
                    "mtime_ns": stat.st_mtime_ns,
                    "status": InboxIngest.Status.FAILED,
                    "attempts": (record.attempts + 1) if record else 1,
                    "last_error": "file_too_large",
                    "document": None,
                    "processed_at": timezone.now(),
                },
            )
            handled.append(str(path.relative_to(root)))
            continue
        try:
            data = path.read_bytes()
        except OSError:
            logger.exception("Could not read inbox file %s", path)
            continue
        result = process_upload(data, path.name, _content_type(path))
        InboxIngest.objects.update_or_create(
            path=str(path),
            defaults={
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "status": (
                    InboxIngest.Status.FAILED
                    if result.error
                    else InboxIngest.Status.INGESTED
                ),
                "attempts": (record.attempts + 1) if record else 1,
                "last_error": result.error,
                "document": result.document,
                "processed_at": timezone.now(),
            },
        )
        handled.append(str(path.relative_to(root)))
        if result.error:
            logger.warning("Inbox file %s failed: %s", path, result.error)
        elif result.duplicate:
            logger.info("Inbox file %s was a duplicate", path)
    return handled


def watch_inbox(poll_seconds: float | None = None) -> None:  # pragma: no cover
    """Blocking loop used by the `watch_inbox` management command."""
    interval = float(
        poll_seconds if poll_seconds is not None else settings.APP["inbox_poll_seconds"]
    )
    sync_interval = float(settings.APP.get("paperless_sync_seconds") or 0)
    recovery_interval = float(settings.APP.get("recovery_interval_seconds") or 0)
    last_sync = 0.0
    last_recovery = 0.0
    webhook_ok = False
    try:
        from documents.management.commands.provision_paperless_webhook import (
            provision_paperless_webhook,
        )

        webhook_ok, detail = provision_paperless_webhook()
        logger.info(
            "Paperless webhook provision: %s (%s)", "ok" if webhook_ok else "failed", detail
        )
    except Exception:
        logger.exception("Paperless webhook provisioning failed")
    logger.info("Watching inbox every %.1fs", interval)
    while True:
        try:
            scan_inbox_once()
        except Exception:
            logger.exception("Inbox scan failed")
        now = time.monotonic()
        if sync_interval > 0 and now - last_sync >= sync_interval:
            last_sync = now
            try:
                from documents.management.commands.provision_paperless_webhook import (
                    provision_paperless_webhook,
                )
                from documents.services.sync import sync_paperless_documents

                if not webhook_ok:
                    webhook_ok, detail = provision_paperless_webhook()
                    if webhook_ok:
                        logger.info("Paperless webhook provisioned on retry: %s", detail)
                result = sync_paperless_documents()
                if result.ingested or result.errors:
                    logger.info(
                        "Paperless sync: %d scanned, %d ingested, %d errors",
                        result.scanned,
                        result.ingested,
                        len(result.errors),
                    )
            except Exception:
                logger.exception("Paperless sync failed")
        now = time.monotonic()
        if recovery_interval > 0 and now - last_recovery >= recovery_interval:
            last_recovery = now
            try:
                from documents.services.recovery import recover_stuck

                recover_stuck()
            except Exception:
                logger.exception("Stuck-work recovery failed")
        time.sleep(interval)

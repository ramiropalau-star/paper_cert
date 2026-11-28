# Design: Inbox Ingestion Resilience & Recovery

## Architecture & Technical Details

### 1. Ingestion Reset Helper in `documents/services/inbox.py`

```python
def retry_failed_inbox_ingests(path: str | None = None) -> int:
    """Reset attempt counts for failed inbox ingests so the watcher re-scans them.
    
    If path is given, resets that specific file; otherwise resets all failed records.
    Returns the number of records reset.
    """
```
When `attempts` is set to 0, `_needs_processing(record, stat.st_size, stat.st_mtime_ns, max_attempts)` will evaluate `record.attempts < max_attempts` to `True` (since `0 < max_attempts`), allowing the watcher to process the file without requiring filesystem modifications.

### 2. Pre-Read File Size Guard

In `scan_inbox_once()`:
```python
max_bytes = int(settings.APP.get("request_max_bytes") or 50_000_000)
if stat.st_size > max_bytes:
    logger.warning("Inbox file %s exceeds max size %d bytes (%d bytes)", path, max_bytes, stat.st_size)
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
    continue
```
This protects the container from OOM crashes before any bytes are loaded into memory.

### 3. Django Admin Action in `documents/admin.py`

In `InboxIngestAdmin`:
- Add action `@admin.action(description="Reintentar ingesta de archivos seleccionados") def retry_selected(self, request, queryset)`.
- Filters `queryset.filter(status=InboxIngest.Status.FAILED).update(attempts=0)`.
- Emits user feedback message `self.message_user(...)`.

### 4. Management Command `documents/management/commands/retry_inbox.py`

`python manage.py retry_inbox [--path <path>] [--all]`
- Resets attempts for failed records.
- Outputs helpful summary for operators.

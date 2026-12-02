"""Pure rules for shared reference documents; persistence and permissions live elsewhere."""

from collections import Counter
from datetime import datetime
from pathlib import PurePath
from zoneinfo import ZoneInfo


REFERENCE_DOCUMENT_LIMIT = 50


def filename_key(filename):
    """The user requested case-insensitive comparison after trimming surrounding spaces."""
    return ''.join(chr(ord(char) + 32) if 'A' <= char <= 'Z' else char for char in filename.strip())


def same_extension(old_name, new_name):
    """Renaming metadata and restoring must retain the original extension."""
    old = PurePath(old_name.strip()).suffix
    new = PurePath(new_name.strip()).suffix
    return bool(old) and old.casefold() == new.casefold()


def plan_upload_batch(items, active_filenames, active_count, limit=REFERENCE_DOCUMENT_LIMIT):
    """Return per-item validation outcomes and whether the valid batch exceeds quota.

    Each item has a filename and an optional validation_error from the existing
    content/type validator. Call this while the collection row is locked; it is
    a planning step, not a substitute for authorization or a DB transaction.
    """
    active = {filename_key(name) for name in active_filenames}
    keys = [filename_key(item.get('filename', '')) for item in items]
    counts = Counter(keys)
    results = []
    for item, key in zip(items, keys):
        if not key:
            error = 'filename_required'
        elif counts[key] > 1:
            error = 'duplicate_in_batch'
        elif key in active:
            error = 'duplicate_filename'
        else:
            error = item.get('validation_error')
        results.append({'filename': item.get('filename', ''), 'error': error})
    valid_count = sum(result['error'] is None for result in results)
    over_limit = active_count + valid_count > limit
    if over_limit:
        for result in results:
            if result['error'] is None:
                result['error'] = 'collection_limit_exceeded'
    return {'items': results, 'over_limit': over_limit, 'valid_count': valid_count}


def retention_due(start, now):
    """Ten calendar years, including 29 February -> 28 February in non-leap years."""
    if not isinstance(start, datetime) or not isinstance(now, datetime):
        raise TypeError('retention timestamps must be datetimes')
    if start.utcoffset() is None or now.utcoffset() is None:
        raise ValueError('retention timestamps must include a timezone')
    # Retention is based on the local deletion/replacement date in Taiwan.
    start = start.astimezone(ZoneInfo('Asia/Taipei'))
    now = now.astimezone(ZoneInfo('Asia/Taipei'))
    try:
        deadline = start.replace(year=start.year + 10)
    except ValueError:
        deadline = start.replace(year=start.year + 10, day=28)
    return now >= deadline


def latest_policy_case(root, endorsements):
    """Choose the last announced non-reversed endorsement; otherwise the year root.

    The caller supplies the annual root and its endorsements only. Future
    effective dates do not change this selection. The model's primary key is
    a stable tiebreaker should legacy data have duplicate sequence values.
    """
    published = [item for item in endorsements if item.get('status') in ('posted', 'closed')]
    if not published:
        return root
    return max(published, key=lambda item: (item.get('sequence') or 0, item['id']))

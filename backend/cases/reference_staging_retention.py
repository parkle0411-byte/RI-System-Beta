"""Cleanup completed/cancelled upload staging after a seven-day retry window."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from . import storage
from .models import ReferenceCollection, ReferenceCollectionLease, ReferenceUploadBatch


def purge_upload_batch(batch_id, *, now=None, apply=False):
    now = now or timezone.now()
    hint = ReferenceUploadBatch.objects.filter(pk=batch_id).values('collection_id').first()
    if not hint:
        return 'absent'
    with transaction.atomic():
        collection = ReferenceCollection.objects.select_for_update().get(pk=hint['collection_id'])
        batch = ReferenceUploadBatch.objects.select_for_update().filter(pk=batch_id).first()
        if not batch:
            return 'not_due'
        # Interrupted uploads remain resumable until the user finishes or
        # discards them; their successfully staged files are not expired.
        if batch.status == 'pending':
            return 'pending'
        if (batch.completed_at or batch.created_at) > now - timedelta(days=7):
            return 'not_due'
        lease = ReferenceCollectionLease.objects.filter(collection=collection, expires_at__gt=now).first()
        if lease:
            return 'busy'
        items = list(batch.items.select_for_update())
        if apply:
            for item in items:
                # Published version files belong to the document, not staging.
                if item.status != 'committed' and item.storage_key:
                    storage.delete(item.storage_key)
            batch.delete()
        return 'purged'

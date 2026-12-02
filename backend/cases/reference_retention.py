"""Retryable, collection-locked cleanup of expired reference-document files."""
from django.db import transaction
from django.utils import timezone

from . import storage
from .models import ReferenceCollection, ReferenceDocument, ReferenceDocumentVersion
from .reference_document_policy import retention_due


def purge_document(document_id, *, now=None, apply=False):
    """Purge expired files and metadata; return counts, propagating storage errors.

    Files are removed before database metadata changes. If deletion or commit
    fails, the next run retries idempotently; missing files are acceptable to
    storage.delete. This is run by a maintenance DB account with DELETE rights.
    """
    now = now or timezone.now()
    if apply and transaction.get_connection().in_atomic_block:
        raise RuntimeError('retention cleanup requires its own transaction')
    hint = ReferenceDocument.objects.filter(pk=document_id).values('collection_id').first()
    if hint is None:
        return {'documents': 0, 'versions': 0}
    if apply:
        # Persist the purge marker before deleting any bytes. A failed cleanup
        # cannot then race with a restore that would expose partially removed
        # historical versions; the next maintenance run retries safely.
        with transaction.atomic():
            ReferenceCollection.objects.select_for_update().get(pk=hint['collection_id'])
            document = ReferenceDocument.objects.select_for_update().filter(pk=document_id).first()
            if document and document.deleted_at and retention_due(document.deleted_at, now) and not document.purge_started_at:
                document.purge_started_at = now
                document.save(update_fields=['purge_started_at'])
    with transaction.atomic():
        ReferenceCollection.objects.select_for_update().get(pk=hint['collection_id'])
        document = ReferenceDocument.objects.select_for_update().filter(pk=document_id).first()
        if document is None:
            return {'documents': 0, 'versions': 0}
        versions = list(ReferenceDocumentVersion.objects.select_for_update().filter(document=document))
        if document.deleted_at and retention_due(document.deleted_at, now):
            if apply:
                for version in versions:
                    if version.storage_key:
                        storage.delete(version.storage_key)
                document.delete()
            return {'documents': 1, 'versions': 0}
        due = [version for version in versions if version.superseded_at and version.storage_key
               and retention_due(version.superseded_at, now)]
        if apply:
            for version in due:
                storage.delete(version.storage_key)
                version.storage_key = None
                version.purged_at = now
                version.save(update_fields=['storage_key', 'purged_at'])
        return {'documents': 0, 'versions': len(due)}

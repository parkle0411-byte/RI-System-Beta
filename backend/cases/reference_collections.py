"""Link policy years to a shared collection without guessing renewal identity."""
from django.db import transaction
from django.utils import timezone

from .models import (Case, ReferenceCollection, ReferenceCollectionLease, ReferenceDocument,
                     ReferenceLineageReview, ReferenceMissingFile, ReferenceYearLink)
from .reference_leases import _owns


class CollectionConflict(Exception):
    pass


class CollectionBusy(CollectionConflict):
    def __init__(self, holder):
        self.holder = holder
        super().__init__('Reference documents are being used by another page.')


def year_root(case):
    """An endorsement is attached directly to a policy-year root."""
    if not case.parent_case_id:
        return case
    root = Case.objects.get(pk=case.parent_case_id)
    if root.parent_case_id:
        raise CollectionConflict('The endorsement parent is not a policy-year root.')
    return root


def ensure_original_collection(case):
    """Create an independent collection when no verified association exists."""
    root = year_root(case)
    with transaction.atomic():
        root = Case.objects.select_for_update().get(pk=root.pk)
        link = ReferenceYearLink.objects.filter(case=root).select_related('collection').first()
        if link:
            return link.collection
        payload = root.payload if isinstance(root.payload, dict) else {}
        collection = ReferenceCollection.objects.create(is_temporary=not bool(root.announced_at or root.tw_ref))
        ReferenceYearLink.objects.create(case=root, collection=collection)
        reason = None
        if root.case_kind == 'endorsement':
            reason = 'missing_endorsement_parent'
        elif root.case_kind == 'renewal':
            reason = 'unverified_renewal_relationship' if payload.get('renewedFromTwRef') else 'missing_renewal_source'
        if reason:
            ReferenceLineageReview.objects.get_or_create(case=root, defaults={'reason': reason})
        return collection


def link_renewal(source, renewal, *, session_key, holder_id, token=None, now=None):
    """Link a newly created renewal using the actual source, respecting a live lease.

    The caller must invoke this in the same outer transaction as renewal
    creation, after validating access and the source's workflow status.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError('renewal linking requires an atomic transaction')
    source_root, renewal_root = year_root(source), year_root(renewal)
    if renewal_root.parent_case_id or renewal_root.case_kind != 'renewal' or source_root.pk == renewal_root.pk:
        raise CollectionConflict('Invalid renewal association.')
    roots = {item.pk: item for item in Case.objects.select_for_update().filter(
        pk__in=[source_root.pk, renewal_root.pk]).order_by('pk')}
    if len(roots) != 2:
        raise CollectionConflict('The source or renewal is unavailable.')
    link = ReferenceYearLink.objects.select_related('collection').filter(case=roots[source_root.pk]).first()
    if not link:
        raise CollectionConflict('The source reference collection has not been verified.')
    collection = ReferenceCollection.objects.select_for_update().get(pk=link.collection_id)
    lease = ReferenceCollectionLease.objects.filter(collection=collection).first()
    check_time = now or timezone.now()
    if lease and lease.expires_at > check_time and not _owns(lease, session_key, token, holder_id, check_time):
        raise CollectionBusy(lease.holder_name)
    existing = ReferenceYearLink.objects.filter(case=roots[renewal_root.pk]).first()
    if existing and existing.collection_id != collection.pk:
        raise CollectionConflict('The renewal is already associated with another collection.')
    if not existing:
        ReferenceYearLink.objects.create(case=roots[renewal_root.pk], collection=collection)
    return collection


def mark_original_announced(case):
    """Promote a draft's existing collection without moving files or history."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError('collection promotion requires an atomic transaction')
    root = year_root(case)
    Case.objects.select_for_update().get(pk=root.pk)
    link = ReferenceYearLink.objects.select_related('collection').filter(case=root).first()
    if link and link.collection.is_temporary:
        collection = ReferenceCollection.objects.select_for_update().get(pk=link.collection_id)
        collection.is_temporary = False
        collection.save(update_fields=['is_temporary'])


def record_missing_files(collection):
    """Record missing current files while the caller holds the collection lock."""
    from . import storage
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError('missing-file scan requires an atomic transaction')
    rows = ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).select_related('original_case')
    missing = []
    for document in rows:
        version = document.versions.order_by('-number').first()
        try:
            available = bool(version and version.storage_key and storage.exists(version.storage_key))
        except (OSError, storage.StorageError):
            available = False
        if available:
            continue
        details = {'filename': document.filename, 'kind': document.kind, 'otherKind': document.other_kind,
                   'sourceCaseUid': str(document.original_case.case_uid), 'sourceReference': document.original_case.tw_ref,
                   'uploadedBy': document.created_by, 'uploadedAt': document.created_at.isoformat()}
        entry = ReferenceMissingFile.objects.filter(collection=collection, document=document, version=version,
                                                    resolved_at__isnull=True).first()
        if not entry:
            entry = ReferenceMissingFile.objects.create(collection=collection, document=document, version=version, details=details)
        missing.append({'id': entry.pk, **details})
    return missing

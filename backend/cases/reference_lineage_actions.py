"""Explicit resolution of uncertain policy-year relationships."""
from django.db import transaction
from django.utils import timezone
from .models import (ReferenceCollection, ReferenceCollectionLease, ReferenceDocument, ReferenceDocumentEvent,
                     ReferenceLineageReview, ReferenceMissingFile, ReferenceUploadBatch, ReferenceYearLink)
from .reference_collections import CollectionBusy, CollectionConflict, year_root
from .reference_document_policy import REFERENCE_DOCUMENT_LIMIT
from .reference_leases import _owns, assert_owned_locked


def collection_for(case):
    return ReferenceYearLink.objects.select_related('collection').filter(case=year_root(case)).first()


def preview_link(source, target):
    source_link, target_link = collection_for(source), collection_for(target)
    if not source_link or not target_link or source_link.collection_id == target_link.collection_id:
        raise CollectionConflict('Select a different policy chain with a verified collection.')
    source_collection, target_collection = source_link.collection, target_link.collection
    def describe(collection):
        years = collection.years.select_related('case').order_by('case_id')
        return {'years': [{'caseUid': str(link.case.case_uid), 'reference': link.case.tw_ref,
                           'status': link.case.status} for link in years],
                'activeDocuments': ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).count()}
    return {'source': describe(source_collection), 'target': describe(target_collection)}


def resolve_link(source, target, *, actor, session_key, case_token, reference_token):
    """Move the entire source group to a verified target after explicit approval."""
    with transaction.atomic():
        source = assert_owned_locked('case', source.pk, session_key=session_key, holder_id=actor, token=case_token)
        source_root, target_root = year_root(source), year_root(target)
        review = ReferenceLineageReview.objects.select_for_update().filter(case=source_root, resolved_at__isnull=True).first()
        if not review:
            raise CollectionConflict('This policy year has no unresolved relationship.')
        source_link, target_link = collection_for(source), collection_for(target)
        if not source_link or not target_link or source_link.collection_id == target_link.collection_id:
            raise CollectionConflict('Select a different policy chain with a verified collection.')
        ids = sorted([source_link.collection_id, target_link.collection_id], key=str)
        locked = {item.pk: item for item in ReferenceCollection.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
        source_collection, target_collection = locked[source_link.collection_id], locked[target_link.collection_id]
        assert_owned_locked('reference', source_collection.pk, session_key=session_key, holder_id=actor, token=reference_token)
        # A collection may have changed while we waited for the locks.
        if collection_for(source).collection_id != source_collection.pk or collection_for(target).collection_id != target_collection.pk:
            raise CollectionConflict('The policy association changed. Reload and try again.')
        if ReferenceLineageReview.objects.filter(case=target_root, resolved_at__isnull=True).exists():
            raise CollectionConflict('The selected source policy also needs relationship review.')
        now = timezone.now()
        target_lease = ReferenceCollectionLease.objects.filter(collection=target_collection).first()
        if target_lease and target_lease.expires_at > now and not _owns(target_lease, session_key, reference_token, actor, now):
            raise CollectionBusy(target_lease.holder_name)
        source_keys = set(ReferenceUploadBatch.objects.filter(collection=source_collection).values_list('actor', 'client_key'))
        target_keys = set(ReferenceUploadBatch.objects.filter(collection=target_collection).values_list('actor', 'client_key'))
        if source_keys & target_keys:
            raise CollectionConflict('Upload request IDs conflict between the two policy chains. Retry after the staged uploads expire.')
        active = ReferenceDocument.objects.filter(collection__in=[source_collection, target_collection], deleted_at__isnull=True).count()
        if active > REFERENCE_DOCUMENT_LIMIT:
            raise CollectionConflict('The combined reference document count exceeds the limit of 50.')
        source_years = list(ReferenceYearLink.objects.filter(collection=source_collection).values_list('case_id', flat=True))
        docs = list(ReferenceDocument.objects.filter(collection=source_collection))
        ReferenceDocument.objects.filter(collection=source_collection).update(collection=target_collection)
        ReferenceUploadBatch.objects.filter(collection=source_collection).update(collection=target_collection)
        ReferenceMissingFile.objects.filter(collection=source_collection).update(collection=target_collection)
        ReferenceYearLink.objects.filter(collection=source_collection).update(collection=target_collection)
        ReferenceDocumentEvent.objects.bulk_create([ReferenceDocumentEvent(document=doc, action='link_years', actor=str(actor),
            details={'sourceCollection': str(source_collection.pk), 'targetCollection': str(target_collection.pk)}) for doc in docs])
        ReferenceLineageReview.objects.filter(case_id__in=source_years, resolved_at__isnull=True).update(resolved_at=now, resolved_by=str(actor))
        source_lease = ReferenceCollectionLease.objects.get(collection=source_collection)
        values = {'token_hash': source_lease.token_hash, 'holder_id': source_lease.holder_id,
                  'holder_name': source_lease.holder_name, 'expires_at': source_lease.expires_at}
        ReferenceCollectionLease.objects.update_or_create(collection=target_collection, defaults=values)
        source_lease.expires_at = now
        source_lease.save(update_fields=['expires_at'])
        return {'linked': True, 'years': len(source_years), 'documents': len(docs)}

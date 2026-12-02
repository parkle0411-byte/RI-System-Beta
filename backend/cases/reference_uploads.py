"""Resumable, collection-serialized staging and commit of reference uploads."""
import hashlib
import json
import logging
import uuid

from django.db import transaction
from django.utils import timezone

from . import documents, storage
from .models import (MAX_DOCUMENT_BYTES, ReferenceDocument, ReferenceDocumentEvent,
                     ReferenceDocumentVersion, ReferenceUploadBatch, ReferenceUploadItem, ReferenceYearLink)
from .reference_collections import year_root
from .reference_document_actions import DocumentConflict, _available_name, _document, _name
from .reference_document_policy import plan_upload_batch
from .reference_leases import assert_owned_locked

logger = logging.getLogger(__name__)


def _lock(collection_id, actor, session_key, token):
    return assert_owned_locked('reference', collection_id, session_key=session_key, holder_id=actor, token=token)


def _batch(collection, batch_id, actor):
    batch = ReferenceUploadBatch.objects.select_for_update().filter(pk=batch_id, collection=collection, actor=str(actor)).first()
    if not batch:
        raise DocumentConflict('Upload batch is unavailable.')
    return batch


def _no_outer_transaction():
    # Storage compensation is only valid when this service controls the commit.
    if transaction.get_connection().in_atomic_block:
        raise RuntimeError('upload operation cannot run inside an outer transaction')


def begin_batch(collection_id, source_case, manifest, client_key, *, actor, session_key, token):
    """Save an immutable manifest. No file becomes visible until commit."""
    if not isinstance(manifest, list) or not manifest:
        raise DocumentConflict('Select at least one file.')
    try:
        client_key = uuid.UUID(str(client_key))
    except (ValueError, TypeError, AttributeError):
        raise DocumentConflict('A valid upload request ID is required.')
    if any(not isinstance(item, dict) for item in manifest):
        raise DocumentConflict('Invalid upload manifest.')
    clean = []
    for item in manifest:
        filename, kind, other = item.get('filename'), item.get('kind'), item.get('otherKind', '')
        if not isinstance(filename, str) or len(filename) > 1000 or not isinstance(other, str) or len(other) > 1000:
            raise DocumentConflict('Invalid upload manifest.')
        clean.append({'filename': filename, 'kind': kind, 'otherKind': other.strip()})
    manifest_hash = hashlib.sha256(json.dumps(clean, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    with transaction.atomic():
        collection = _lock(collection_id, actor, session_key, token)
        root = year_root(source_case)
        if not ReferenceYearLink.objects.filter(case=root, collection=collection).exists():
            raise DocumentConflict('The case is not linked to this reference collection.')
        batch = ReferenceUploadBatch.objects.filter(collection=collection, actor=str(actor), client_key=client_key).first()
        if batch:
            if batch.manifest_hash != manifest_hash or batch.source_case_id != source_case.pk:
                raise DocumentConflict('This upload request ID was used for a different batch.')
            return batch
        batch = ReferenceUploadBatch.objects.create(collection=collection, source_case=source_case, actor=str(actor),
                                                    client_key=client_key, manifest_hash=manifest_hash)
        comparisons = plan_upload_batch(clean, [], 0, limit=len(clean))['items']
        for position, (item, comparison) in enumerate(zip(clean, comparisons)):
            error = comparison['error'] or ''
            try:
                filename = _name(item['filename'])
            except DocumentConflict:
                filename = documents.storable_text(documents.safe_filename(item['filename'])) or 'invalid'
                error = error or 'invalid_filename'
            kind = item['kind']
            other = item['otherKind'] if kind == 'other' else ''
            if kind not in ('survey', 'other') or (kind == 'other' and not other) or len(other) > 180:
                error = error or 'invalid_document_type'
            ReferenceUploadItem.objects.create(batch=batch, position=position, filename=filename, kind=str(kind or '')[:16],
                                               other_kind=other[:180], status='invalid' if error else 'pending', error=error)
        return batch


def stage_file(collection_id, batch_id, item_id, encoded, *, actor, session_key, token):
    """Validate one file and store it under an immutable random key."""
    _no_outer_transaction()
    written = None
    try:
        with transaction.atomic():
            collection = _lock(collection_id, actor, session_key, token)
            batch = _batch(collection, batch_id, actor)
            item = ReferenceUploadItem.objects.select_for_update().filter(batch=batch, pk=item_id).first()
            if not item:
                raise DocumentConflict('Upload item is unavailable.')
            if batch.status != 'pending' or item.status != 'pending':
                return item
            decoded = documents.decode_and_validate(item.filename, encoded, MAX_DOCUMENT_BYTES)
            if 'error' in decoded:
                item.status = 'invalid'
                item.error = decoded['error'][1][:240]
                item.save(update_fields=['status', 'error'])
                return item
            data = decoded['bytes']
            key = f'reference-documents/{collection.pk}/{uuid.uuid4()}.{decoded["ext"]}'
            storage.put(key, data)
            written = key
            item.status, item.storage_key = 'valid', key
            item.content_type, item.byte_size = decoded['contentType'], len(data)
            item.sha256 = hashlib.sha256(data).hexdigest()
            item.staged_at = timezone.now()
            item.save(update_fields=['status', 'storage_key', 'content_type', 'byte_size', 'sha256', 'staged_at'])
            return item
    except BaseException:
        if written:
            try:
                storage.delete(written)
            except OSError:
                logger.exception('Could not clean up a failed staged reference upload.')
        raise


def skip_item(collection_id, batch_id, item_id, *, actor, session_key, token):
    """Exclude an item, e.g. to reduce an over-limit batch before retrying."""
    with transaction.atomic():
        collection = _lock(collection_id, actor, session_key, token)
        batch = _batch(collection, batch_id, actor)
        if batch.status != 'pending':
            raise DocumentConflict('The upload batch is already completed.')
        item = ReferenceUploadItem.objects.select_for_update().filter(batch=batch, pk=item_id).first()
        if not item:
            raise DocumentConflict('Upload item is unavailable.')
        item.status, item.error = 'skipped', 'excluded_by_user'
        # Keep its staged key until the independent cleanup has successfully
        # removed the file; never silently lose track of a failed deletion.
        item.save(update_fields=['status', 'error'])
        return item


def replace_file(collection_id, document_id, filename, encoded, request_key, description='', *, actor, session_key, token):
    """Replace a file, preserving the previous version and its replacement date."""
    _no_outer_transaction()
    name = _name(filename)
    if not isinstance(description, str) or len(description) > 500:
        raise DocumentConflict('The version description is too long.')
    try:
        request_key = uuid.UUID(str(request_key))
    except (ValueError, TypeError, AttributeError):
        raise DocumentConflict('A valid replacement request ID is required.')
    decoded = documents.decode_and_validate(name, encoded, MAX_DOCUMENT_BYTES)
    if 'error' in decoded:
        raise DocumentConflict(decoded['error'][1])
    data, written = decoded['bytes'], None
    try:
        with transaction.atomic():
            collection = _lock(collection_id, actor, session_key, token)
            document = _document(collection, document_id, deleted=False)
            existing = document.versions.filter(request_key=request_key).first()
            if existing:
                if (existing.uploaded_by != str(actor) or existing.filename != name or
                        existing.sha256 != hashlib.sha256(data).hexdigest() or existing.description != description):
                    raise DocumentConflict('This replacement request ID was used for different content.')
                return existing
            _available_name(collection, name, document.pk)
            previous = document.versions.select_for_update().order_by('-number').first()
            if not previous or previous.superseded_at:
                raise DocumentConflict('The current reference version is unavailable.')
            key = f'reference-documents/{collection.pk}/{uuid.uuid4()}.{decoded["ext"]}'
            storage.put(key, data)
            written = key
            previous.superseded_at = timezone.now()
            previous.save(update_fields=['superseded_at'])
            version = ReferenceDocumentVersion.objects.create(document=document, number=previous.number + 1,
                filename=name, content_type=decoded['contentType'], byte_size=len(data),
                sha256=hashlib.sha256(data).hexdigest(), storage_key=key, description=description,
                uploaded_by=str(actor), request_key=request_key)
            before_name = document.filename
            document.filename = name
            document.save(update_fields=['filename'])
            ReferenceDocumentEvent.objects.create(document=document, action='replace', actor=str(actor),
                details={'version': version.number, 'previousFilename': before_name, 'filename': name})
            return version
    except BaseException:
        if written:
            try:
                storage.delete(written)
            except OSError:
                logger.exception('Could not clean up a failed reference replacement.')
        raise


def commit_batch(collection_id, batch_id, *, actor, session_key, token):
    """Publish valid staged files atomically; retry returns the original result."""
    with transaction.atomic():
        collection = _lock(collection_id, actor, session_key, token)
        batch = _batch(collection, batch_id, actor)
        if batch.status == 'completed':
            return batch.result
        if batch.status != 'pending':
            raise DocumentConflict('This upload batch was cancelled.')
        items = list(ReferenceUploadItem.objects.select_for_update().filter(batch=batch).order_by('position'))
        if any(item.status == 'pending' for item in items):
            raise DocumentConflict('Finish or reject every file before uploading the batch.')
        active = list(ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).values_list('filename', flat=True))
        candidates = []
        for item in items:
            error = item.error or None
            if item.status != 'valid':
                error = error or 'invalid_upload_state'
            elif not item.storage_key or not storage.exists(item.storage_key):
                error = 'staged_file_missing'
            candidates.append({'filename': item.filename, 'validation_error': error})
        planned = plan_upload_batch(candidates, active, len(active))
        if planned['over_limit']:
            return {'completed': False, 'error': 'collection_limit_exceeded', 'items': planned['items']}
        results = []
        for item, plan in zip(items, planned['items']):
            if plan['error']:
                results.append({'position': item.position, 'filename': item.filename, 'error': plan['error']})
                continue
            if item.status != 'valid' or not item.storage_key or not storage.exists(item.storage_key):
                results.append({'position': item.position, 'filename': item.filename, 'error': 'staged_file_missing'})
                continue
            document = ReferenceDocument.objects.create(collection=collection, original_case=batch.source_case,
                kind=item.kind, other_kind=item.other_kind, filename=item.filename, created_by=str(actor))
            version = ReferenceDocumentVersion.objects.create(document=document, number=1, filename=item.filename,
                content_type=item.content_type, byte_size=item.byte_size, sha256=item.sha256,
                storage_key=item.storage_key, uploaded_by=str(actor))
            if item.staged_at:
                ReferenceDocument.objects.filter(pk=document.pk).update(created_at=item.staged_at)
                ReferenceDocumentVersion.objects.filter(pk=version.pk).update(uploaded_at=item.staged_at)
            ReferenceDocumentEvent.objects.create(document=document, action='upload', actor=str(actor), details={'version': 1})
            item.document, item.status = document, 'committed'
            item.save(update_fields=['document', 'status'])
            results.append({'position': item.position, 'filename': item.filename, 'documentId': str(document.pk)})
        batch.status, batch.completed_at = 'completed', timezone.now()
        batch.result = {'completed': True, 'items': results}
        batch.save(update_fields=['status', 'completed_at', 'result'])
        return batch.result


def cancel_batch(collection_id, batch_id, *, actor, session_key, token):
    with transaction.atomic():
        collection = _lock(collection_id, actor, session_key, token)
        batch = _batch(collection, batch_id, actor)
        if batch.status == 'completed':
            raise DocumentConflict('This upload batch is already completed.')
        batch.status, batch.completed_at = 'cancelled', timezone.now()
        batch.save(update_fields=['status', 'completed_at'])

"""Transactional metadata lifecycle for reference documents.

The API must check both document permissions and case visibility before using
these functions. File creation, purging and batch upload have separate flows.
"""
from django.db import transaction
from django.utils import timezone

from . import documents, storage
from .models import ReferenceDocument, ReferenceDocumentEvent
from .reference_document_policy import REFERENCE_DOCUMENT_LIMIT, filename_key, same_extension
from .reference_leases import assert_owned_locked


class DocumentConflict(Exception):
    pass


def _document(collection, document_id, *, deleted):
    row = ReferenceDocument.objects.select_for_update().filter(collection=collection, pk=document_id).first()
    if row is None or bool(row.deleted_at) != deleted:
        raise DocumentConflict('Reference document is unavailable.')
    return row


def _name(value):
    if not isinstance(value, str):
        raise DocumentConflict('A filename is required.')
    clean = documents.storable_text(documents.safe_filename(value.strip()))
    if not clean or clean != value.strip() or not clean.rsplit('.', 1)[-1].strip() or '.' not in clean:
        raise DocumentConflict('A valid filename is required.')
    return clean


def _available_name(collection, name, exclude_id):
    key = filename_key(name)
    filenames = ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).exclude(
        pk=exclude_id).values_list('filename', flat=True)
    if any(filename_key(existing) == key for existing in filenames):
        raise DocumentConflict('A reference document with this name already exists.')


def _event(document, action, actor, details):
    ReferenceDocumentEvent.objects.create(document=document, action=action, actor=str(actor), details=details)


def delete_document(collection_id, document_id, *, actor, reason, session_key, token):
    reason = reason.strip() if isinstance(reason, str) else ''
    if not reason:
        raise DocumentConflict('A deletion reason is required.')
    with transaction.atomic():
        collection = assert_owned_locked('reference', collection_id, session_key=session_key, holder_id=actor, token=token)
        document = _document(collection, document_id, deleted=False)
        document.deleted_at = timezone.now()
        document.deleted_by = str(actor)
        document.delete_reason = reason
        document.save(update_fields=['deleted_at', 'deleted_by', 'delete_reason'])
        _event(document, 'delete', actor, {'reason': reason, 'filename': document.filename})
        return document


def restore_document(collection_id, document_id, *, actor, session_key, token, filename=None):
    with transaction.atomic():
        collection = assert_owned_locked('reference', collection_id, session_key=session_key, holder_id=actor, token=token)
        document = _document(collection, document_id, deleted=True)
        if document.purge_started_at:
            raise DocumentConflict('This document has reached its retention limit and is being permanently removed.')
        name = _name(filename if filename is not None else document.filename)
        if not same_extension(document.filename, name):
            raise DocumentConflict('The original filename extension must be retained.')
        _available_name(collection, name, document.pk)
        if ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).count() >= REFERENCE_DOCUMENT_LIMIT:
            raise DocumentConflict('The reference document limit has been reached.')
        current = document.versions.order_by('-number').first()
        if not current or not current.storage_key or not storage.exists(current.storage_key):
            raise DocumentConflict('The current file is unavailable and cannot be restored.')
        before = document.filename
        document.filename = name
        document.deleted_at = None
        document.deleted_by = ''
        document.delete_reason = ''
        document.save(update_fields=['filename', 'deleted_at', 'deleted_by', 'delete_reason'])
        _event(document, 'restore', actor, {'previousFilename': before, 'filename': name})
        return document


def edit_document(collection_id, document_id, *, actor, session_key, token, filename, kind, other_kind=''):
    name = _name(filename)
    other_kind = other_kind.strip() if isinstance(other_kind, str) else ''
    if kind not in ('survey', 'other') or (kind == 'other' and not other_kind) or len(other_kind) > 180:
        raise DocumentConflict('A valid document type is required.')
    if kind == 'survey':
        other_kind = ''
    with transaction.atomic():
        collection = assert_owned_locked('reference', collection_id, session_key=session_key, holder_id=actor, token=token)
        document = _document(collection, document_id, deleted=False)
        if not same_extension(document.filename, name):
            raise DocumentConflict('The original filename extension must be retained.')
        _available_name(collection, name, document.pk)
        before = {'filename': document.filename, 'kind': document.kind, 'otherKind': document.other_kind}
        after = {'filename': name, 'kind': kind, 'otherKind': other_kind}
        if before != after:
            document.filename, document.kind, document.other_kind = name, kind, other_kind
            document.save(update_fields=['filename', 'kind', 'other_kind'])
            _event(document, 'edit', actor, {'before': before, 'after': after})
        return document

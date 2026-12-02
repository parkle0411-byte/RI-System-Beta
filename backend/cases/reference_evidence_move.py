"""Move individually reviewed non-evidence attachments to reference documents."""
import base64
import hashlib
from django.db import transaction
from audit.models import EntitySnapshot
from . import documents, storage
from .models import (MAX_DOCUMENT_BYTES, CaseDocument, ReferenceDocument, ReferenceDocumentEvent,
                     ReferenceDocumentVersion, ReferenceYearLink)
from .qs_documents import GENERATED_KINDS
from .reference_collections import year_root
from .reference_document_actions import DocumentConflict, _available_name, _name
from .reference_document_policy import REFERENCE_DOCUMENT_LIMIT
from .reference_leases import assert_owned_locked


def move_evidence(case, collection_id, document_id, *, kind, other_kind, actor, session_key, case_token, reference_token):
    if kind not in ('survey', 'other'):
        raise DocumentConflict('Select a document type.')
    other_kind = other_kind.strip() if isinstance(other_kind, str) else ''
    if kind == 'other' and (not other_kind or len(other_kind) > 180):
        raise DocumentConflict('Enter the document type.')
    if kind == 'survey':
        other_kind = ''
    with transaction.atomic():
        locked_case = assert_owned_locked('case', case.pk, session_key=session_key, holder_id=actor, token=case_token)
        collection = assert_owned_locked('reference', collection_id, session_key=session_key, holder_id=actor, token=reference_token)
        if not ReferenceYearLink.objects.filter(case=year_root(locked_case), collection=collection).exists():
            raise DocumentConflict('This case does not belong to the selected collection.')
        source = CaseDocument.objects.select_for_update().filter(case=locked_case, pk=document_id).first()
        if not source or source.kind in GENERATED_KINDS:
            raise DocumentConflict('The selected attachment cannot be moved.')
        if source.is_selected:
            raise DocumentConflict('Selected evidence cannot be moved. Upload a separate reference copy instead.')
        snapshots = EntitySnapshot.objects.filter(entity_type='case', entity_id=str(locked_case.case_uid), snapshot_reason='announced')
        known = False
        for snapshot in snapshots:
            review = snapshot.snapshot_data.get('documentReview') if isinstance(snapshot.snapshot_data, dict) else None
            if isinstance(review, dict) and isinstance(review.get('documentIds'), list):
                known = True
                if str(source.pk) in [str(value) for value in review['documentIds']]:
                    raise DocumentConflict('Evidence used for Announce cannot be moved. Upload a separate reference copy instead.')
        if (locked_case.announced_at or locked_case.tw_ref) and not known:
            raise DocumentConflict('The original evidence review cannot be verified. Upload a separate reference copy instead.')
        name = _name(source.filename)
        _available_name(collection, name, None)
        if ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=True).count() >= REFERENCE_DOCUMENT_LIMIT:
            raise DocumentConflict('The reference document limit has been reached.')
        try:
            with storage.open_read(source.storage_key) as handle:
                raw = handle.read(MAX_DOCUMENT_BYTES + 1)
        except FileNotFoundError:
            raise DocumentConflict('The source file is missing.')
        checked = documents.decode_and_validate(name, base64.b64encode(raw).decode('ascii'), MAX_DOCUMENT_BYTES)
        if 'error' in checked or hashlib.sha256(raw).hexdigest() != source.sha256:
            raise DocumentConflict('The source file does not match its recorded format or checksum.')
        row = ReferenceDocument.objects.create(collection=collection, original_case=locked_case, kind=kind,
            other_kind=other_kind, filename=name, created_by=source.uploaded_by)
        version = ReferenceDocumentVersion.objects.create(document=row, number=1, filename=name,
            content_type=checked['contentType'], byte_size=len(raw), sha256=source.sha256, storage_key=source.storage_key,
            uploaded_by=source.uploaded_by)
        ReferenceDocument.objects.filter(pk=row.pk).update(created_at=source.uploaded_at)
        ReferenceDocumentVersion.objects.filter(pk=version.pk).update(uploaded_at=source.uploaded_at)
        ReferenceDocumentEvent.objects.create(document=row, action='move_evidence', actor=str(actor),
            details={'sourceId': str(source.pk), 'sourceKind': source.kind})
        # Reuse the existing immutable file; no filesystem removal is performed.
        source.delete()
        return row

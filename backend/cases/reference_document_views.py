"""Reference document and workspace lease APIs (separate from evidence)."""
import uuid

from django.http import FileResponse
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView
from personnel.models import Personnel

from ri_system.authz import AuthError, NoStoreMixin, RIPermission, actor_from, has_permission
from . import documents, storage
from .models import (Case, CaseWorkspaceLease, ReferenceCollectionLease, ReferenceDocument, ReferenceDocumentVersion,
                     ReferenceMissingFile, ReferenceUploadBatch, ReferenceYearLink)
from .reference_collections import CollectionConflict, ensure_original_collection, year_root
from .reference_document_actions import DocumentConflict, delete_document, edit_document, restore_document
from .reference_evidence_move import move_evidence
from .reference_leases import CaseLeaseLost, LeaseLost, acquire, assert_owned_locked, heartbeat, release
from .reference_uploads import begin_batch, cancel_batch, commit_batch, replace_file, skip_item, stage_file
from .views import visible_cases


def _uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise DocumentConflict('A valid identifier is required.')


def _case(request, raw_uid):
    case = visible_cases(request.ri_principal).filter(case_uid=_uuid(raw_uid)).first()
    if not case:
        raise DocumentConflict('Case is unavailable.')
    return case


def _collection(case):
    link = ReferenceYearLink.objects.select_related('collection').filter(case=year_root(case)).first()
    return link.collection if link else None


def _actor(request):
    actor = actor_from(request.ri_principal)
    if not request.session.session_key:
        raise AuthError(401, 'AUTHENTICATION_REQUIRED', 'Your session has expired.')
    return actor, request.session.session_key


def _error(exc):
    code = 'case_lease_lost' if isinstance(exc, CaseLeaseLost) else 'lease_lost' if isinstance(exc, LeaseLost) else 'reference_conflict'
    return Response({'error': code, 'message': str(exc)}, status=409)


class WorkspaceLeaseView(NoStoreMixin, APIView):
    permission_classes = [RIPermission]
    permission_map = {'GET': 'dashboard.read', 'POST': 'dashboard.read'}

    def get(self, request):
        try:
            case = _case(request, request.query_params.get('caseUid'))
            scope = request.query_params.get('scope')
            if scope == 'reference':
                if not has_permission(request.ri_principal, 'documents.read'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Document access is required.')
                collection = _collection(case)
                lease = ReferenceCollectionLease.objects.filter(collection=collection).first() if collection else None
            elif scope == 'case':
                lease = CaseWorkspaceLease.objects.filter(case=case).first()
            else:
                raise DocumentConflict('Invalid lease scope.')
            return Response({'holder': lease.holder_name if lease and lease.expires_at > timezone.now() else None})
        except (DocumentConflict, CollectionConflict) as exc:
            return _error(exc)

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        try:
            if body.get('action') == 'release':
                # A case may just have entered the recycle bin. Token/session
                # ownership is still checked before any lease is released.
                case = Case.objects.filter(case_uid=_uuid(body.get('caseUid'))).first()
                if not case:
                    raise DocumentConflict('Case is unavailable.')
            else:
                case = _case(request, body.get('caseUid'))
            actor, session = _actor(request)
            scope, action = body.get('scope'), body.get('action')
            if action not in ('acquire', 'heartbeat', 'release'):
                raise DocumentConflict('Invalid lease action.')
            if scope == 'case':
                if not has_permission(request.ri_principal, 'cases.write'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Case editing permission is required.')
                resource_id = case.pk
            elif scope == 'reference':
                if not has_permission(request.ri_principal, 'documents.write'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Document management permission is required.')
                collection = _collection(case)
                if not collection:
                    if action == 'release':
                        return Response({'released': False})
                    if action == 'heartbeat':
                        raise LeaseLost('The operation lease is no longer held by this page.')
                    collection = ensure_original_collection(case)
                resource_id = collection.pk
            else:
                raise DocumentConflict('Invalid lease scope.')
            token = body.get('token')
            if action == 'acquire':
                return Response(acquire(scope, resource_id, session_key=session, holder_id=actor['id'], holder_name=actor['name'], token=token))
            if action == 'heartbeat':
                return Response(heartbeat(scope, resource_id, session_key=session, holder_id=actor['id'], token=token))
            if action == 'release':
                return Response({'released': release(scope, resource_id, session_key=session, holder_id=actor['id'], token=token)})
            raise DocumentConflict('Invalid lease action.')
        except LeaseLost as exc:
            return Response({'error': 'case_lease_lost' if body.get('scope') == 'case' else 'lease_lost', 'message': str(exc)}, status=409)
        except (DocumentConflict, CollectionConflict) as exc:
            return _error(exc)


def _version(version):
    try:
        available = bool(version.storage_key and storage.exists(version.storage_key))
    except (OSError, storage.StorageError):
        available = False
    return {'id': str(version.pk), 'number': version.number, 'filename': version.filename,
            'byteSize': version.byte_size, 'uploadedBy': version.uploaded_by, 'uploadedAt': version.uploaded_at,
            'description': version.description, 'purgedAt': version.purged_at, 'available': available}


def _row(document):
    return {'id': str(document.pk), 'kind': document.kind, 'otherKind': document.other_kind,
            'filename': document.filename, 'sourceCaseUid': str(document.original_case.case_uid),
            'sourceReference': document.original_case.tw_ref, 'uploadedBy': document.created_by,
            'uploadedAt': document.created_at, 'deletedAt': document.deleted_at,
            'currentVersion': getattr(document, '_current_version', None),
            'currentVersionAt': getattr(document, '_current_version_at', None)}


def _actor_names(rows, source, target):
    ids = set()
    for row in rows:
        raw = str(row.get(source) or '')
        if raw.startswith('personnel:') and raw[10:].isdigit():
            ids.add(int(raw[10:]))
    names = dict(Personnel.objects.filter(pk__in=ids).values_list('pk', 'name'))
    for row in rows:
        raw = str(row.get(source) or '')
        row[target] = names.get(int(raw[10:]), raw) if raw.startswith('personnel:') and raw[10:].isdigit() else raw
    return rows


class ReferenceDocumentsView(NoStoreMixin, APIView):
    permission_classes = [RIPermission]
    permission_map = {'GET': 'documents.read', 'POST': 'documents.write'}

    def get(self, request):
        try:
            case = _case(request, request.query_params.get('caseUid'))
            collection = _collection(case)
            if not collection:
                return Response({'documents': [], 'collectionReady': False})
            action = request.query_params.get('action', 'list')
            if action in ('list', 'deleted'):
                if action == 'deleted' and not has_permission(request.ri_principal, 'documents.write'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Document management permission is required.')
                versions = ReferenceDocumentVersion.objects.filter(document_id=OuterRef('pk')).order_by('-number')
                rows = ReferenceDocument.objects.filter(collection=collection, deleted_at__isnull=action == 'list').select_related('original_case').annotate(
                    _current_version=Subquery(versions.values('number')[:1]),
                    _current_version_at=Subquery(versions.values('uploaded_at')[:1])).order_by('created_at', 'id')
                return Response({'documents': _actor_names([_row(item) for item in rows], 'uploadedBy', 'uploadedByName'), 'collectionReady': True})
            if action in ('versions', 'download', 'events'):
                document = ReferenceDocument.objects.select_related('original_case').filter(collection=collection, pk=_uuid(request.query_params.get('documentId'))).first()
                if not document:
                    raise DocumentConflict('Reference document is unavailable.')
                if (document.deleted_at or action == 'events') and not has_permission(request.ri_principal, 'documents.write'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Document management permission is required.')
                if action == 'events':
                    return Response({'events': _actor_names(list(document.events.order_by('at', 'id').values('action', 'actor', 'at', 'details')), 'actor', 'actorName')})
                if action == 'versions':
                    return Response({'document': _row(document), 'versions': _actor_names([_version(v) for v in document.versions.order_by('-number')], 'uploadedBy', 'uploadedByName')})
                version_id = request.query_params.get('versionId')
                versions = document.versions.all()
                version = versions.filter(pk=_uuid(version_id)).first() if version_id else versions.order_by('-number').first()
                if not version or not version.storage_key:
                    raise DocumentConflict('The requested file is no longer available.')
                try:
                    handle = storage.open_read(version.storage_key)
                except FileNotFoundError:
                    raise DocumentConflict('The requested file is missing.')
                response = FileResponse(handle, content_type=version.content_type)
                response['Content-Disposition'] = documents.content_disposition(version.filename)
                response['X-Content-Type-Options'] = 'nosniff'
                return response
            if action == 'missing':
                rows = list(collection.missing_files.order_by('-detected_at').values('id', 'details', 'detected_at', 'resolved_at', 'resolved_by'))
                _actor_names(rows, 'resolved_by', 'resolvedByName')
                details = [row['details'] for row in rows if isinstance(row['details'], dict)]
                _actor_names(details, 'uploadedBy', 'uploadedByName')
                return Response({'missing': rows})
            if action == 'pending':
                if not has_permission(request.ri_principal, 'documents.write'):
                    raise AuthError(403, 'PERMISSION_DENIED', 'Document management permission is required.')
                actor, _ = _actor(request)
                batches = ReferenceUploadBatch.objects.filter(collection=collection, actor=actor['id'], status='pending').order_by('-created_at')
                return Response({'batches': [{'id': str(batch.pk), 'createdAt': batch.created_at,
                    'items': [{'id': str(item.pk), 'filename': item.filename, 'kind': item.kind,
                               'otherKind': item.other_kind, 'status': item.status, 'error': item.error}
                              for item in batch.items.order_by('position')]} for batch in batches]})
            raise DocumentConflict('Invalid document action.')
        except (DocumentConflict, CollectionConflict) as exc:
            return _error(exc)

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        try:
            case = _case(request, body.get('caseUid'))
            collection = _collection(case)
            if not collection:
                raise DocumentConflict('Reference documents have not been linked to this policy year.')
            actor, session = _actor(request)
            kw = {'actor': actor['id'], 'session_key': session, 'token': request.headers.get('X-Reference-Lease')}
            action = body.get('action')
            if action == 'begin':
                batch = begin_batch(collection.pk, case, body.get('files'), body.get('requestId'), **kw)
                return Response({'batchId': str(batch.pk), 'status': batch.status,
                                 'items': list(batch.items.order_by('position').values('id', 'position', 'filename', 'status', 'error'))})
            if action in ('stage', 'skip'):
                batch_id, item_id = _uuid(body.get('batchId')), _uuid(body.get('itemId'))
                item = stage_file(collection.pk, batch_id, item_id, body.get('base64'), **kw) if action == 'stage' else skip_item(collection.pk, batch_id, item_id, **kw)
                return Response({'itemId': str(item.pk), 'status': item.status, 'error': item.error})
            if action == 'commit':
                return Response(commit_batch(collection.pk, _uuid(body.get('batchId')), **kw))
            if action == 'cancelBatch':
                cancel_batch(collection.pk, _uuid(body.get('batchId')), **kw)
                return Response({'ok': True})
            if action == 'replace':
                version = replace_file(collection.pk, _uuid(body.get('documentId')), body.get('filename'), body.get('base64'),
                                       body.get('requestId'), body.get('description', ''), **kw)
                return Response({'version': _version(version)})
            if action == 'moveEvidence':
                moved = move_evidence(case, collection.pk, _uuid(body.get('fileId')), kind=body.get('kind'),
                    other_kind=body.get('otherKind', ''), actor=actor['id'], session_key=session,
                    case_token=request.headers.get('X-Case-Lease'), reference_token=kw['token'])
                return Response({'ok': True, 'documentId': str(moved.pk)})
            if action == 'delete':
                delete_document(collection.pk, _uuid(body.get('documentId')), reason=body.get('reason'), **kw)
            elif action == 'restore':
                restore_document(collection.pk, _uuid(body.get('documentId')), filename=body.get('filename'), **kw)
            elif action == 'edit':
                edit_document(collection.pk, _uuid(body.get('documentId')), filename=body.get('filename'),
                              kind=body.get('kind'), other_kind=body.get('otherKind', ''), **kw)
            elif action == 'resolveMissing':
                with transaction.atomic():
                    locked = assert_owned_locked('reference', collection.pk, session_key=session, holder_id=actor['id'], token=kw['token'])
                    try:
                        missing_id = int(body.get('missingId'))
                    except (TypeError, ValueError):
                        raise DocumentConflict('A valid missing-file identifier is required.')
                    missing = ReferenceMissingFile.objects.select_for_update().filter(collection=locked, pk=missing_id).first()
                    if not missing:
                        raise DocumentConflict('Missing-file entry is unavailable.')
                    if not missing.resolved_at:
                        missing.resolved_at, missing.resolved_by = timezone.now(), actor['id']
                        missing.save(update_fields=['resolved_at', 'resolved_by'])
            else:
                raise DocumentConflict('Invalid document action.')
            return Response({'ok': True})
        except (DocumentConflict, CollectionConflict, LeaseLost) as exc:
            return _error(exc)

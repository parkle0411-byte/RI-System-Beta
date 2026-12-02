"""Adapt existing disposable API suites to the new explicit page lease.

The lease is acquired and released through the public API for each operation.
Dedicated lease tests deliberately run without this adapter. Never import this
from application code or enable it outside the isolated QA environment.
"""
import json
import os
import uuid
from urllib.parse import parse_qs, urlsplit
from django.test import Client


def install():
    if os.environ.get('RI_DISPOSABLE_QA') != 'true':
        raise RuntimeError('QA lease adapter requires a disposable environment')
    original = Client.generic
    if getattr(original, '_ri_workspace_adapter', False):
        return

    protected = {
        '/api/case-announce', '/api/case-workflow', '/api/case-documents', '/api/generated-case-documents',
        '/api/document-generation-log', '/api/placing-slips', '/api/claims', '/api/claim-loss-snapshot',
        '/api/facility-placement', '/api/facility-announce', '/api/facility-renewal',
        '/api/facility-declarations', '/api/facility-declaration-announce', '/api/facility-declaration-documents',
        '/api/draft-recycle-bin', '/api/case-personnel-history',
        '/api/case-reconciliation-references',
    }

    def generic(client, method, path, data='', content_type='application/octet-stream', secure=False, *, headers=None, query_params=None, **extra):
        method, url = method.upper(), urlsplit(path)
        if method in ('GET', 'HEAD', 'OPTIONS') or not (url.path in protected or (url.path == '/api/cases' and method in ('POST', 'PUT'))):
            return original(client, method, path, data, content_type, secure, headers=headers, query_params=query_params, **extra)
        body = None
        if 'json' in content_type:
            try:
                body = json.loads(data.decode() if isinstance(data, bytes) else data or '{}')
            except (ValueError, TypeError, UnicodeDecodeError):
                pass
        if not isinstance(body, dict):
            body = {}
        changed = False
        if method == 'POST' and url.path in ('/api/cases', '/api/facility-placement'):
            if 'workspaceToken' not in body:
                keys = client.__dict__.setdefault('_qa_creation_tokens', {})
                retry = body.get('draftKey')
                body['workspaceToken'] = keys.setdefault(retry, str(uuid.uuid4())) if retry else str(uuid.uuid4())
                changed = True
        if method == 'POST' and (url.path == '/api/facility-renewal' or url.path == '/api/case-workflow' and body.get('action') in ('create_endorsement', 'create_renewal')):
            body.setdefault('nextWorkspaceToken', str(uuid.uuid4()))
            changed = True
        if changed:
            data = json.dumps(body).encode()
        query = parse_qs(url.query)
        if query_params:
            query.update({key: [str(value)] for key, value in query_params.items()})
        uid = body.get('caseUid') or body.get('facilityUid') or (query.get('caseUid') or query.get('facilityUid') or [None])[0]
        if url.path in ('/api/cases', '/api/facility-placement') and method == 'POST':
            uid = None
        if url.path == '/api/draft-recycle-bin' and body.get('action') != 'recycle':
            uid = None
        explicit = extra.get('HTTP_X_CASE_LEASE') or (headers or {}).get('X-Case-Lease')
        token = None
        if uid and not explicit:
            csrf = client.cookies.get('csrftoken')
            if not csrf:
                original(client, 'GET', '/api/auth/csrf', HTTP_HOST=extra.get('HTTP_HOST', 'localhost'))
                csrf = client.cookies.get('csrftoken')
            if csrf:
                lease_body = json.dumps({'caseUid': str(uid), 'scope': 'case', 'action': 'acquire'})
                lease = original(client, 'POST', '/api/workspace-lease', lease_body, 'application/json', secure,
                                 HTTP_X_CSRFTOKEN=csrf.value, HTTP_HOST=extra.get('HTTP_HOST', 'localhost'))
                try:
                    token = lease.json().get('token') if lease.status_code == 200 else None
                except ValueError:
                    token = None
            if token:
                extra['HTTP_X_CASE_LEASE'] = token
        try:
            response = original(client, method, path, data, content_type, secure, headers=headers, query_params=query_params, **extra)
        finally:
            if uid and token:
                payload = json.dumps({'caseUid': str(uid), 'scope': 'case', 'action': 'release', 'token': token})
                original(client, 'POST', '/api/workspace-lease', payload, 'application/json', secure,
                         HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value, HTTP_HOST=extra.get('HTTP_HOST', 'localhost'))
        # New draft/endorsement/renewal creation acquires its own page lease.
        try:
            result = response.json()
            lease = result.get('workspaceLease') or {}
            created_uid = (result.get('case') or {}).get('caseUid')
            # Some older suites force-login and create a draft without ever
            # visiting the CSRF endpoint. The creation still owns a lease, so
            # obtain a CSRF cookie before releasing it for the next operation.
            if created_uid and lease.get('token') and not client.cookies.get('csrftoken'):
                original(client, 'GET', '/api/auth/csrf', HTTP_HOST=extra.get('HTTP_HOST', 'localhost'))
            if created_uid and lease.get('token') and client.cookies.get('csrftoken'):
                payload = json.dumps({'caseUid': created_uid, 'scope': 'case', 'action': 'release', 'token': lease['token']})
                original(client, 'POST', '/api/workspace-lease', payload, 'application/json', secure,
                         HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value, HTTP_HOST=extra.get('HTTP_HOST', 'localhost'))
        except (ValueError, AttributeError, TypeError):
            pass
        return response

    generic._ri_workspace_adapter = True
    Client.generic = generic

"""Database-backed five-minute workspace leases.

Callers still must verify resource visibility and action permissions before
calling these functions. All mutations must check the returned lease while
holding the same resource row lock through the mutation's transaction.
"""
import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Case, CaseWorkspaceLease, ReferenceCollection, ReferenceCollectionLease

LEASE_DURATION = timedelta(minutes=5)


class LeaseLost(Exception):
    pass


class CaseLeaseLost(LeaseLost):
    pass


def _model_for(scope):
    if scope == 'case':
        return Case, CaseWorkspaceLease, 'case'
    if scope == 'reference':
        return ReferenceCollection, ReferenceCollectionLease, 'collection'
    raise ValueError('unknown lease scope')


def _digest(session_key, token):
    if not session_key or not token:
        raise ValueError('session and tab token are required')
    return hashlib.sha256((str(session_key) + '\0' + str(token)).encode('utf-8')).hexdigest()


def _owns(lease, session_key, token, holder_id, now):
    if not lease or lease.expires_at <= now or str(holder_id) != lease.holder_id:
        return False
    try:
        candidate = _digest(session_key, token)
    except ValueError:
        return False
    return hmac.compare_digest(lease.token_hash, candidate)


def acquire(scope, resource_id, *, session_key, holder_id, holder_name, token=None, initial_token=None, now=None):
    """Acquire a free/expired lease, or renew this exact page's existing lease."""
    if not session_key or not holder_id:
        raise ValueError('authenticated session and holder are required')
    resource_model, lease_model, field = _model_for(scope)
    with transaction.atomic():
        resource = resource_model.objects.select_for_update().get(pk=resource_id)
        now = now or timezone.now()
        lease = lease_model.objects.filter(**{field: resource}).first()
        if lease and lease.expires_at > now:
            if not _owns(lease, session_key, token, holder_id, now):
                return {'acquired': False, 'holder': lease.holder_name, 'expires_at': lease.expires_at}
            lease.expires_at = now + LEASE_DURATION
            lease.save(update_fields=['expires_at'])
            return {'acquired': True, 'token': token, 'holder': lease.holder_name, 'expires_at': lease.expires_at}
        if initial_token is not None:
            try:
                candidate = uuid.UUID(str(initial_token))
                if candidate.version != 4:
                    raise ValueError('expected a random UUID')
            except (TypeError, ValueError, AttributeError):
                raise ValueError('initial token must be a random UUID')
            new_token = str(candidate)
        else:
            new_token = secrets.token_urlsafe(32)
        values = dict(token_hash=_digest(session_key, new_token), holder_id=str(holder_id),
                      holder_name=holder_name, expires_at=now + LEASE_DURATION)
        lease_model.objects.update_or_create(**{field: resource}, defaults=values)
        return {'acquired': True, 'token': new_token, 'holder': holder_name, 'expires_at': values['expires_at']}


def assert_owned_locked(scope, resource_id, *, session_key, holder_id, token, now=None):
    """Verify ownership inside the caller's atomic block and hold the resource lock.

    Holding the resource lock until commit prevents a lease transfer between
    verification and a protected write, even when the lease expires meanwhile.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError('lease checks must run inside an atomic transaction')
    resource_model, lease_model, field = _model_for(scope)
    resource = resource_model.objects.select_for_update().get(pk=resource_id)
    lease = lease_model.objects.filter(**{field: resource}).first()
    if not _owns(lease, session_key, token, holder_id, now or timezone.now()):
        raise (CaseLeaseLost if scope == 'case' else LeaseLost)('The operation lease is no longer held by this page.')
    return resource


def heartbeat(scope, resource_id, *, session_key, holder_id, token, now=None):
    """Extend only the existing unexpired lease; never acquire a new one."""
    resource_model, lease_model, field = _model_for(scope)
    with transaction.atomic():
        resource = resource_model.objects.select_for_update().get(pk=resource_id)
        now = now or timezone.now()
        lease = lease_model.objects.filter(**{field: resource}).first()
        if not _owns(lease, session_key, token, holder_id, now):
            raise LeaseLost('The operation lease is no longer held by this page.')
        lease.expires_at = now + LEASE_DURATION
        lease.save(update_fields=['expires_at'])
        return {'acquired': True, 'token': token, 'holder': lease.holder_name, 'expires_at': lease.expires_at}


def enforce_case_lease(request, case):
    """Require the page's case lease inside the current write transaction."""
    from ri_system.authz import AuthError, actor_from
    actor = actor_from(request.ri_principal)
    try:
        return assert_owned_locked('case', case.pk, session_key=request.session.session_key,
                                   holder_id=actor['id'], token=request.headers.get('X-Case-Lease'))
    except LeaseLost:
        raise AuthError(409, 'case_lease_lost', 'This page no longer has operation rights. Copy unsaved changes, then acquire control and reload.')


def initial_case_lease(request, case, token):
    """Atomically reserve a newly created case for the page that created it."""
    from ri_system.authz import AuthError, actor_from
    actor = actor_from(request.ri_principal)
    try:
        if not token or uuid.UUID(str(token)).version != 4:
            raise ValueError('expected a random UUID')
        result = acquire('case', case.pk, session_key=request.session.session_key, holder_id=actor['id'],
                         holder_name=actor['name'], token=token, initial_token=token)
    except ValueError:
        raise AuthError(400, 'invalid_workspace_token', 'A valid page token is required to create a case.')
    if not result['acquired']:
        raise AuthError(409, 'case_in_use', 'The case is being used by another page.')
    return result


def release(scope, resource_id, *, session_key, holder_id, token, now=None):
    resource_model, lease_model, field = _model_for(scope)
    with transaction.atomic():
        resource = resource_model.objects.select_for_update().get(pk=resource_id)
        lease = lease_model.objects.filter(**{field: resource}).first()
        if _owns(lease, session_key, token, holder_id, now or timezone.now()):
            # The runtime DB account deliberately lacks DELETE on most tables.
            lease.expires_at = now or timezone.now()
            lease.save(update_fields=['expires_at'])
            return True
    return False

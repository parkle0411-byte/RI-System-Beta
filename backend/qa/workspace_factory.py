"""Add real case leases to older disposable APIRequestFactory suites."""
import os
import uuid
from types import SimpleNamespace

from rest_framework.test import force_authenticate

from cases.models import Case
from cases.reference_leases import acquire
from ri_system.authz import actor_from


class WorkspaceFactory:
    def __init__(self, factory):
        if os.environ.get('RI_DISPOSABLE_QA') != 'true':
            raise RuntimeError('QA factory adapter requires a disposable environment')
        self.factory = factory
        self.tokens = {}

    def call(self, view, method, body, person, user=None):
        data = dict(body)
        session_key = 'qa-factory-personnel-' + str(person.pk)
        actor = actor_from(person)
        protected = view.__module__.startswith('cases.')
        if protected and view.__name__ == 'CasesView' and method.lower() == 'post':
            data.setdefault('workspaceToken', str(uuid.uuid4()))
        token = None
        if protected and data.get('caseUid'):
            try:
                case = Case.objects.filter(case_uid=data['caseUid']).first()
            except (ValueError, TypeError):
                case = None
            if case:
                existing = self.tokens.get((case.pk, person.pk))
                lease = acquire('case', case.pk, session_key=session_key, holder_id=actor['id'],
                                holder_name=actor['name'], token=existing)
                if lease['acquired']:
                    token = lease['token']
                    self.tokens[(case.pk, person.pk)] = token
        req = getattr(self.factory, method)('/', data, format='json')
        req.session = SimpleNamespace(session_key=session_key)
        if token:
            req.META['HTTP_X_CASE_LEASE'] = token
        if user is not None:
            force_authenticate(req, user=user)
        response = view.as_view()(req)
        result = getattr(response, 'data', {})
        if isinstance(result, dict) and result.get('workspaceLease') and result.get('case'):
            created = Case.objects.filter(case_uid=result['case'].get('caseUid')).first()
            if created and result['workspaceLease'].get('token'):
                self.tokens[(created.pk, person.pk)] = result['workspaceLease']['token']
        return response

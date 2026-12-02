"""Manual review of uncertain renewal associations."""
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView
from ri_system.authz import AuthError, NoStoreMixin, RIPermission, has_permission
from .models import ReferenceLineageReview
from .reference_collections import CollectionBusy, CollectionConflict, year_root
from .reference_document_actions import DocumentConflict
from .reference_document_views import _actor, _case, _error
from .reference_leases import LeaseLost
from .reference_lineage_actions import preview_link, resolve_link
from .views import visible_cases


class ReferenceLineageView(NoStoreMixin, APIView):
    permission_classes = [RIPermission]
    permission_map = {'GET': 'cases.write', 'POST': 'cases.write'}

    def get(self, request):
        action = request.query_params.get('action', 'list')
        try:
            if action == 'list':
                raw_page = request.query_params.get('page', '1')
                page = min(100000, max(1, int(raw_page))) if str(raw_page).isdigit() else 1
                queryset = ReferenceLineageReview.objects.filter(case__in=visible_cases(request.ri_principal), resolved_at__isnull=True).select_related('case').order_by('case_id')
                total = queryset.count()
                rows = queryset[(page - 1) * 100:page * 100]
                return Response({'reviews': [{'caseUid': str(row.case.case_uid), 'reference': row.case.tw_ref,
                    'insured': row.case.payload.get('originalInsured', '') if isinstance(row.case.payload, dict) else '', 'reason': row.reason} for row in rows],
                    'total': total, 'page': page, 'pageSize': 100})
            if action == 'search':
                term = str(request.query_params.get('q') or '').strip()[:100]
                if len(term) < 2:
                    return Response({'cases': []})
                rows = visible_cases(request.ri_principal).filter(parent_case__isnull=True).filter(
                    Q(tw_ref__icontains=term) | Q(reinsured_name_snapshot__icontains=term) | Q(payload__originalInsured__icontains=term)).order_by('-id')[:30]
                return Response({'cases': [{'caseUid': str(row.case_uid), 'reference': row.tw_ref,
                    'insured': row.payload.get('originalInsured', '') if isinstance(row.payload, dict) else '', 'status': row.status} for row in rows]})
            if action == 'review':
                case = _case(request, request.query_params.get('caseUid'))
                review = ReferenceLineageReview.objects.filter(case=year_root(case), resolved_at__isnull=True).first()
                return Response({'review': {'reason': review.reason} if review else None})
            if action == 'preview':
                return Response(preview_link(_case(request, request.query_params.get('caseUid')),
                                             _case(request, request.query_params.get('targetCaseUid'))))
            raise DocumentConflict('Invalid relationship review action.')
        except (DocumentConflict, CollectionConflict) as exc:
            return _error(exc)

    def post(self, request):
        if not has_permission(request.ri_principal, 'documents.write'):
            raise AuthError(403, 'PERMISSION_DENIED', 'Document management permission is required.')
        body = request.data if isinstance(request.data, dict) else {}
        try:
            if body.get('confirmed') is not True:
                raise DocumentConflict('Confirm the affected policy years before linking.')
            source, target = _case(request, body.get('caseUid')), _case(request, body.get('targetCaseUid'))
            actor, session = _actor(request)
            result = resolve_link(source, target, actor=actor['id'], session_key=session,
                                  case_token=request.headers.get('X-Case-Lease'),
                                  reference_token=request.headers.get('X-Reference-Lease'))
            return Response(result)
        except CollectionBusy as exc:
            return Response({'error': 'reference_collection_busy', 'message': str(exc), 'holder': exc.holder}, status=409)
        except (DocumentConflict, CollectionConflict, LeaseLost) as exc:
            return _error(exc)

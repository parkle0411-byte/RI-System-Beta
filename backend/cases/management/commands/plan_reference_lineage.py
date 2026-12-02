"""Read-only preview of existing policy-year links for reference documents."""
import json

from django.core.management.base import BaseCommand

from cases.models import Case
from cases.reference_lineage import plan_year_groups


class Command(BaseCommand):
    help = 'Preview reference-document policy-year grouping without changing data.'

    def add_arguments(self, parser):
        parser.add_argument('--details', action='store_true', help='Show internal case IDs and reasons for human review.')

    def handle(self, *args, **options):
        records = []
        for case in Case.objects.all().only('id', 'parent_case_id', 'tw_ref', 'case_kind', 'payload').iterator():
            payload = case.payload if isinstance(case.payload, dict) else {}
            records.append({'id': case.pk, 'parent_id': case.parent_case_id, 'tw_ref': case.tw_ref,
                            'case_kind': case.case_kind, 'renewed_from': payload.get('renewedFromTwRef'),
                            'new_or_renew': payload.get('newOrRenew'), 'previous_refs': payload.get('previousTwRefs')})
        result = plan_year_groups(records)
        if options['details']:
            self.stdout.write(json.dumps(result, ensure_ascii=False))
        else:
            self.stdout.write(json.dumps({'policyYearGroups': len(result['groups']),
                                          'yearsInGroups': sum(map(len, result['groups'])),
                                          'manualReviewRequired': len(result['review'])}))

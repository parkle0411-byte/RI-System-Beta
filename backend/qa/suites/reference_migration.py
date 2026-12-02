"""Verify lineage backfill on a populated isolated MySQL database."""
import os
import subprocess
from cases.models import Case, ReferenceLineageReview, ReferenceYearLink
from cases.reference_lineage import resolve_lineage

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
environment = dict(os.environ, MYSQL_USER='ri_app', MYSQL_PASSWORD_FILE='/run/secrets/mysql_app_password')
def migrate(target):
    result = subprocess.run(['python', 'manage.py', 'migrate', 'cases', target, '--noinput', '-v', '0'],
                            env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-1000:]

migrate('0024')
original = Case.objects.create(case_kind='original', tw_ref='QA-MIGRATION-ORIGINAL', status='closed', created_by='qa', updated_by='qa')
endorsement = Case.objects.create(case_kind='endorsement', parent_case=original, tw_ref='QA-MIGRATION-NEW',
    status='closed', payload={'previousTwRefs': ['QA-MIGRATION-OLD']}, created_by='qa', updated_by='qa')
renewal = Case.objects.create(case_kind='renewal', payload={'renewedFromTwRef': 'qa-migration-old'}, created_by='qa', updated_by='qa')
unknown = Case.objects.create(case_kind='renewal', payload={'renewedFromTwRef': 'not-found'}, created_by='qa', updated_by='qa')
manual = Case.objects.create(case_kind='original', payload={'newOrRenew': 'Renew'}, created_by='qa', updated_by='qa')
manual_with_stale_reference = Case.objects.create(case_kind='original', payload={'newOrRenew': 'Renew',
    'renewedFromTwRef': 'QA-MIGRATION-ORIGINAL'}, created_by='qa', updated_by='qa')
migrate('0028')
source_link = ReferenceYearLink.objects.get(case=original)
assert ReferenceYearLink.objects.get(case=renewal).collection_id == source_link.collection_id
assert ReferenceYearLink.objects.get(case=unknown).collection_id != source_link.collection_id
assert ReferenceLineageReview.objects.get(case=unknown).reason == 'missing_renewal_source'
assert ReferenceLineageReview.objects.get(case=manual).reason == 'missing_renewal_source'
assert ReferenceLineageReview.objects.get(case=manual_with_stale_reference).reason == 'unverified_renewal_relationship'
manual_collection = ReferenceYearLink.objects.get(case=manual).collection_id
stale_collection = ReferenceYearLink.objects.get(case=manual_with_stale_reference).collection_id
migrate('0029')
manual_review = ReferenceLineageReview.objects.get(case=manual)
assert manual_review.resolved_at is not None and manual_review.resolved_by == 'system:manual-policy-not-renewal'
assert ReferenceLineageReview.objects.get(case=manual_with_stale_reference).resolved_at is not None
assert ReferenceLineageReview.objects.get(case=unknown).resolved_at is None
assert ReferenceYearLink.objects.get(case=manual).collection_id == manual_collection
assert ReferenceYearLink.objects.get(case=manual_with_stale_reference).collection_id == stale_collection
assert ReferenceYearLink.objects.get(case=renewal).collection_id == source_link.collection_id
assert not ReferenceYearLink.objects.filter(case=endorsement).exists()
records = [
    {'id': 1, 'case_kind': 'original', 'tw_ref': 'MANUAL', 'new_or_renew': 'Renew', 'renewed_from': 'not-a-system-source'},
    {'id': 2, 'case_kind': 'renewal', 'renewed_from': 'MANUAL'},
    {'id': 3, 'case_kind': 'renewal', 'renewed_from': 'missing'},
]
assert resolve_lineage(records, 1) == {'years': [1], 'review': None}
assert resolve_lineage(records, 2) == {'years': [1, 2], 'review': None}
assert resolve_lineage(records, 3)['review'] == 'missing_renewal_source'
print('14 populated-database reference migration and lineage checks passed')

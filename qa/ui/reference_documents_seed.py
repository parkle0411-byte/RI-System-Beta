"""Synthetic cases solely for the isolated reference-document browser test."""
from copy import deepcopy
from django.db import transaction
from cases.models import Case
from cases.reference_collections import ensure_original_collection, link_renewal

payload = {'reinsuranceStructure': 'QS', 'classOfBusiness': 'Property', 'classCode': 'PAR',
           'originalInsured': 'Reference QA Original', 'reinsured': 'Reference QA Cedant',
           'currency': 'USD', 'policyFrom': '2026-01-01', 'policyTo': '2027-01-01',
           'reinsurers': [], 'transactions': [], 'claims': []}
root = Case.objects.create(case_kind='original', status='closed', tw_ref='TW-REF-QA-01',
    reinsurance_structure='QS', class_name_snapshot='Property', reinsured_name_snapshot='Reference QA Cedant',
    currency='USD', effective_date='2026-01-01', expiration_date='2027-01-01', payload=payload,
    created_by='seed', updated_by='seed')
latest = deepcopy(payload); latest.update(originalInsured='Reference QA Latest', endoEffectiveDate='2099-01-01', endorsementSeq=1, parentTwRef=root.tw_ref)
endorsement = Case.objects.create(case_kind='endorsement', parent_case=root, status='posted', tw_ref='TW-REF-QA-01-E01',
    reinsurance_structure='QS', class_name_snapshot='Property', reinsured_name_snapshot='Reference QA Cedant',
    currency='USD', effective_date='2026-01-01', expiration_date='2027-01-01', payload=latest,
    created_by='seed', updated_by='seed')
draft = deepcopy(latest); draft.update(originalInsured='Reference QA Draft', endorsementSeq=2)
Case.objects.create(case_kind='endorsement', parent_case=root, status='draft', reinsurance_structure='QS',
    class_name_snapshot='Property', reinsured_name_snapshot='Reference QA Cedant', currency='USD',
    effective_date='2026-01-01', expiration_date='2027-01-01', payload=draft, created_by='seed', updated_by='seed')
renewal_payload = deepcopy(payload); renewal_payload.update(originalInsured='Reference QA Renewal', renewedFromTwRef=endorsement.tw_ref)
renewal = Case.objects.create(case_kind='renewal', status='posted', tw_ref='TW-REF-QA-02', reinsurance_structure='QS',
    class_name_snapshot='Property', reinsured_name_snapshot='Reference QA Cedant', currency='USD',
    effective_date='2027-01-01', expiration_date='2028-01-01', payload=renewal_payload, created_by='seed', updated_by='seed')
ensure_original_collection(root)
with transaction.atomic():
    link_renewal(endorsement, renewal, session_key='synthetic-seed', holder_id='seed')
manual_payload = deepcopy(payload); manual_payload.update(originalInsured='Reference QA Manual Renew', newOrRenew='Renew')
manual = Case.objects.create(case_kind='original', status='draft', reinsurance_structure='QS',
    class_name_snapshot='Property', reinsured_name_snapshot='Reference QA Cedant', currency='USD',
    effective_date='2026-01-01', expiration_date='2027-01-01', payload=manual_payload,
    created_by='seed', updated_by='seed')
ensure_original_collection(manual)
print('reference document browser fixtures seeded')

"""Isolated MySQL integration checks for shared reference documents and leases."""
import base64
import json
import os
import threading
import uuid
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import Client
from cases.models import Case, ReferenceDocument, ReferenceLineageReview
from cases.reference_collections import ensure_original_collection
from personnel.models import Personnel

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
checks = []


def check(name, condition, detail=''):
    assert condition, (name, detail)
    checks.append(name)


def actor(name, role):
    person = Personnel.objects.create(name=name, email=f'{name.lower()}@example.invalid', department='reinsurance', role_code=role,
                                      is_split_eligible=True, created_by='qa', updated_by='qa', account_status='active')
    user = get_user_model().objects.create_user(username='reference-' + name, password='Temporary-qa-91!')
    person.auth_user_id = str(user.pk)
    person.save()
    client = Client(enforce_csrf_checks=True, HTTP_HOST='localhost', raise_request_exception=False)
    client.force_login(user)
    client.get('/api/auth/csrf')
    return client


def post(client, path, data, **headers):
    return client.post(path, data=json.dumps(data), content_type='application/json',
                       HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value, **headers)


one, two, finance = actor('One', 'sales'), actor('Two', 'sales'), actor('Finance', 'accounting')
manual = Case.objects.create(case_kind='original', status='draft', payload={'newOrRenew': 'Renew'}, created_by='qa', updated_by='qa')
ensure_original_collection(manual)
check('manually entered Renew never needs relationship review', not ReferenceLineageReview.objects.filter(case=manual).exists())
manual_stale = Case.objects.create(case_kind='original', status='draft', payload={'newOrRenew': 'Renew',
    'renewedFromTwRef': 'STALE-REFERENCE'}, created_by='qa', updated_by='qa')
ensure_original_collection(manual_stale)
check('manually entered policy does not infer a source from a stale reference',
      not ReferenceLineageReview.objects.filter(case=manual_stale).exists())
unlinked_renewal = Case.objects.create(case_kind='renewal', status='draft', payload={}, created_by='qa', updated_by='qa')
ensure_original_collection(unlinked_renewal)
check('system renewal still requires review if its source is missing',
      ReferenceLineageReview.objects.filter(case=unlinked_renewal, reason='missing_renewal_source', resolved_at__isnull=True).exists())
case = Case.objects.create(case_kind='original', status='draft', payload={}, created_by='qa', updated_by='qa')
uid = str(case.case_uid)
lock = {'caseUid': uid, 'scope': 'case', 'action': 'acquire'}
a = post(one, '/api/workspace-lease', lock)
b = post(two, '/api/workspace-lease', lock)
check('first page acquires case', a.status_code == 200 and a.json()['acquired'], a.content[:300])
check('second page is read-only', b.status_code == 200 and not b.json()['acquired'] and b.json()['holder'] == 'One', b.content[:300])
blocked = post(two, '/api/case-documents', {'caseUid': uid, 'kind': 'offer', 'filename': 'offer.pdf',
               'base64': base64.b64encode(b'%PDF-qa').decode()})
check('direct evidence API cannot bypass case lease', blocked.status_code == 409 and blocked.json()['error'] == 'case_lease_lost', blocked.content[:300])
# The reference editor is shared by Case and Accounting. Case edits need its
# page lease; Accounting remains independent as requested by the owner.
posted = Case.objects.create(case_kind='original', status='posted', tw_ref='REF-LEASE-POSTED',
    payload={'reinsurers': [], 'statementNo': 'before'}, created_by='qa', updated_by='qa')
posted_uid = str(posted.case_uid)
posted_lock = post(one, '/api/workspace-lease', {'caseUid': posted_uid, 'scope': 'case', 'action': 'acquire'})
reference_change = {'caseUid': posted_uid, 'rowVersion': posted.row_version, 'statementNo': 'from accounting'}
blocked_ref = post(two, '/api/case-reconciliation-references', reference_change)
check('case reference editor cannot bypass another page lease', blocked_ref.status_code == 409 and
      blocked_ref.json()['error'] == 'case_lease_lost', blocked_ref.content[:300])
accounting_ref = post(two, '/api/accounting-reconciliation-references', reference_change)
check('Accounting reference editor is independent of the case lease', accounting_ref.status_code == 200,
      accounting_ref.content[:300])
posted.refresh_from_db()
owner_ref = post(one, '/api/case-reconciliation-references', {'caseUid': posted_uid,
    'rowVersion': posted.row_version, 'statementNo': 'from case'}, HTTP_X_CASE_LEASE=posted_lock.json()['token'])
check('case lock holder can edit its references', owner_ref.status_code == 200, owner_ref.content[:300])
finance_ref = post(finance, '/api/accounting-reconciliation-references', {'caseUid': posted_uid,
    'rowVersion': posted.row_version, 'statementNo': 'not permitted'})
check('Accounting reference route retains existing editor permissions', finance_ref.status_code == 403, finance_ref.content[:300])
ref = post(two, '/api/workspace-lease', {'caseUid': uid, 'scope': 'reference', 'action': 'acquire'})
check('reference lock independent of case lock', ref.status_code == 200 and ref.json()['acquired'], ref.content[:300])
rh = {'HTTP_X_REFERENCE_LEASE': ref.json()['token']}
manifest = [{'filename': 'survey.pdf', 'kind': 'survey'}, {'filename': 'broken.pdf', 'kind': 'other', 'otherKind': 'Inspection'}]
begin = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'begin', 'requestId': str(uuid.uuid4()), 'files': manifest}, **rh)
check('batch starts with document lock', begin.status_code == 200, begin.content[:300])
batch = begin.json()
for index, data in enumerate([b'%PDF-test', b'not a PDF']):
    staged = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'stage', 'batchId': batch['batchId'],
        'itemId': batch['items'][index]['id'], 'base64': base64.b64encode(data).decode()}, **rh)
    check('stage file ' + str(index), staged.status_code == 200, staged.content[:300])
commit = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'commit', 'batchId': batch['batchId']}, **rh)
check('valid file saved while invalid file reported', commit.status_code == 200 and commit.json()['completed']
      and 'documentId' in commit.json()['items'][0] and commit.json()['items'][1]['error'], commit.content[:400])
repeat = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'commit', 'batchId': batch['batchId']}, **rh)
check('commit retry is idempotent', repeat.json() == commit.json(), repeat.content[:300])
check('one active document', ReferenceDocument.objects.count() == 1)
listed = two.get('/api/reference-documents', {'caseUid': uid}, HTTP_HOST='localhost')
check('list displays original uploader name', listed.status_code == 200 and listed.json()['documents'][0]['uploadedByName'] == 'Two', listed.content[:300])
doc_id = commit.json()['items'][0]['documentId']
bad_delete = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'delete', 'documentId': doc_id, 'reason': ''}, **rh)
check('deletion requires a reason', bad_delete.status_code == 409, bad_delete.content[:300])
deleted = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'delete', 'documentId': doc_id, 'reason': 'Outdated survey'}, **rh)
check('delete succeeds with independent reference lock', deleted.status_code == 200, deleted.content[:300])
restored = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'restore', 'documentId': doc_id, 'filename': 'survey.pdf'}, **rh)
check('restore preserves the file', restored.status_code == 200, restored.content[:300])
events = two.get('/api/reference-documents', {'caseUid': uid, 'action': 'events', 'documentId': doc_id}, HTTP_HOST='localhost')
check('delete and restore history is kept', events.status_code == 200 and [x['action'] for x in events.json()['events']] == ['upload', 'delete', 'restore'], events.content[:400])
replacement_key = str(uuid.uuid4())
replace_data = {'caseUid': uid, 'action': 'replace', 'documentId': doc_id, 'filename': 'survey-v2.pdf',
                'base64': base64.b64encode(b'%PDF-version2').decode(), 'requestId': replacement_key}
replacement = post(two, '/api/reference-documents', replace_data, **rh)
replacement_retry = post(two, '/api/reference-documents', replace_data, **rh)
check('replacement retry keeps one new version', replacement.status_code == 200 and replacement.json()['version']['number'] == 2
      and replacement_retry.json()['version']['id'] == replacement.json()['version']['id'], replacement.content[:300])
new_list = two.get('/api/reference-documents', {'caseUid': uid}, HTTP_HOST='localhost').json()['documents']
check('current version is visible in shared list', new_list[0]['currentVersion'] == 2, repr(new_list))
resume = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'begin', 'requestId': str(uuid.uuid4()),
              'files': [{'filename': 'first.pdf', 'kind': 'survey'}, {'filename': 'second.pdf', 'kind': 'survey'}]}, **rh).json()
post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'stage', 'batchId': resume['batchId'],
     'itemId': resume['items'][0]['id'], 'base64': base64.b64encode(b'%PDF-first').decode()}, **rh)
pending = two.get('/api/reference-documents', {'caseUid': uid, 'action': 'pending'}, HTTP_HOST='localhost').json()['batches']
resumed = next(item for item in pending if item['id'] == resume['batchId'])
check('interrupted batch exposes staged and pending files for resumption',
      [item['status'] for item in resumed['items']] == ['valid', 'pending'], repr(resumed))
post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'stage', 'batchId': resume['batchId'],
     'itemId': resume['items'][1]['id'], 'base64': base64.b64encode(b'%PDF-second').decode()}, **rh)
resumed_commit = post(two, '/api/reference-documents', {'caseUid': uid, 'action': 'commit', 'batchId': resume['batchId']}, **rh)
check('resumed batch publishes both files', resumed_commit.status_code == 200 and
      all('documentId' in item for item in resumed_commit.json()['items']), resumed_commit.content[:400])
unreadable = finance.get('/api/reference-documents', {'caseUid': uid}, HTTP_HOST='localhost')
check('finance has no document read access', unreadable.status_code == 403, unreadable.content[:300])

first_endorsement = Case.objects.create(case_kind='endorsement', parent_case=case, status='posted',
    payload={'originalInsured': 'Latest insured', 'endoEffectiveDate': '2099-01-01', 'reinsurers': []},
    created_by='qa', updated_by='qa')
Case.objects.create(case_kind='endorsement', parent_case=case, status='reversed', payload={}, created_by='qa', updated_by='qa')
Case.objects.create(case_kind='endorsement', parent_case=case, status='draft', payload={}, created_by='qa', updated_by='qa')
preview = one.get('/api/cases', {'caseUid': uid, 'latest': '1'}, HTTP_HOST='localhost')
check('preview chooses latest announced case even when future-dated', preview.status_code == 200 and
      preview.json()['case']['caseUid'] == str(first_endorsement.case_uid) and
      preview.json()['preview']['rowVersion'] == first_endorsement.row_version, preview.content[:400])

# Real concurrent database sessions must not both acquire the same free case.
parallel = Case.objects.create(case_kind='original', status='draft', payload={}, created_by='qa', updated_by='qa')
barrier = threading.Barrier(2)
out = []
def contender(client):
    close_old_connections()
    try:
        barrier.wait(timeout=10)
        response = post(client, '/api/workspace-lease', {'caseUid': str(parallel.case_uid), 'scope': 'case', 'action': 'acquire'})
        out.append((response.status_code, response.json().get('acquired')))
    finally:
        connection.close()
t1, t2 = threading.Thread(target=contender, args=(one,)), threading.Thread(target=contender, args=(two,))
t1.start(); t2.start(); t1.join(20); t2.join(20)
check('concurrent MySQL acquisition has exactly one winner', sorted(out) == [(200, False), (200, True)], repr(out))
print(f'{len(checks)} reference document integration checks passed')

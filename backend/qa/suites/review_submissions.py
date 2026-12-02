"""Review cancellation scopes and recovery of pre-existing currency partitions."""
from pathlib import Path

from django.test import override_settings

exec(Path('/app/qa/suites/finance_workflow.py').read_text().split('class Done(Exception):')[0])
from legacy.models import ImportBatch, LegacyAudit, LegacyTransaction


def listing():
    response = fin.get('/api/accounting?view=list&legacy=open')
    assert response.status_code == 200, response.content[:400]
    return response.json()


def find_row(body, number):
    return next(row for row in body['transactionRows'] if row['txNo'] == number)


def find_batch(body, number):
    batch_id = find_row(body, number)['reviewBatchId']
    return next(batch for batch in body['reviewBatches'] if batch['id'] == batch_id)


def send_cancel(batch, scope='batch', members=None):
    return api(fin, {
        'action': 'cancel_review_batch',
        'reviewBatchId': batch['id'],
        'scope': scope,
        'reason': 'QA cancellation by original submission',
        'members': batch['members'] if members is None else members,
    })


def legacy_fixture(import_batch, index, currency, ref):
    number = f'QA-OLD-{index:03}'
    return LegacyTransaction.objects.create(
        number=number, reference=ref, currency=currency, revenue_month='2026-11',
        status='confirmed', batch=import_batch, first_confirmed_at=timezone.now(),
        data={
            'reference': ref, 'currency': currency, 'kind': 'premium', 'rule': 'ordinary',
            'insured': 'QA Legacy Insured', 'insuredCn': '測試保戶', 'cedant': 'QA Cedant',
            'party': 'QA Legacy Reinsurer', 'effectiveDate': '2026-11-05', 'expiryDate': '2027-11-05',
            'cedantDays': 90, 'reinsurerDays': 90,
            'amounts': {'premium': 1000, 'cedantNet': 1000, 'reinsurerNet': 800, 'brokerage': 200},
        },
    )


with transaction.atomic():
    fin = client('submission', 'accounting')
    native = fixture('QA-SHARED-REF', currency='TWD')
    native_other = fixture('QA-SHARED-REF-SECOND', currency='TWD')
    native_numbers = [leg(case, 'Leg 1') for case in [native, native_other]]
    assert review(list(zip([native, native_other], native_numbers)), date='2026-11-20').status_code == 200
    assert register([(native, native_numbers[0], 1000, 0), (native_other, native_numbers[1], 1000, 0)], 2000).status_code == 200

    import_batch = ImportBatch.objects.create(
        filename='review-fixture.xlsx', sha256='d' * 64,
        storage_key='qa/review-fixture.xlsx', status='imported', created_by='qa',
    )
    imported = [
        legacy_fixture(import_batch, index, 'TWD' if index < 53 else 'USD',
                       'QA-SHARED-REF' if index < 2 else f'QA-OTHER-{index}')
        for index in range(56)
    ]
    numbers = [item.number + '-T1' for item in imported]
    with override_settings(AUDIT_LOG_PAUSED=True):
        response = api(fin, {
            'action': 'review_accounts', 'date': '2026-11-27', 'reference': 'QA Legacy submission',
            'members': [{'caseUid': str(item.pk), 'txNo': number, 'rowVersion': item.version}
                        for item, number in zip(imported, numbers)],
        })
    assert response.status_code == 200, response.content
    submission = FinanceReconciliationBatch.objects.get(pk=response.json()['reviewBatchId']).submission_id
    partitions = list(FinanceReconciliationBatch.objects.filter(submission_id=submission).order_by('currency'))
    check('legacy audit retains the original IDs for both currency records',
          {str(e.pk) for e in partitions} ==
          set(LegacyAudit.objects.filter(entity=str(imported[0].pk), action='finance_accounts_reviewed')
              .values_list('after__financeOperation__reviewEventIds', flat=True).get()))
    # Simulate the date before this migration: the immutable operation audit is the only link.
    FinanceReconciliationBatch.objects.filter(submission_id=submission).update(submission_id=None)
    body = listing()
    batch = find_batch(body, numbers[0])
    check('historical operations recover all 56 accounts from their legacy audit link',
          {m['txNo'] for m in batch['members']} == set(numbers) and set(batch['currencies']) == {'TWD', 'USD'})
    check('the same TW Ref does not link the earlier native cash receipts into the recovered batch',
          all(find_row(body, number)['reviewBatchId'] != batch['id'] for number in native_numbers))

    single = next(member for member in batch['members'] if member['txNo'] == numbers[2])
    assert send_cancel(batch, 'account', [single]).status_code == 200
    batch = find_batch(listing(), numbers[0])
    check('the cancellation shows 52 TWD and 3 USD after one TWD member was cancelled',
          len(batch['members']) == 55 and sum(m['currency'] == 'TWD' for m in batch['members']) == 52)
    check('a stale TWD-only request is rejected even through the TWD event ID',
          send_cancel(batch, members=[m for m in batch['members'] if m['currency'] == 'TWD']).status_code == 409)
    response = send_cancel(batch)
    check('whole historical submission can be cancelled with active receipts in another submission',
          response.status_code == 200, response.content)
    body = listing()
    check('all 55 return to Unreconciled and both earlier receipts stay reviewed and settled',
          all(not find_row(body, number)['financeReviewed'] for number in numbers)
          and all(find_row(body, number)['financeReviewed'] and find_row(body, number)['outstanding'] == 0
                  for number in native_numbers))
    events = FinanceReconciliationBatch.objects.filter(pk__in=[event.pk for event in partitions])
    check('cancelled currency records still contain their full original transaction lists',
          sorted((event.currency, len(event.members), event.status) for event in events)
          == [('TWD', 53, 'cancelled'), ('USD', 3, 'cancelled')])

    # Native events from this server when Audit was paused have no reliable old cross-currency link.
    pending = [fixture('QA-UNLINKED-USD'), fixture('QA-UNLINKED-TWD', currency='TWD')]
    pending_nos = [leg(case, 'Leg 1') for case in pending]
    with override_settings(AUDIT_LOG_PAUSED=True):
        for case, number in zip(pending, pending_nos):
            assert review([(case, number)], reference='Same day, same reference').status_code == 200
    FinanceReconciliationBatch.objects.filter(reference='Same day, same reference').update(submission_id=None)
    body = listing()
    check('matching date, actor, party and reference alone never link old submissions',
          find_batch(body, pending_nos[0])['id'] != find_batch(body, pending_nos[1])['id'])

    proven = [fixture('QA-AUDIT-USD'), fixture('QA-AUDIT-TWD', currency='TWD')]
    proven_nos = [leg(case, 'Leg 1') for case in proven]
    assert review(list(zip(proven, proven_nos)), reference='Native audit link').status_code == 200
    FinanceReconciliationBatch.objects.filter(reference='Native audit link').update(submission_id=None)
    body = listing()
    check('a historical native audit also proves a cross-currency submission',
          {m['txNo'] for m in find_batch(body, proven_nos[0])['members']} == set(proven_nos))
    transaction.set_rollback(True)

print(f'{len(checks)}/{len(checks)} passed original review submission checks')

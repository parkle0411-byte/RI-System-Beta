"""AUW legacy rows settle with Howden Specialty Limited (owner decision 2026-12-02). Disposable MySQL only.

The Register names Lloyd's Underwriter Syndicate No. 0609 AUW (Facility) as the reinsurer; Accounting shows the
bound Foreign RI Broker Howden Specialty Limited as the counterparty (as native AUW Cases do), while the Legacy
record, Production and Dashboard keep the AUW name and the AUW payment rule (month-end + 120 days).
"""
import os
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from legacy.ledger import settlement_name
from legacy.models import ImportBatch, LegacyTransaction
from personnel.models import Personnel
from qa.accounting_full import accounting_get

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
checks = []
def check(name, ok, detail=''):
    assert ok, (name, detail)
    checks.append(name); print('PASS ' + name, flush=True)

AUW = "Lloyd's Underwriter Syndicate No. 0609 AUW (Facility)"
HOWDEN = 'Howden Specialty Limited'
u = get_user_model().objects.create_user(username='qa-auw-admin', password='Auw-Howden-QA-9!')
Personnel.objects.create(name='QA AUW admin', department='reinsurance', role_code='admin', auth_user_id=str(u.pk),
                         account_status='active', created_by='qa', updated_by='qa')
admin = Client(HTTP_HOST='localhost'); admin.force_login(u)

check('settlement name: AUW (any spacing/case) is Howden; other Facility names drop (Facility); plain names unchanged',
      settlement_name(LegacyTransaction(data={'party': AUW})) == HOWDEN
      and settlement_name(LegacyTransaction(data={'party': "lloyd's underwriter  syndicate no. 0609 auw (facility)"})) == HOWDEN
      and settlement_name(LegacyTransaction(data={'party': 'Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)'})) == 'Swiss Re Asia Pte. Ltd., Hong Kong Branch'
      and settlement_name(LegacyTransaction(data={'party': HOWDEN})) == HOWDEN
      and settlement_name(LegacyTransaction(data={'party': 'QA Plain Re'})) == 'QA Plain Re')

batch = ImportBatch.objects.create(filename='', sha256='a' * 64, storage_key='', status='imported', created_by='qa')
amounts = dict(premium=1000, commission=100, tax=0, brokerage=50, claim=0, cedantNet=900, reinsurerNet=850)
def row(number, party, rule, historical=False, kind='premium', amounts=amounts, settled=('', '')):
    data = dict(reference='AUW-' + number, currency='USD', kind=kind, insured='AUW insured', insuredCn='', cedant='AUW cedant', party=party,
                classOfBusiness='Property', classCode='PD', ae='QA AUW admin', effectiveDate='2026-11-01', expiryDate='2027-11-01', rule=rule,
                cedantDays=90, reinsurerDays=90, share=100, statementNo='SOA-' + number, reinsurerRef='', newRenew='New', amounts=amounts,
                importSettlement={'cedant': settled[0], 'reinsurer': settled[1]}, lossDate='2026-11-10', claimIssueDate='2026-11-12')
    return LegacyTransaction.objects.create(number=number, original_serial=number, reference=data['reference'], currency='USD',
        revenue_month='2026-11', status='confirmed', historical=historical, batch=batch,
        first_confirmed_at=timezone.make_aware(timezone.datetime(2026, 11, 5, 10, 0)), data=data, original={'流水號': number},
        fx_snapshot=dict(rate=30, incomeTwd=1500, premiumTwd=30000, people=[dict(name='QA AUW admin', income=1500)]))
row('AUW1', AUW, 'auw')
row('AUW2', AUW, 'auw', historical=True, settled=('CR-1', 'RP-1'))
row('AUW3', AUW, 'auw', kind='claim', amounts=dict(amounts, premium=0, commission=0, brokerage=0, claim=300, cedantNet=-300, reinsurerNet=-300))
row('ORD1', 'QA Ordinary Re', 'ordinary')

legs = {x['txNo']: x for x in accounting_get(admin, '?view=list').json()['transactionRows'] if x.get('origin') == 'legacy'}
check('Accounting: the reinsurer side of an open AUW premium row is Howden Specialty Limited; the Cedant side is the Cedant',
      legs['AUW1-T2']['partyName'] == HOWDEN and legs['AUW1-T1']['partyName'] == 'AUW cedant', (legs['AUW1-T2']['partyName'], legs['AUW1-T1']['partyName']))
check('Accounting: historical AUW rows and AUW claims also settle with Howden',
      legs['AUW2-T2']['partyName'] == HOWDEN and legs['AUW3-C1-T1']['partyName'] == HOWDEN and legs['AUW3-C1-T2']['partyName'] == 'AUW cedant',
      (legs['AUW2-T2']['partyName'], legs['AUW3-C1-T1']['partyName']))
check('Accounting: an ordinary reinsurer is unchanged', legs['ORD1-T2']['partyName'] == 'QA Ordinary Re')
due = legs['AUW1-T2']['contractDueDate']
base = date.fromisoformat(due) - timedelta(days=120)
check('the AUW payment rule still applies: month-end + 120 days, Accounting date 10 days earlier',
      (base + timedelta(days=1)).day == 1 and legs['AUW1-T2']['dueDate'] == (date.fromisoformat(due) - timedelta(days=10)).isoformat(),
      (due, legs['AUW1-T2'].get('dueDate')))
check('the ordinary row keeps its 90-day terms (not month-end + 120)', legs['ORD1-T2']['contractDueDate'] != due, legs['ORD1-T2'].get('contractDueDate'))

t = LegacyTransaction.objects.get(number='AUW1')
check('the Legacy record keeps the AUW name and rule', t.data['party'] == AUW and t.data['rule'] == 'auw')
d = admin.get('/api/legacy?id=' + str(t.uid)).json()
check('Legacy detail still shows the AUW reinsurer', AUW in str(d), str(d)[:300])
rows = admin.get('/api/production-report?month=2026-11').json()
text = str(rows)
check('Production lists the AUW rows under the AUW reinsurer, not Howden', 'AUW-AUW1' in text and AUW in text and HOWDEN not in text)
print(f'{len(checks)} AUW / Howden checks passed')

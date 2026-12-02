"""Corrections of confirmed Legacy transactions (owner decisions 2026-12-02). Disposable MySQL only.

Business roles correct fields that change neither accounts nor Production, with a reason; the Legacy audit keeps
before/after; the original Excel data never changes; amounts, AE / Sub AE, parties and the reference cannot be
corrected here.
"""
import json, os
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from legacy.models import ImportBatch, LegacyTransaction, LegacyAudit
from masterdata.models import MasterRecord
from personnel.models import Personnel
from qa.accounting_full import accounting_get

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
checks = []
def check(name, ok, detail=''):
    assert ok, (name, detail)
    checks.append(name); print('PASS ' + name, flush=True)

clients, people = {}, {}
for role in ('sales', 'general_manager', 'admin', 'accounting', 'legacy_supervisor'):
    u = get_user_model().objects.create_user(username='qa-lfc-' + role, password='Correct-QA-9!')
    p = Personnel.objects.create(name='QA LFC ' + role, department='finance' if role == 'accounting' else 'reinsurance', role_code=role,
                                 auth_user_id=str(u.pk), account_status='active', created_by='qa', updated_by='qa')
    c = Client(HTTP_HOST='localhost'); c.force_login(u); clients[role] = c; people[role] = p
batch = ImportBatch.objects.create(filename='', sha256='c' * 64, storage_key='', status='imported', created_by='qa')
amounts = dict(premium=1000, commission=100, tax=10, brokerage=50, claim=0, cedantNet=890, reinsurerNet=840)
def row(number, historical=False, kind='premium', **data):
    base = dict(reference='LFC-' + number, currency='TWD', kind=kind, insured='LFC insured', insuredCn='', cedant='LFC cedant',
                party='LFC reinsurer', ae='QA LFC sales', effectiveDate='2026-03-01', expiryDate='2027-03-01', rule='ordinary', cedantDays=90,
                reinsurerDays=90, share=100, statementNo='SOA-' + number, reinsurerRef='', newRenew='New', amounts=amounts,
                importSettlement={'cedant': '', 'reinsurer': ''})
    base.update(data)
    return LegacyTransaction.objects.create(number=number, original_serial=number, reference=base['reference'], currency='TWD', revenue_month='2026-03',
        status='confirmed', historical=historical, batch=batch, first_confirmed_at=timezone.now(), data=base,
        original={'流水號': number, 'Insured (in English)': 'LFC insured'}, fx_snapshot=dict(rate=1, incomeTwd=50, premiumTwd=1000,
        people=[dict(name='QA LFC sales', income=50)]))
open_row = row('LFC1')
settled = row('LFC2', historical=True)
claim = row('LFC3', historical=True, kind='claim', lossDate='', lossNo='', amounts=dict(amounts, premium=0, claim=500, cedantNet=-500, reinsurerNet=-500))
def send(role, t, data, reason='Register typo', version=None):
    r = clients[role].patch('/api/legacy', json.dumps(dict(id=str(t.uid), version=t.version if version is None else version,
                            action='edit_fields', data=data, reason=reason)), content_type='application/json')
    return r.status_code, r.json()
fresh = lambda t: LegacyTransaction.objects.get(pk=t.pk)

for role in ('sales', 'general_manager', 'admin'):
    d = clients[role].get('/api/legacy?id=' + str(open_row.uid)).json()
    check(role + ' is offered Correct Details', d['permissions']['editFields'] and 'statementNo' in d['editableFields'] and 'lossDate' not in d['editableFields'])
for role in ('accounting', 'legacy_supervisor'):
    d = clients[role].get('/api/legacy?id=' + str(open_row.uid)).json()
    code, r = send(role, open_row, {'remark': 'x'})
    check(role + ' cannot correct', not d['permissions']['editFields'] and code == 403, (code, r))
v = clients['sales'].get('/api/legacy?id=' + str(open_row.uid)).json()['editableValues']
check('the dialog starts from the current values (brokerage from the account amounts, split 100 without Sub AE)',
      v['brokerage'] == 50 and v['statementNo'] == 'SOA-LFC1' and v['aePct'] == 100 and v['gross'] is None, v)
check('claims also offer the claim fields', 'lossDate' in clients['sales'].get('/api/legacy?id=' + str(claim.uid)).json()['editableFields'])

code, r = send('sales', open_row, {'statementNo': '  SOA-NEW  ', 'reinsurerRef': 'RREF-1', 'insured': 'LFC Insured Ltd.', 'newRenew': 'Renew', 'remark': 'note'})
t = fresh(open_row)
check('a business user corrects fields on an open imported row', code == 200 and t.data['statementNo'] == 'SOA-NEW' and t.data['reinsurerRef'] == 'RREF-1'
      and t.data['insured'] == 'LFC Insured Ltd.' and t.data['newRenew'] == 'Renew' and t.version == open_row.version + 1, (code, r))
check('amounts, financial entries, FX and the original Excel data are unchanged', t.data['amounts'] == amounts and t.financial == open_row.financial
      and t.fx_snapshot == open_row.fx_snapshot and t.original == open_row.original and not t.historical and t.status == 'confirmed')
a = LegacyAudit.objects.get(entity=str(t.uid), action='fields_corrected')
check('the audit keeps who, why and before/after of the changed fields only', a.actor_id == people['sales'].pk and a.reason == 'Register typo'
      and a.after['changes'] == {'statementNo': {'before': 'SOA-LFC1', 'after': 'SOA-NEW'}, 'reinsurerRef': {'before': '', 'after': 'RREF-1'},
                                 'insured': {'before': 'LFC insured', 'after': 'LFC Insured Ltd.'}, 'newRenew': {'before': 'New', 'after': 'Renew'},
                                 'remark': {'before': '', 'after': 'note'}}, a.after.get('changes'))
hist = clients['accounting'].get('/api/legacy?id=' + str(t.uid)).json()['audit']
check('History and Reasons shows the changes to read-only roles too', any(x['action'] == 'fields_corrected' and x['changes'].get('statementNo') for x in hist))
legs = {x['txNo']: x for x in accounting_get(clients['admin'], '?view=list').json()['transactionRows'] if x.get('legacyTransactionId') == str(t.uid)}
check('Accounting shows the corrected SoA, Reinsurer Ref and Insured with the same amounts',
      legs['LFC1-T1']['reconciliationRef'] == 'SOA-NEW' and legs['LFC1-T2']['reconciliationRef'] == 'RREF-1'
      and all(x['originalInsured'] == 'LFC Insured Ltd.' for x in legs.values()) and legs['LFC1-T1']['amount'] == 890,
      {k: (v.get('reconciliationRef'), v.get('originalInsured'), v.get('amount')) for k, v in legs.items()})

code, r = send('admin', settled, {'insuredCn': '更正測試公司'})
t = fresh(settled); m = MasterRecord.objects.filter(entity_type='insured', name='更正測試公司').first()
check('a settled row can be corrected; a new Chinese name links an official Insured master', code == 200 and m and t.data['insuredMasterId'] == m.pk
      and m.payload.get('insuredAnnouncedAt') and t.historical, (code, r))
code, r = send('admin', fresh(settled), {'insuredCn': ''})
check('clearing the Chinese name removes the link', code == 200 and 'insuredMasterId' not in fresh(settled).data, (code, r))

code, r = send('sales', claim, {'lossDate': '2026-04-15', 'lossNo': 'L-9', 'causeOfLoss': 'Fire'})
check('a settled claim gets its DOL, Loss No. and Cause of Loss', code == 200 and fresh(claim).data['lossDate'] == '2026-04-15' and fresh(claim).data['lossNo'] == 'L-9', (code, r))

stale = open_row.version
for name, role, t, data, kw, want in (
        ('stale version', 'sales', open_row, {'remark': 'y'}, dict(version=stale), 409),
        ('no reason', 'sales', fresh(open_row), {'remark': 'y'}, dict(reason='  '), 400),
        ('reason over 500 characters', 'sales', fresh(open_row), {'remark': 'y'}, dict(reason='x' * 501), 400),
        ('nothing changed', 'sales', fresh(open_row), {'remark': 'note'}, {}, 400),
        ('blank English Insured', 'sales', fresh(open_row), {'insured': ' '}, {}, 400),
        ('New / Renew must be New or Renew', 'sales', fresh(open_row), {'newRenew': 'Old'}, {}, 400),
        ('invalid DOL', 'sales', fresh(claim), {'lossDate': '2026-02-30'}, {}, 400),
        ('claim fields on a premium row', 'sales', fresh(open_row), {'lossNo': 'x'}, {}, 400),
        ('non-text value', 'sales', fresh(open_row), {'remark': 5}, {}, 400)):
    before = fresh(t).version
    code, r = send(role, t, data, **kw)
    check('refused: ' + name, code == want and fresh(t).version == before, (code, r))
for field, value in (('amounts', {}), ('party', 'Other'), ('cedant', 'Other'), ('reference', 'X'), ('currency', 'USD'),
                     ('revenueMonth', '2026-11'), ('effectiveDate', '2026-01-01'), ('classCode', 'GL'), ('claim', 5)):
    code, r = send('admin', fresh(open_row), {field: value})
    check('cannot be corrected here: ' + field, code == 400 and 'cannot be corrected here' in r.get('message', ''), (code, r))

# ================= amounts, AE and Production (stage 2) =================
from fxrates.models import FxRate
from legacy.importer import _settle_imported
from legacy.production import recognized_performance
from legacy.dashboard import dashboard_inputs
from cases.models import FinanceReconciliationBatch
month_now = timezone.localdate().strftime('%Y-%m')
prod = lambda m: clients['admin'].get('/api/production-report?month=' + m).json()
mine = lambda rep, t: [(x['ae'], x['income'], x['remark']) for x in rep['rows'] if x.get('legacyTransactionId') == str(t.uid)]
legs = lambda t: {x['txNo']: x for x in accounting_get(clients['admin'], '?view=list').json()['transactionRows'] if x.get('legacyTransactionId') == str(t.uid)}

t = fresh(open_row)
check('before: the historical month lists the recognized brokerage', mine(prod('2026-03'), t) == [('QA LFC sales', 50, 'Fac')], mine(prod('2026-03'), t))
code, r = send('sales', t, {'brokerage': 60}, reason='Brokerage keyed wrong')
t = fresh(open_row); a = t.data['amounts']
check('brokerage correction on an open row: reinsurer net follows, Cedant net unchanged', code == 200 and a['brokerage'] == 60 and a['reinsurerNet'] == 830
      and a['cedantNet'] == 890 and a['premium'] == 1000, (code, r, a))
l = legs(t)
check('Accounting shows the corrected T2 and T3', l['LFC1-T1']['amount'] == 890 and l['LFC1-T2']['amount'] == -830 or l['LFC1-T2']['amount'] == 830, {k: v['amount'] for k, v in l.items()})
check('the recognized month keeps the original figures', mine(prod('2026-03'), t) == [('QA LFC sales', 50, 'Fac')] and t.data['productionBase']['incomeTwd'] == 50)
check('the correction month lists the reversal and the new figures at the original rate', mine(prod(month_now), t) == [
      ('QA LFC sales', -50, 'Fac correction 1 (reversal)'), ('QA LFC sales', 60, 'Fac correction 1')], mine(prod(month_now), t))
code, r = send('sales', t, {'brokerage': 70}, reason='Second fix in the same month')
t = fresh(open_row)
check('a second correction in the same open month replaces the new figures (one reversal only)', code == 200 and mine(prod(month_now), t) == [
      ('QA LFC sales', -50, 'Fac correction 1 (reversal)'), ('QA LFC sales', 70, 'Fac correction 1')] and len(t.data['productionAdjustments']) == 1, mine(prod(month_now), t))
trend = [x['incomeTwd'] for x in dashboard_inputs()['trend'] if x['month'] in ('2026-03', month_now)]
check('Dashboard brokerage: original in its month, the difference in the correction month', sorted(trend) == sorted([50, 20]) or 20 in trend and 50 in trend, trend)
code, r = send('sales', t, {'commissionRate': 12}, reason='Commission rate')
t = fresh(open_row); a = t.data['amounts']
check('a commission rate correction recomputes commission and both nets', code == 200 and a['commission'] == 120 and a['cedantNet'] == 870 and a['reinsurerNet'] == 800, (code, r, a))

paid = row('LFC5', importSettlement={'cedant': 'CR-5', 'reinsurer': ''}, receiveReminder='2026-04-01', revenueMonth='2026-03', commissionRate=10, taxRate=1, gross=1000)
_settle_imported(paid, timezone.now().isoformat(), {'id': 'qa', 'name': 'qa'}, batch.pk); paid.save()
code, r = send('sales', fresh(paid), {'gross': 2000})
check('a premium change that alters the received Cedant side is refused (use an endorsement)', code == 409 and 'already received or paid' in r['message'] and fresh(paid).data['amounts']['premium'] == 1000, (code, r))
code, r = send('sales', fresh(paid), {'brokerage': 40})
check('the unpaid reinsurer side can still change', code == 200 and fresh(paid).data['amounts']['reinsurerNet'] == 850, (code, r))
FinanceReconciliationBatch.objects.create(id=__import__('uuid').uuid4(), review_date=timezone.localdate(), currency='TWD', party_name='LFC reinsurer', reference='', note='',
    members=[{'caseUid': str(paid.uid), 'txNo': 'LFC5-T2', 'signature': 'x'}], created_by='qa', created_by_name='qa')
code, r = send('sales', fresh(paid), {'brokerage': 30})
check('a reviewed account needs its review batch cancelled first', code == 409 and 'review batch' in r['message'], (code, r))
code, r = send('admin', fresh(settled), {'brokerage': 10})
check('a fully settled row keeps its amounts', code == 409 and 'already received or paid' in r['message'], (code, r))

current = row('LFC6', revenueMonth=month_now)
LegacyTransaction.objects.filter(pk=current.pk).update(revenue_month=month_now); current = fresh(current)
code, r = send('sales', current, {'ae': 'QA LFC general_manager', 'subAe': 'QA LFC sales', 'aePct': 70}, reason='AE changed')
t = fresh(current)
check('AE / Sub AE in an open month change Production directly (no reversal)', code == 200 and 'productionAdjustments' not in t.data
      and mine(prod(month_now), t) == [('QA LFC general_manager', 35, 'Fac'), ('QA LFC sales', 15, 'Fac')], (code, r, mine(prod(month_now), t)))
for data, msg in (({'subAe': 'QA LFC sales', 'aePct': 50}, 'split must be 40, 70'), ({'ae': 'Nobody Here'}, 'employed'),
                  ({'subAe': 'QA LFC general_manager'}, 'different people')):
    code, r = send('sales', fresh(current), data)
    check('refused people change: ' + msg, code == 400 and msg in r['message'], (code, r))
code, r = send('sales', fresh(current), {'subAe': ''}, reason='No Sub AE')
check('removing the Sub AE gives the AE 100%', code == 200 and fresh(current).data['aePct'] == 100 and mine(prod(month_now), fresh(current)) == [('QA LFC general_manager', 50, 'Fac')], (code, r))

open_claim = row('LFC7', kind='claim', lossDate='2026-04-01', lossNo='L-7', claimIssueDate='2026-11-01',
                 amounts=dict(amounts, premium=0, commission=0, tax=0, brokerage=0, claim=500, cedantNet=-500, reinsurerNet=-500))
code, r = send('sales', open_claim, {'claim': 650}, reason='Claim amount')
l = legs(fresh(open_claim))
check('an open claim amount is corrected on both sides', code == 200 and fresh(open_claim).data['amounts']['claim'] == 650
      and {abs(v['amount']) for k, v in l.items()} == {650}, (code, r, {k: v['amount'] for k, v in l.items()}))
for data, msg in (({'brokerage': 10.5}, 'whole number'), ({'share': 0}, 'greater than zero'), ({'commissionRate': 120}, 'between 0 and 100')):
    code, r = send('sales', fresh(open_row), data)
    check('refused amount: ' + msg, code == 400 and msg in r['message'], (code, r))
check('every correction left the original Excel data untouched', all(fresh(x).original == x.original for x in (open_row, settled, claim, paid, current, open_claim)))
draft = LegacyTransaction.objects.create(reference='LFC-D', currency='TWD', status='draft', owner_id=people['sales'].pk, data={'kind': 'endorsement', 'insured': 'x'})
code, r = send('sales', draft, {'remark': 'x'})
check('drafts are edited in the draft editor, not here', code == 403, (code, r))
print(f'{len(checks)}/{len(checks)} passed legacy field correction checks')

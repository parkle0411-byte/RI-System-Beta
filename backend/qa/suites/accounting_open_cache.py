"""2026-12-03 owner decision (Accounting page changes 0.65-0.9 s; first open after a deploy about 2.9 s per worker):
the open part of the Accounting pages is kept per worker with a change fingerprint of the four tables it reads and the
Taipei date, and the unsettled legacy results are shared between workers through one snapshot file.
Every response must stay byte-for-byte the same as without the caches. Disposable MySQL only."""
import copy, json, os, time, uuid
from pathlib import Path
from django.conf import settings
from django.db import connections
from django.test import Client
from django.utils import timezone
from django.contrib.auth import get_user_model
from cases.models import Case, FinanceReconciliationBatch
from fxrates.models import FxRate
from legacy.models import ImportBatch, LegacyTransaction
from personnel.models import Personnel
import cases.accounting_pages as P
import cases.calc.payment_terms as PT
import legacy.ledger as L
from qa.accounting_full import accounting_get

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
checks = []


def check(name, ok, detail=''):
    assert ok, (name, str(detail)[:600])
    checks.append(name); print('PASS ' + name, flush=True)


tag = uuid.uuid4().hex[:5]


def account(role, dept):
    u = get_user_model().objects.create_user(username=f'oc{tag}.{role}', password='Oc-Test-Pass-1')
    p = Personnel.objects.create(name=f'OC{tag} {role}', department=dept, role_code=role, auth_user_id=str(u.pk), account_status='active',
                                 email=f'{role}{tag}@example.test', created_by='qa', updated_by='qa')
    c = Client(HTTP_HOST='localhost', raise_request_exception=False); c.force_login(u); return c, p


sales, sp = account('sales', 'reinsurance')
fin, _ = account('accounting', 'finance')


def post(c, url, data):
    return c.post(url, json.dumps(data), content_type='application/json')


# ---- data: native cases with claim accounts, unsettled legacy rows (over the sharing threshold) and settled history ----
def body(name):
    return dict(classOfBusiness='Property', classCode='PF', typePrefix='Property', reinsuranceStructure='QS', currency='TWD', originalInsured=name,
        originalInsuredCn='快取測試', reinsured='OC Cedant', newOrRenew='New', policyFrom='2026-11-01', policyTo='2027-11-01', interest='Stock',
        situations=[{'address': 'Taipei', 'postcode': '100'}], sumInsured=[{'category': 'Building', 'amount': 1000000}], basisOfValuation='Actual Cash Value',
        originalPremium=100000, riCommPct=0, taxPct=1, paymentTermsDays=90, deductibles='TWD 1,000', originalConditions='A', reinsuredRetention='Waived',
        lossAdvisedDate='2026-01-01', lossRecordYears=5, ae=sp.name, ownerPersonnelId=sp.pk, ownerPersonnelName=sp.name,
        reinsurers=[{'name': 'OC Re A', 'sharePct': 60, 'premium': 100000, 'riCommPct': 10, 'taxPct': 1, 'paymentTermsDays': 90},
                    {'name': 'OC Re B', 'sharePct': 40, 'premium': 100000, 'riCommPct': 10, 'taxPct': 1, 'paymentTermsDays': 90}])


native = []
for n in range(3):
    r = post(sales, '/api/cases', {'case': body(f'OC{tag} Insured {n}')}); assert r.status_code == 201, r.content[:300]
    c = Case.objects.get(case_uid=r.json()['case']['caseUid'])
    Case.objects.filter(pk=c.pk).update(status='posted', tw_ref=f'OCX{tag}{n:03d}', announced_at=timezone.now())
    c.refresh_from_db()
    r = post(sales, '/api/claims', {'action': 'create_claim', 'claim': {'dateOfLoss': '2026-11-05', 'outstandingReserve': 50000},
                                    'caseUid': str(c.case_uid), 'rowVersion': c.row_version}); assert r.status_code == 200, r.content[:300]
    if n:   # cases 1 and 2 start with claim accounts; case 0 gets its first claim payment below
        c.refresh_from_db()
        r = post(sales, '/api/claims', {'action': 'record_payment', 'claimId': 1, 'payment': {'amount': 500, 'date': '2026-11-08'},
                                        'caseUid': str(c.case_uid), 'rowVersion': c.row_version}); assert r.status_code == 200, r.content[:300]
    native.append(Case.objects.get(pk=c.pk))
owner = copy.deepcopy(connections.databases['default']); owner.update(USER='ri_app', PASSWORD=Path('/run/secrets/mysql_app_password').read_text().strip())
connections.databases['oc_owner'] = owner
O = LegacyTransaction.objects.using('oc_owner')
batch = ImportBatch.objects.using('oc_owner').create(filename='oc.xlsx', sha256='c' * 64, storage_key='qa/oc.xlsx', status='imported', created_by='qa')


def legacy(n, historical):
    uid = uuid.uuid4(); number = f'OC-{tag}-{n:03d}'; reference = f'OC-REF-{n:03d}'
    data = dict(reference=reference, currency='USD' if n % 7 == 0 else 'TWD', insured=f'OC Legacy {n:03d}', insuredCn='舊資料快取', cedant='OC History Cedant' if historical else 'OC Open Cedant',
        party='OC Re', ae=sp.name, statementNo=f'OC-ST-{n}', gross=10000, share=100, rule='ordinary', kind='premium', classCode='PD', classOfBusiness='Property',
        effectiveDate=f'2026-{(n % 12) + 1:02d}-01', expiryDate='2027-12-31', receiveReminder='2026-03-15', payReminder='2026-04-15',
        amounts=dict(premium=10000 + n, commission=0, tax=0, brokerage=500, claim=0, cedantNet=10000 + n, reinsurerNet=9500 + n))
    entries = [dict(id=str(uuid.uuid4()), entryType='payment', transactionNo=f'{number}-T{leg}', scheduleKey='single:' + key, partyType=typ, partyName=name,
        paymentDirection=side, currency=data['currency'], amount=amount, nonCash=False, entryKind='legacy-import', batchId=f'legacy-import:{uid}:{number}-T{leg}',
        importBatchId=str(batch.pk), paymentDate='2026-03-15', reference=f'OC-REC-{n}-{leg}', note='Imported', createdAt=timezone.now().isoformat(), createdBy='qa', createdByName='QA')
        for leg, key, typ, name, side, amount in ((1, 'cedant', 'cedant', data['cedant'], 'receivable', 10000 + n), (2, 'r1', 'reinsurer', 'OC Re', 'payable', 9500 + n))] if historical else []
    return O.create(uid=uid, number=number, original_serial=number, reference=reference, currency=data['currency'], revenue_month='2026-03', status='confirmed',
        historical=historical, batch=batch, first_confirmed_at=timezone.now(), data=data, fx_snapshot=dict(rate=1), financial={'paymentEntries': entries} if entries else {})


history = [legacy(n, True) for n in range(1, 31)]
open_legacy = [legacy(n, False) for n in range(200, 200 + L._OPEN_SHARE_MIN + 14)]
L._CACHE.clear(); L._OPEN.clear(); P._HISTORY.clear(); P._OPEN_PART.clear()

# ---- the open part: byte-for-byte the same responses as without it ----
QUERIES = ('view=options', 'view=page&tab=all', 'view=page&tab=all&page=2', 'view=page&tab=settled&settlement=settled', 'view=page&tab=brokerage',
           'view=page&tab=all&origin=native', 'view=page&tab=all&cedant=OC%20Open%20Cedant', 'view=page&tab=all&currency=USD',
           'view=page&tab=all&settlement=open', 'view=page&tab=all&reference=oc-ref-20', 'view=page&tab=all&insured=OC%20Legacy%2021',
           'view=page&tab=all&due=2026-06-30', 'view=page&tab=all&settlement=open,partial&currency=TWD', 'view=page&tab=brokerage&page=2',
           'view=page&tab=settled&settlement=settled&reinsurer=OC%20Re', 'view=list&legacy=open')
builds = []
real_body = P._open_body


def counted(view, request):
    builds.append(1); return real_body(view, request)


P._open_body = counted


def responses(enabled):
    settings.RESULT_CACHE_ENABLED = enabled
    try:
        out = {}
        for q in QUERIES:
            r = fin.get('/api/accounting?' + q)
            assert r.status_code == 200, (q, r.status_code, r.content[:300])
            out[q] = r.content
        return out
    finally:
        settings.RESULT_CACHE_ENABLED = False


def same(label):
    fresh = responses(False)
    n = len(builds)
    cached = responses(True)
    differ = [q for q in QUERIES if fresh[q] != cached[q]]
    check(label + ': every response is byte-for-byte the same as without the cache', not differ, differ)
    return cached, len(builds) - n


cached, n = same('first read')
check('the open part is built once for all page and options requests', n == 1, n)
_, n = same('nothing changed')
check('and reused while nothing changed', n == 0, n)


def changed(label, before):
    after, n = same(label)
    check(label + ': rebuilt once', n == 1, n)
    check(label + ': and the change is visible', any(before[q] != after[q] for q in QUERIES if q != 'view=list&legacy=open'))
    return after


# a claim payment (a saved case)
c = native[0]; c.refresh_from_db()
r = post(sales, '/api/claims', {'action': 'record_payment', 'claimId': 1, 'payment': {'amount': 1000, 'date': '2026-11-10'}, 'caseUid': str(c.case_uid), 'rowVersion': c.row_version})
check('a claim payment is saved', r.status_code == 200, r.content[:300])
cached = changed('after a claim payment', cached)
# a Mark reviewed batch, then its cancellation (the batch table has no version; its content digest changes)
row = next(x for x in json.loads(cached['view=page&tab=all&origin=native'])['rows'] if x.get('txNo', '').endswith('-T1') and not x.get('financeReviewed'))
case = Case.objects.get(case_uid=row['caseUid'])
r = post(fin, '/api/accounting', dict(action='review_accounts', date='2026-11-17', members=[dict(caseUid=row['caseUid'], rowVersion=case.row_version, txNo=row['txNo'])]))
check('a review is recorded', r.status_code == 200, r.content[:300])
cached = changed('after Mark reviewed', cached)
bid = r.json()['reviewBatchId']
group = next(b for b in accounting_get(fin, '?view=list').json()['reviewBatches'] if b['id'] == bid)
r = post(fin, '/api/accounting', {'action': 'cancel_review_batch', 'reviewBatchId': bid, 'reason': 'QA cancellation', 'members': group['members']})
check('the review is cancelled', r.status_code == 200 and FinanceReconciliationBatch.objects.get(pk=bid).status == 'cancelled', r.content[:300])
cached = changed('after cancelling the review', cached)
# a change only in the review-batch table (no case saved): caught by the table's content digest
case.refresh_from_db()
r = post(fin, '/api/accounting', dict(action='review_accounts', date='2026-11-18', reference='OC first', note='OC first', members=[dict(caseUid=row['caseUid'], rowVersion=case.row_version, txNo=row['txNo'])]))
check('a second review is recorded', r.status_code == 200, r.content[:300])
cached = changed('after the second Mark reviewed', cached)
versions = (Case.objects.get(pk=case.pk).row_version, list(LegacyTransaction.objects.order_by('pk').values_list('version', flat=True)))
FinanceReconciliationBatch.objects.filter(pk=r.json()['reviewBatchId']).update(reference='OC Ref Edited', note='OC Note Edited')
check('the batch edit saved no case and no legacy row', versions == (Case.objects.get(pk=case.pk).row_version, list(LegacyTransaction.objects.order_by('pk').values_list('version', flat=True))))
cached = changed('after editing only the review batch', cached)
# a saved unsettled legacy row (version and update time change)
t = LegacyTransaction.objects.get(pk=open_legacy[0].pk)
t.data = {**t.data, 'insured': 'OC Legacy Saved'}; t.version += 1; t.save()
cached = changed('after saving an unsettled legacy row', cached)
# an FX rate (content digest of the FX table)
before = len(builds)
FxRate.objects.create(year_month='2026-11', currency='USD', rate='31.5', created_by='qa', updated_by='qa')
after, n = same('after adding an FX rate')
check('after adding an FX rate: rebuilt once', n == 1, n)
cached = after
# an archived case leaves the ledger
Case.objects.filter(pk=native[2].pk).update(is_archived=True, archived_at=timezone.now(), archived_by='qa')
cached = changed('after archiving a case', cached)
# a direct database edit that keeps the version and the update time: caught at the one-minute recheck, not before
target = native[1]
with connections['oc_owner'].cursor() as cur:
    cur.execute("UPDATE ri_cases SET payload=JSON_SET(payload,'$.originalInsured',%s), updated_at=updated_at WHERE id=%s", [f'OC{tag} Edited Directly', target.pk])
settings.RESULT_CACHE_ENABLED = True
try:
    stale = fin.get('/api/accounting?view=page&tab=all&origin=native').content
    check('a direct edit keeping version and update time is not seen before the recheck', b'Edited Directly' not in stale)
    P._OPEN_PART['built'] -= P.OPEN_RECHECK_SECONDS + 1
finally:
    settings.RESULT_CACHE_ENABLED = False
after, n = same('after the one-minute recheck')
check('after the one-minute recheck the direct edit is shown', n == 1 and b'Edited Directly' in after['view=page&tab=all&origin=native'], n)
cached = after
# the Taipei date is part of the key
real_date = PT.taipei_date
PT.taipei_date = lambda now=None: '2099-01-01'
try:
    settings.RESULT_CACHE_ENABLED = True
    n = len(builds); fin.get('/api/accounting?view=options')
    check('a new Taipei date rebuilds the open part', len(builds) - n == 1)
finally:
    PT.taipei_date = real_date; settings.RESULT_CACHE_ENABLED = False
_, n = same('back on the real date')
check('back on the real date: rebuilt once', n == 1, n)
# the background warm-up (no user) builds the same part the requests use
from django.test import RequestFactory
from rest_framework.request import Request
from cases.accounting_views import AccountingView
import legacy.warm as W
warm_request = Request(RequestFactory().get('/api/accounting', {'view': 'options'})); warm_request.ri_principal = None
settings.RESULT_CACHE_ENABLED = True
try:
    P._OPEN_PART.clear()
    warmed = P.warm_open(AccountingView(), warm_request, 45)
    check('the warm-up builds the open part without a user', warmed is not None and P._OPEN_PART.get('value') is warmed)
    n = len(builds); page = fin.get('/api/accounting?view=page&tab=all').content
    check('the next request uses it without rebuilding', len(builds) == n)
    P._OPEN_PART['built'] -= 50
    W.warm_once()
    check('the warm-up rebuilds it before the one-minute recheck falls due (45 s)', len(builds) == n + 1 and time.monotonic() - P._OPEN_PART['built'] < 5)
finally:
    settings.RESULT_CACHE_ENABLED = False
check('with the result cache off the warm-up keeps nothing', P.warm_open(AccountingView(), warm_request, 45) is None)
check('the warmed page equals a page built without the cache', page == responses(False)['view=page&tab=all'])
check('the warm-up kept the dropdown names and the sort keys of every tab', 'memoParties' in warmed and len(warmed['memoKeys']) == len(P.TABS))
settings.RESULT_CACHE_ENABLED = True
try:
    for n in range(P.PAGE_LISTS_MAX + 8):
        fin.get(f'/api/accounting?view=page&tab=all&reference=OC-REF-2{n:02d}')
    kept = P._OPEN_PART['value']['memoLists']
    check('the kept filtered lists are bounded', len(kept) == P.PAGE_LISTS_MAX, len(kept))
finally:
    settings.RESULT_CACHE_ENABLED = False
_, n = same('after many different filters')
check('after many different filters: still the same open part', n == 0, n)
P._open_body = real_body

# ---- the shared file of unsettled legacy results ----
computed = []
real_full = L._accounting_full


def counted_full(t):
    computed.append(t.uid); return real_full(t)


L._accounting_full = counted_full
folder = L._snapshot_dir()
for old in folder.glob('*-open.pickle.z'):
    old.unlink()
today = L._today()
path = L._open_file(today)
plain = lambda value: json.dumps(value, sort_keys=True, default=str)
unsettled = L.accounting_queryset().filter(historical=False).count()
check('the fixture has more unsettled legacy rows than the sharing threshold', unsettled >= len(open_legacy) > L._OPEN_SHARE_MIN, unsettled)
L._OPEN.clear(); computed.clear()
first = L._open_results()
check('a worker missing many rows computes them and writes the shared file', len(computed) == unsettled and path.exists()
      and path.name == f'{L.logic_version()}-{today}-open.pickle.z', (len(computed), path))
L._OPEN.clear(); computed.clear()
second = L._open_results()
check('another worker reads the file instead of computing', computed == [], len(computed))
check('and gets the same results', plain(first) == plain(second))
stamp = path.stat().st_mtime_ns
t = LegacyTransaction.objects.get(pk=open_legacy[1].pk)
with connections['oc_owner'].cursor() as cur:   # even a direct edit changes the row's content digest
    cur.execute("UPDATE ri_legacy_transactions SET data=JSON_SET(data,'$.insured',%s), updated_at=updated_at WHERE uid=%s", ['OC Shared Edited', t.uid.hex])
computed.clear()
third = L._open_results()
check('with the worker\'s own results only the changed row is computed, without touching the file', computed == [t.uid] and path.stat().st_mtime_ns == stamp, computed)
L._OPEN.clear(); computed.clear()
fourth = L._open_results()
check('a new worker reads the others from the file and computes only the changed row (below the threshold: no rewrite)',
      computed == [t.uid] and path.stat().st_mtime_ns == stamp, computed)
check('both give the same results', plain(third) == plain(fourth) and 'OC Shared Edited' in plain(fourth))
L._OPEN.clear(); computed.clear()
check('the cached results equal a computation without any cache', plain(L._open_results()) == plain(
    [(t.uid, *real_full(t)) for t in L.sorted_rows(L.accounting_queryset().filter(historical=False), 'reference', 'uid')]))
L._results_file().parent.mkdir(parents=True, exist_ok=True)
L.history_state()
history_file = L._results_file()
check('the settled history keeps its own file', history_file.exists())
real_today = L._today
L._today = lambda: '2099-01-01'
try:
    L._OPEN.clear(); computed.clear()
    L._open_results()
    check('a new Taipei date computes once and writes a file for that date', len(computed) == unsettled and L._open_file('2099-01-01').exists())
    check('the previous date\'s file is removed, the history file is kept', not path.exists() and history_file.exists())
    L._CACHE.clear(); history_file.unlink()
    L.history_state()
    check('writing the history file keeps the open file', history_file.exists() and L._open_file('2099-01-01').exists())
finally:
    L._today = real_today
saved = os.environ.get('RI_LEGACY_HISTORY_SNAPSHOT')
os.environ['RI_LEGACY_HISTORY_SNAPSHOT'] = 'false'
try:
    for old in folder.glob('*-open.pickle.z'):
        old.unlink()
    L._OPEN.clear(); computed.clear()
    L._open_results()
    check('with the shared snapshots switched off every row is computed and no file is written', len(computed) == unsettled and not list(folder.glob('*-open.pickle.z')))
finally:
    if saved is None: os.environ.pop('RI_LEGACY_HISTORY_SNAPSHOT', None)
    else: os.environ['RI_LEGACY_HISTORY_SNAPSHOT'] = saved
L._accounting_full = real_full
for old in folder.glob('*-open.pickle.z'):
    old.unlink()
print(f'{len(checks)}/{len(checks)} passed Accounting open-part cache checks')

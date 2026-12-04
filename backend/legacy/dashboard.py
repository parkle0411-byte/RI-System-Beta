"""Legacy Data inputs for the Dashboard (owner decisions 2026-11-13/14).

- Problem 5-1 / 2026-11-15: brokerage trend includes legacy premium and endorsement rows
  (imported and new) by Revenue Month; closed months come from the formal Production
  report, historical months (before the start month) show the legacy rows as recognized.
- Problem 5-2 / confirmation 3: receivable / payable include every unsettled legacy
  account. The 5-year window uses the original Effective Date (claims: DOL) for
  imported rows and the confirmation date for new endorsements / claims.
- Follow-up D: Gross Premium, In-Force Policies and Expected Renewals include legacy
  policies still in force. One policy = one Cedant's Policy No. (fallback: Old
  Reference), because each legacy TW Ref is a single reinsurer's share.
- 2026-11-19 owner: Total Bound YTD, Renewals Bound MTD and New Business MTD include legacy
  premium rows by Revenue Month and the Register's New / Renew. One bound policy = one
  Cedant's Policy No. (fallback: Old Reference) and Effective Date, so the reinsurers' shares of
  one policy count once and a policy renewed under the same number counts every year; the
  earliest Revenue Month among its premium rows is the month it was bound.
- 2026-11-19 owner: Active Endorsements include legacy endorsements whose Expiry Date has not
  passed. One endorsement = policy (as above) + Endorsement No. + Effective Date, so the
  reinsurers' shares of one endorsement count once.

- 2026-12-03 owner: the Brokerage trend counts only the Re Dept. Bkg. (in TWD) share (AE); a Sub AE's share is left out.

Read-only: nothing here writes legacy or Case data.

2026-11-24 owner: the inputs are cached by the legacy and FX change fingerprints and the Taipei date (same
insurance limit as the Dashboard result cache, RI_RESULT_CACHE_TTL), and shared by the web workers through a
snapshot file in its own folder, so one worker reads the 11,000+ legacy rows and the others reuse its result.
"""
import copy
import threading
import time

from .models import LegacyTransaction

CLASS_NAMES = {'PD': 'Property', 'GL': 'Commercial General Liability'}


def _taipei_day(stamp):
    from cases.calc.swiss_facility import local_date
    return local_date(stamp.isoformat()) if stamp else ''


def _re_dept_income(fx):
    """Owner 2026-12-03: the Dashboard's legacy Brokerage is the Re Dept. Bkg. (in TWD) column, i.e. the AE's share;
    the Sub AE's share (rows with a 40% / 70% split) is not counted. Rows without a split have the same figure in both."""
    value = fx.get('aeIncomeTwd')
    if value is None and fx.get('people'):
        value = (fx['people'][0] or {}).get('income')   # the first person is the AE (a native row has no aeIncomeTwd)
    return fx.get('incomeTwd') if value is None else value


def _policy_key(data, reference):
    number = ' '.join(str(data.get('statementNo') or '').split()).casefold()
    return ('policy', number) if number else ('reference', str(reference or ''))


_MEMO_LOCK = threading.Lock()
_MEMO = {}


def _inputs_key():
    from fxrates.models import FxRate
    from ri_system.result_cache import table_fingerprint
    from . import ledger
    return (ledger.logic_version(), table_fingerprint(LegacyTransaction.objects.all(), version='version'),
            table_fingerprint(FxRate.objects.all()), ledger._today())


def _inputs_file():
    from . import ledger
    return ledger._snapshot_dir() / 'dashboard' / 'legacy-inputs.pickle.z'


def dashboard_inputs():
    """Plain dicts for dashboard.calc.build_dashboard(legacy=...); each caller gets its own copy."""
    from django.conf import settings
    from ri_system import result_cache
    from . import ledger
    if not result_cache.enabled():
        return _compute_inputs()
    key = _inputs_key()   # fingerprint first, then read the data (see ri_system/result_cache.py)
    ttl = getattr(settings, 'RESULT_CACHE_TTL_SECONDS', 60)
    with _MEMO_LOCK:
        if _MEMO.get('key') == key and time.time() - _MEMO['at'] < ttl:
            return copy.deepcopy(_MEMO['value'])
    if ledger._snapshot_enabled():
        path = _inputs_file()
        with ledger.snapshot_lock('.dashboard.lock'):   # one worker reads the legacy rows; the others wait and read its file
            stored = ledger._read_snapshot(path) if path.exists() else None
            if isinstance(stored, dict) and stored.get('key') == key and time.time() - stored.get('at', 0) < ttl:
                at, value = stored['at'], stored['value']
            else:
                at, value = time.time(), _compute_inputs()
                ledger._write_snapshot(path, {'key': key, 'at': at, 'value': value})
    else:
        at, value = time.time(), _compute_inputs()
    with _MEMO_LOCK:
        _MEMO.clear(); _MEMO.update(key=key, at=at, value=value)
    return copy.deepcopy(value)


def _compute_inputs():
    from .ledger import accounting_data
    from .services import rate_for
    from ri_system.sorted_fetch import sorted_rows   # 2026-11-16：先排序編號再讀整筆
    records = sorted_rows(LegacyTransaction.objects.filter(status='confirmed'), 'reference', 'uid')
    policies, trend, bound, endorsements = {}, [], {}, {}
    by_uid = {}
    for t in records:
        d = t.data if isinstance(t.data, dict) else {}
        by_uid[str(t.uid)] = t
        kind = d.get('kind')
        if kind in ('premium', 'endorsement'):
            key = _policy_key(d, t.reference)
            policy = policies.setdefault(key, {'expiry': '', 'items': []})
            expiry = str(d.get('expiryDate') or '')
            if expiry > policy['expiry']:
                policy['expiry'] = expiry
            amounts = d.get('amounts') if isinstance(d.get('amounts'), dict) else {}
            policy['items'].append({'currency': t.currency, 'premium': amounts.get('premium') or 0,
                                    'className': d.get('classOfBusiness') or CLASS_NAMES.get(str(d.get('classCode') or ''), 'Property'),
                                    'party': str(d.get('party') or ''), 'month': str(t.revenue_month or '')})
        if kind == 'endorsement':
            slot = (_policy_key(d, t.reference), ' '.join(str(d.get('endorsementNo') or '').split()).casefold(), str(d.get('effectiveDate') or ''))
            expiry = str(d.get('expiryDate') or '')
            if expiry > endorsements.get(slot, ''):
                endorsements[slot] = expiry
            else:
                endorsements.setdefault(slot, expiry)
        if kind == 'premium' and t.revenue_month:
            slot = (_policy_key(d, t.reference), str(d.get('effectiveDate') or ''))
            if slot not in bound or t.revenue_month < bound[slot]['month']:
                bound[slot] = {'month': str(t.revenue_month), 'newOrRenew': str(d.get('newRenew') or '')}
        if kind in ('premium', 'endorsement') and t.revenue_month:
            # 2026-11-15: imported and new legacy premium/endorsement rows are Production by
            # Revenue Month (historical months show them as recognized).
            from .production import recognized_performance
            fx = recognized_performance(t) or {}
            class_name = d.get('classOfBusiness') or CLASS_NAMES.get(str(d.get('classCode') or ''), 'Property')
            trend.append({'month': t.revenue_month, 'incomeTwd': _re_dept_income(fx), 'className': class_name})
            # 2026-12-02: a correction of recognized figures counts in its correction month (new minus previous).
            for adj in d.get('productionAdjustments') or []:
                new, old = _re_dept_income(adj.get('new') or {}), _re_dept_income(adj.get('old') or {})
                if new is not None and old is not None:
                    trend.append({'month': adj['month'], 'incomeTwd': new - old, 'className': class_name})
    outstanding = []
    _, rows = accounting_data('open')
    for row in rows:
        if row.get('cashTracking') == 'derived' or abs(float(row.get('outstanding') or 0)) < .005:
            continue
        t = by_uid.get(str(row.get('legacyTransactionId') or row.get('caseUid') or ''))
        if t is None:
            continue
        d = t.data if isinstance(t.data, dict) else {}
        if t.batch_id is not None:
            age = str((d.get('lossDate') if d.get('kind') == 'claim' else d.get('effectiveDate')) or '')
        else:
            age = _taipei_day(t.first_confirmed_at)
        snapshot = t.fx_snapshot if isinstance(t.fx_snapshot, dict) else {}
        outstanding.append({'txNo': row.get('txNo'), 'currency': str(row.get('currency') or t.currency or 'TWD').upper(),
                            'outstanding': abs(float(row['outstanding'])), 'paymentDirection': row.get('paymentDirection'),
                            'ageDate': age[:10], 'postedRate': snapshot.get('rate'),
                            'due': str(row.get('contractDueDate') or next((s.get('contractDueDate') for s in (row.get('schedules') or []) if isinstance(s, dict) and s.get('contractDueDate')), '') or row.get('dueDate') or '')[:10],
                            'postedMonth': t.revenue_month or _taipei_day(t.first_confirmed_at)[:7]})
    return {'policies': list(policies.values()), 'trend': trend, 'outstanding': outstanding, 'bound': list(bound.values()),
            'endorsements': [{'expiry': expiry} for expiry in endorsements.values()]}

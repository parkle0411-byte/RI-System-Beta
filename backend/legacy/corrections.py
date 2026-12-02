"""Corrections of confirmed Legacy transactions (owner decisions 2026-12-02), imported ones included.

Like Announced cases in the new system:
- Business roles (Sales, General Manager, System Administrator); a reason is required; the Legacy audit keeps who,
  why and the before/after of every changed field. The original Excel data never changes.
- Fields that change neither accounts nor Production (references, Insured, notes, claim details) can always change.
- Amounts (100% Premium, Share, R/I Comm. %, Tax %, Brokerage, Claim) change only the accounts that have no active
  receipt/payment and no active Finance review (VM-RULES 8.4a): a side that is already received or paid keeps its
  amount (use an endorsement); a reviewed account needs its review batch cancelled first. Due dates stay.
- AE / Sub AE / split and amounts change the performance. When the Revenue Month is historical (before the
  Production start month) or its Production is closed, the recognized figures stay in that month and the change is
  posted in the correction month (first open month): the previous version reversed, the new version listed, at the
  originally recognized rate (data.productionBase / data.productionAdjustments). Otherwise Production shows the
  corrected values directly.
"""
import copy
from datetime import date
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from .services import audit, state, fail, rate_for
from .money import rounded, split_performance
from . import policy

BUSINESS = {'sales', 'general_manager', 'admin'}
TEXT_FIELDS = {'statementNo': "Cedant's Policy No. / Statement No.", 'reinsurerRef': "Reinsurer's Ref. No.", 'insured': 'Insured (English)',
               'insuredCn': 'Insured (Chinese)', 'newRenew': 'New / Renew', 'installmentNo': 'Installment No.', 'remark': 'Remark',
               'brokerageNote': 'Note for Bkg.'}
CLAIM_TEXT = {'lossNo': 'Loss No.', 'causeOfLoss': 'Cause of Loss', 'claimNote': 'Note for Claim', 'lossDate': 'DOL'}
PREMIUM_MONEY = {'gross': '100% Premium', 'share': 'Share (%)', 'commissionRate': 'R/I Comm. (%)', 'taxRate': 'Tax (%)',
                 'brokerage': 'Brokerage Amount (Original Currency)'}
CLAIM_MONEY = {'claim': 'Claim Amount (Our Share)'}
PEOPLE = {'ae': 'AE', 'subAe': 'Sub AE', 'aePct': 'AE / Sub AE split (AE %)'}
TEXT_LIMITS = {'insured': 240, 'insuredCn': 240, 'statementNo': 240, 'reinsurerRef': 240, 'installmentNo': 40, 'lossNo': 160,
               'causeOfLoss': 2000, 'claimNote': 2000, 'remark': 2000, 'brokerageNote': 2000}


def fields_for(t):
    if t.data.get('kind') == 'claim':
        return {**TEXT_FIELDS, **CLAIM_TEXT, **CLAIM_MONEY, 'ae': PEOPLE['ae']}
    return {**TEXT_FIELDS, **PREMIUM_MONEY, **PEOPLE}


def current_values(t):
    """The values the correction dialog starts from (amounts fall back to the stored account amounts)."""
    d = t.data or {}; a = d.get('amounts') or {}
    out = {}
    for key in fields_for(t):
        value = d.get(key)
        if key == 'brokerage' and value in (None, ''):
            value = a.get('brokerage')
        if key == 'claim' and value in (None, ''):
            value = a.get('claim')
        if key == 'aePct':
            value = d.get('aePct') if d.get('subAe') else 100
        out[key] = value
    return out


def can_edit_fields(person, t):
    return t.status == 'confirmed' and person.role_code in BUSINESS


def _number(value, label):
    try:
        number = Decimal(str(value).replace(',', '').strip())
    except (InvalidOperation, ValueError):
        fail(label + ' must be a number.')
    if not number.is_finite() or abs(number) > 999999999999:
        fail(label + ' must be a finite amount within the supported range.')
    return number


def _same(old, new):
    try:
        return Decimal(str(old)) == Decimal(str(new))
    except (InvalidOperation, ValueError, TypeError):
        return False


def _new_amounts(t, values):
    """Recompute only what depends on the changed inputs, so untouched Register amounts stay exactly as imported."""
    d = t.data; a = dict(d.get('amounts') or {}); cur = t.currency
    r = lambda v: rounded(v, cur)
    if d.get('kind') == 'claim':
        if 'claim' in values:
            claim = r(values['claim'])
            if not claim:
                fail('Claim amount must not be zero.')
            if claim < 0 and not str(d.get('claimReason') or d.get('claimNote') or '').strip():
                fail('Enter a Note for Claim explaining a negative claim.')
            a.update(claim=claim, cedantNet=-claim, reinsurerNet=-claim)
        return a
    get = lambda k: float(values[k]) if k in values else float(d.get(k) or 0)
    premium, commission, tax = a.get('premium', 0), a.get('commission', 0), a.get('tax', 0)
    if {'gross', 'share'} & set(values):
        premium = r(get('gross') * get('share') / 100)
    if {'gross', 'share', 'commissionRate'} & set(values):
        commission = r(premium * get('commissionRate') / 100)
    if {'gross', 'share', 'taxRate'} & set(values):
        tax = r(premium * get('taxRate') / 100)
    brokerage = r(get('brokerage')) if 'brokerage' in values else a.get('brokerage', 0)
    cedant = r(premium - commission - tax) if {'gross', 'share', 'commissionRate', 'taxRate'} & set(values) else a.get('cedantNet', 0)
    reinsurer = r(cedant - brokerage) if {'gross', 'share', 'commissionRate', 'taxRate', 'brokerage'} & set(values) else a.get('reinsurerNet', 0)
    pct = brokerage / premium * 100 if premium else (100 if brokerage > 0 else -100 if brokerage < 0 else None)
    if (pct is not None and pct < 0 or premium == 0 and brokerage != 0) and not str(d.get('brokerageNote') or '').strip():
        fail('Note for Bkg. is required for a negative brokerage rate or brokerage without premium.')
    a.update(premium=premium, commission=commission, tax=tax, brokerage=brokerage, brokeragePct=pct, cedantNet=cedant, reinsurerNet=reinsurer)
    return a


def _people(perf):
    return [(p.get('name'), p.get('income'), p.get('premium')) for p in (perf or {}).get('people') or []]


def _recognized(t):
    from production.calc import is_historical
    from production.models import ProductionReport
    month = t.revenue_month
    return bool(month) and (is_historical(month) or ProductionReport.objects.filter(year_month=month, status='closed').exists())


def edit_fields(person, t, body):
    if not can_edit_fields(person, t):
        fail('Only business users can correct a confirmed transaction.', 403)
    if type(body.get('version')) is not int or body['version'] != t.version:
        fail('This transaction changed. Refresh before continuing.', 409, 'version_conflict')
    reason = body.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        fail('A reason for the correction is required.')
    if len(reason.strip()) > 500:
        fail('The reason must be at most 500 characters.')
    data = body.get('data')
    if not isinstance(data, dict) or not data:
        fail('Enter the fields to correct.')
    allowed = fields_for(t)
    if set(data) - set(allowed):
        fail('These fields cannot be corrected here: ' + ', '.join(sorted(map(str, set(data) - set(allowed)))) + '.')
    d = t.data; claim = d.get('kind') == 'claim'
    changes = {}; money = {}

    for key, value in data.items():
        old = d.get(key, '')
        if key in TEXT_FIELDS or key in CLAIM_TEXT or key in ('ae', 'subAe'):
            value = '' if value is None else value
            if not isinstance(value, str):
                fail(allowed[key] + ' must be text.')
            value = value.strip()
            if key in TEXT_LIMITS and len(value) > TEXT_LIMITS[key]:
                fail(f'{allowed[key]} exceeds {TEXT_LIMITS[key]} characters.')
            if key == 'insured' and not value:
                fail('Insured (English) is required.')
            if key == 'ae' and not value:
                fail('AE is required.')
            if key == 'newRenew' and value not in ('New', 'Renew'):
                fail('New / Renew must be New or Renew.')
            if key == 'lossDate' and value:
                try:
                    value = date.fromisoformat(value).isoformat()
                except ValueError:
                    fail('DOL must be a valid date.')
            if key == 'lossDate' and not value and not t.historical:
                fail('An open claim needs a DOL.')
            if key == 'lossNo' and not value and t.batch_id is None:
                fail('Loss No. is required.')
            if str(old or '') != value:
                changes[key] = dict(before=old if old is not None else '', after=value)
        elif key == 'aePct':
            if value not in (40, 70, 100) or isinstance(value, bool):
                fail('The AE / Sub AE split must be 40, 70 or 100 (no Sub AE).')
            if old != value:
                changes[key] = dict(before=old, after=value)
        else:
            if value is None or value == '':
                fail(allowed[key] + ' is required.')
            number = _number(value, allowed[key])
            if key in ('gross', 'brokerage', 'claim'):
                error = policy.money_error(number, allowed[key], t.currency)
                if error:
                    fail(error)
            if key == 'share' and not 0 < number <= 100:
                fail('Share must be greater than zero and at most 100%.')
            if key in ('commissionRate', 'taxRate') and not 0 <= number <= 100:
                fail(allowed[key] + ' must be between 0 and 100%.')
            if not _same(old, number):
                money[key] = number
                changes[key] = dict(before=old, after=float(number))
    if not changes:
        fail('Nothing changed.')

    # People: an AE or Sub AE newly chosen must be employed; Sub AE needs a 40 / 70 split.
    from personnel.models import Personnel
    after = lambda k: changes[k]['after'] if k in changes else d.get(k)
    for key in ('ae', 'subAe'):
        if key in changes and changes[key]['after'] and not Personnel.objects.filter(name=changes[key]['after'], is_active=True).exists():
            fail(f'Select an employed {allowed[key]}.')
    if not claim and {'ae', 'subAe', 'aePct'} & set(changes):
        sub, pct = after('subAe') or '', after('aePct')
        if sub and pct not in (40, 70):
            fail('Choose a 40 / 60 or 70 / 30 split for the Sub AE.')
        if not sub and 'aePct' in changes and changes['aePct']['after'] != 100:
            fail('Without a Sub AE the AE keeps 100%.')
        if sub and sub == after('ae'):
            fail('AE and Sub AE must be different people.')
        if not sub and d.get('aePct') != 100:
            changes['aePct'] = dict(before=d.get('aePct'), after=100)

    before = state(t)
    old_perf = copy.deepcopy(rate_for(t)) if not claim else {}
    from .ledger import payload_for, details
    old_details = details(payload_for(t))

    for key, change in changes.items():
        if key not in money:
            d[key] = change['after']
    for key, number in money.items():
        d[key] = float(number)
    if money:
        d['amounts'] = _new_amounts(t, {k: float(v) for k, v in money.items()})
        d['brokerage'] = d['amounts'].get('brokerage', 0); d['claim'] = d['amounts'].get('claim', 0)
        new_details = details(payload_for(t))
        from cases.finance_workflow import active_reviews
        reviews = active_reviews({str(t.uid)})
        for no, old in old_details.items():
            new = new_details.get(no)
            if new is None or old['cashTracking'] != 'cash' or _same(old['amount'], new['amount']):
                continue
            side = 'Cedant' if old['partyType'] == 'cedant' else 'reinsurer'
            if t.historical or old['entries'] or abs(old['paid'] or 0) > 0.004:
                fail(f'{no}: the {side} side is already received or paid, so its amount cannot change. Use an endorsement for the difference.', 409)
            if (str(t.uid), no) in reviews:
                fail(f'{no} is in a Finance review batch. Cancel that review batch first, then correct and review again.', 409)
        changes['amounts'] = dict(before=before['data'].get('amounts'), after=d['amounts'])

    # Performance and Production.
    if not claim and (money or {'ae', 'subAe', 'aePct'} & set(changes)):
        rate = old_perf.get('rate')
        if rate is not None:
            try:
                new_perf = split_performance(d, d['amounts'], rate)
            except ValueError as exc:
                fail(str(exc))
            if t.fx_snapshot:
                t.fx_snapshot = {**new_perf, 'correctedAt': timezone.now().isoformat()}
            if _recognized(t) and _people(old_perf) != _people(new_perf):
                d.setdefault('productionBase', copy.deepcopy(old_perf))
                month = policy.revenue_month(None)
                adjustments = d.setdefault('productionAdjustments', [])
                last = adjustments[-1] if adjustments else None
                from production.models import ProductionReport
                if last and last['month'] == month and not ProductionReport.objects.filter(year_month=month, status='closed').exists():
                    last['new'] = copy.deepcopy(new_perf); last['reason'] = reason.strip()
                    if _people(last['old']) == _people(last['new']):
                        adjustments.pop()
                else:
                    adjustments.append(dict(no=len(adjustments) + 1, month=month, rate=rate, old=copy.deepcopy(old_perf),
                                            new=copy.deepcopy(new_perf), reason=reason.strip()))
                d['adjustmentMonths'] = sorted({x['month'] for x in adjustments})
                if not adjustments:
                    d.pop('adjustmentMonths', None)

    if 'insuredCn' in changes:
        actor = {'id': f'personnel:{person.pk}', 'name': person.name}
        master = policy.link_insured(changes['insuredCn']['after'], actor, str(t.uid))
        if master:
            d['insuredMasterId'] = master
        else:
            d.pop('insuredMasterId', None)
    if money and not t.historical:
        # Recompute the stored settlement state of the corrected accounts; receipts, payments and due dates stay.
        from cases.property_original import persist_settlements
        changed = {no for no, old in old_details.items() if no in new_details and not _same(old['amount'], new_details[no]['amount'])}
        t.financial = copy.deepcopy(t.financial)
        t.financial['transactions'] = [x for x in t.financial.get('transactions', []) if x.get('txNo') not in changed]
        payload = payload_for(t)
        try:
            persist_settlements(payload, timezone.now().isoformat(), {'id': f'personnel:{person.pk}', 'name': person.name})
        except (ValueError, OverflowError):
            fail('The corrected amounts cannot be settled with the current payment terms.')
        t.financial = {key: copy.deepcopy(payload.get(key, {} if key == 'swissAccounting' else []))
                       for key in ('paymentEntries', 'financeClaimTracking', 'swissAccounting', 'transactions')}
    t.data = d
    t.version += 1
    t.save()
    audit(person, t.pk, 'fields_corrected', before, dict(state(t), changes=changes), reason.strip())
    return t

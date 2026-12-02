"""Owner-approved facultative endorsement rules (2026-10-28).

Source identity and fixed terms are server-owned. Draft input is preserved
separately; period/completeness checks apply at Review/Announce.
"""
import calendar
import copy
import re
from datetime import date

VERSION = 'facultative-v1'
CONTEXT = 'endorsementSource'
FIXED = ('currency', 'reinsuranceStructure', 'classOfBusiness', 'classCode', 'reinsured',
         'riCommPct', 'taxPct', 'paymentTermsDays', 'splitEnabled', 'splitParties')
RI_FIXED = ('name', 'sharePct', 'riCommPct', 'taxPct', 'paymentTermsDays', 'foreignBroker')
DATES = ('policyFrom', 'policyTo', 'policyFromTime', 'policyToTime')


def day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


def add_months(value, months):
    index = value.year * 12 + value.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def period_issues(p):
    if p.get('reinsuranceStructure') not in ('QS', 'XOL'):
        return []
    start, end = day(p.get('policyFrom')), day(p.get('policyTo'))
    if not start or not end:
        return []  # Existing required/format validators report these.
    if end <= start:
        return [{'field': 'policyTo', 'label': 'Expiration date must be later than Effective date.'}]
    try:
        limit = add_months(start, 18)
    except ValueError:
        limit = date.max
    if end > limit:
        return [{'field': 'policyTo', 'label': 'The complete insurance period must not exceed 18 calendar months.'}]
    return []


def attach_source(p, source):
    prior = source.payload or {}
    p['endorsementRules'] = VERSION
    p[CONTEXT] = {'caseUid': str(source.case_uid), 'rowVersion': source.row_version,
                  'fixed': {k: copy.deepcopy(prior.get(k)) for k in FIXED},
                  'reinsurers': [{k: copy.deepcopy(r.get(k)) for k in RI_FIXED}
                                 for r in prior.get('reinsurers', [])],
                  **{k: prior.get(k) for k in DATES},
                  'previousEffectiveDate': prior.get('endoEffectiveDate') if source.parent_case_id else ''}
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(prior):p[CONTEXT]['overseaOriginalPremium']=prior.get('originalPremium')
    return p[CONTEXT]


def previous_case(case):
    from .models import Case
    return (Case.objects.filter(parent_case_id=case.parent_case_id, id__lt=case.pk,
                                recycled_at__isnull=True,
                                is_archived=False).order_by('-id').first() or case.parent_case)


def context_for(case):
    stored = case.payload or {}
    context = copy.deepcopy(stored.get(CONTEXT))
    source = previous_case(case)
    from .data_integrity import financial_issues
    from rest_framework.exceptions import APIException
    if source.status not in ('posted', 'closed'):
        error = APIException({'error': 'endorsement_source_status', 'message': 'The preceding source must remain Announced or Confirmed before continuing the endorsement.'})
        error.status_code = 409
        raise error
    source_issues = financial_issues(source.payload)
    if source_issues:
        error = APIException({'error': 'case_data_invalid', 'message': 'The source case contains invalid financial data. Its original data is retained.', 'issues': source_issues})
        error.status_code = 409
        raise error
    if not isinstance(context, dict) or not isinstance(context.get('fixed'), dict):
        temporary = {}
        context = attach_source(temporary, source)
    # Date validation follows the latest completed source even after a correction.
    context.update(policyFrom=source.payload.get('policyFrom'), policyTo=source.payload.get('policyTo'),
                   policyFromTime=source.payload.get('policyFromTime'), policyToTime=source.payload.get('policyToTime'),
                   previousEffectiveDate=source.payload.get('endoEffectiveDate') if source.parent_case_id else '')
    return context


def apply_fixed(p, context):
    p['endorsementRules'] = VERSION
    p[CONTEXT] = copy.deepcopy(context)
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(p) and 'overseaOriginalPremium' in context:p['originalPremium']=context['overseaOriginalPremium']
    for key in FIXED:
        p[key] = copy.deepcopy(context['fixed'].get(key))
    def fixed_rows(submitted):
        submitted = submitted if isinstance(submitted, list) else []
        return [{**(submitted[i] if i < len(submitted) and isinstance(submitted[i], dict) else {}),
                 **copy.deepcopy(row)} for i, row in enumerate(context['reinsurers'])]
    p['reinsurers'] = fixed_rows(p.get('reinsurers'))
    if p.get('installmentEnabled') and not oversea_enabled(p):
        for period in p.get('performanceInstallments') or []:
            if isinstance(period, dict):
                period['paymentTermsDays'] = p.get('paymentTermsDays')
                period['reinsurerPaymentTerms'] = {f'r{i+1}': row.get('paymentTermsDays') for i,row in enumerate(p['reinsurers'])}
    if isinstance(p.get('draftInput'), dict):
        raw = p['draftInput']
        for key in FIXED:
            raw[key] = copy.deepcopy(p[key])
        raw['reinsurers'] = fixed_rows(raw.get('reinsurers'))
        if raw.get('installmentEnabled') and not oversea_enabled(p):
            for period in raw.get('performanceInstallments') or []:
                if isinstance(period,dict):
                    period['paymentTermsDays'] = p.get('paymentTermsDays')
                    period['reinsurerPaymentTerms'] = {f'r{i+1}': row.get('paymentTermsDays') for i,row in enumerate(p['reinsurers'])}

def installment_issues(p):
    from decimal import Decimal, InvalidOperation
    from .oversea import enabled as oversea_enabled
    if not p.get('parentTwRef') or not p.get('installmentEnabled') or oversea_enabled(p): return []
    from .calc.payment_terms import allocate
    out=[]
    def add(field,label): out.append({'field':field,'label':label})
    rows=p.get('performanceInstallments') if isinstance(p.get('performanceInstallments'),list) else []
    if len(rows)<2: add('performanceInstallments','Use at least two installments.')
    weights=[]; previous=None; start=day(p.get('endoEffectiveDate')); end=day(p.get('policyTo'))
    for i,r in enumerate(rows):
        if not isinstance(r,dict): add('performanceInstallments','Invalid installment.');continue
        try:
            ratio=Decimal(str(r.get('ratio')))
            if not ratio.is_finite() or not 0<ratio<=100 or ratio != ratio.quantize(Decimal('.00000001')): raise ValueError()
            weights.append({'weight':ratio})
        except (InvalidOperation,ValueError): add(f'performanceInstallments.{i}.ratio','Enter a ratio greater than 0 with at most 8 decimal places.')
        stamp=day(r.get('paymentBaseDate'))
        if not stamp or not start or not end or not start<=stamp<=end or previous and stamp<=previous:
            add(f'performanceInstallments.{i}.paymentBaseDate','Dates must be strictly increasing and within the endorsement period.')
        if stamp: previous=stamp
        month=str(r.get('performanceMonth') or '')
        announce=str(p.get('endorsementAnnouncedAt') or p.get('announcedAt') or date.today().isoformat())[:7]
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month) or stamp and month<stamp.isoformat()[:7] or announce and month<announce:
            add(f'performanceInstallments.{i}.performanceMonth','Performance Month cannot be earlier than the base date or Announce month.')
    if len(weights)==len(rows) and sum(r['weight'] for r in weights)!=100:
        add('performanceInstallments','Installment ratios must total 100%.')
    if len(weights)==len(rows) and len(rows)>=2:
        amounts=[('originalPremium','100% Premium',p.get('originalPremium'))]+[(f'reinsurers.{i}.premium',f'Reinsurer {i+1} Premium',r.get('premium')) for i,r in enumerate(p.get('reinsurers') or []) if isinstance(r,dict)]
        for field,label,raw in amounts:
            try: value=Decimal(str(raw))
            except (InvalidOperation,ValueError): continue
            if not value.is_finite() or value==0:
                add(field,label+' adjustment must not be 0 for an installment endorsement.')
            elif any(v==0 for v in allocate(float(value),weights,p)):
                add(field,label+' allocation must be nonzero in every installment; adjust the ratios.')
    return out


def endorsement_issues(p, context=None):
    issues = period_issues(p)
    if not p.get('parentTwRef'):
        return issues
    context = context or p.get(CONTEXT) or {}
    if context and 'Period' not in (p.get('endoTypes') or []):
        if any(p.get(k) != context.get(k) for k in ('policyFrom', 'policyTo')) or any((p.get(k) or '12:00') != (context.get(k) or '12:00') for k in ('policyFromTime', 'policyToTime')):
            issues.append({'field': 'endoTypes', 'label': 'Select Period for an endorsement that changes the insurance period.'})
    effective = day(p.get('endoEffectiveDate'))
    if effective:
        start, end = day(context.get('policyFrom')), day(context.get('policyTo'))
        if 'Period' not in (p.get('endoTypes') or []) and start and end and not start <= effective <= end:
            issues.append({'field': 'endoEffectiveDate', 'label': 'Endorsement effective date must be within the latest insurance period, including both boundary dates.'})
        previous = day(context.get('previousEffectiveDate'))
        if previous and effective < previous:
            issues.append({'field': 'endoEffectiveDate', 'label': 'Endorsement effective date cannot be earlier than the preceding endorsement.'})
    return issues


def date_edit_error(candidate, stored, *, unlocked=False):
    def value(p, key):
        return (p.get(key) or '12:00') if key.endswith('Time') else p.get(key)
    if any(value(candidate, k) != value(stored, k) for k in DATES):
        if 'Period' not in (candidate.get('endoTypes') or []):
            return 'Select Period before changing the insurance period.'
        if not unlocked:
            return 'Unlock risk fields before changing the insurance period.'
    return ''


def all_zero(p):
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(p):return bool(p.get('parentTwRef')) and (p.get('premiumAdjustment') in (None, 0)) and all(r.get('brokerageAmount')==0 for r in p.get('reinsurers') or [])
    rows = p.get('reinsurers')
    return (bool(p.get('parentTwRef')) and p.get('originalPremium') == 0
            and isinstance(rows, list) and bool(rows)
            and all(isinstance(r, dict) and r.get('premium') == 0 for r in rows))

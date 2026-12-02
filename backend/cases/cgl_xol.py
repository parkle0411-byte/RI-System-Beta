"""CGL XOL risk terms. Kept separate while the placement workflow is built."""
from decimal import Decimal, InvalidOperation

BASES = ('any one occurrence', 'any one claim')
RETENTIONS = ('Deductible', 'Self-Insured Retention')


def defaults():
    return {
        'limitBasis': 'any one occurrence',
        'underlyingBasis': 'any one occurrence',
        'underlyingAmount': None,
        'underlyingRetention': 'Deductible',
        'sublimits': [],
        'retentions': {
            'Deductible': {'active': True, 'amount': None, 'description': 'each and every occurrence'},
            'Self-Insured Retention': {'active': False, 'amount': None, 'description': 'each and every occurrence'},
        },
    }


def scope(payload):
    return (isinstance(payload, dict)
            and str(payload.get('classOfBusiness') or '').strip().casefold() == 'commercial general liability'
            and str(payload.get('reinsuranceStructure') or '').strip().upper() == 'XOL')


def _money(value, currency):
    if value is None or isinstance(value, bool) or not str(value).strip():
        return None
    try:
        amount = Decimal(str(value))
        unit = Decimal('1') if currency == 'TWD' else Decimal('.01')
        if not amount.is_finite() or amount <= 0 or amount != amount.quantize(unit):
            return None
        return amount
    except (InvalidOperation, TypeError, ValueError):
        return None


def issues(payload):
    if not scope(payload):
        return []
    xol = payload.get('cglXol') if isinstance(payload.get('cglXol'), dict) else {}
    currency = str(payload.get('currency') or '').upper()
    result = []
    def add(field, label):
        result.append({'field': field, 'label': label})
    if currency not in ('TWD', 'USD'):
        add('currency', 'CGL XOL Currency must be TWD or USD.')
    if payload.get('splitEnabled'):
        parties=payload.get('splitParties') if isinstance(payload.get('splitParties'),list) else []
        try: shares=tuple(Decimal(str(row.get('pct'))) for row in parties if isinstance(row,dict))
        except InvalidOperation: shares=()
        if len(parties)!=2 or shares not in ((Decimal(40),Decimal(60)),(Decimal(70),Decimal(30))):
            add('splitParties','Reinsurance Staff / Other Staff split must be 40% / 60% or 70% / 30%.')
    from .sum_insured import all_facility
    for key, label in (('subjectivities', 'Subjectivities'), ('taxPct', 'Cedant Tax'), ('paymentTermsDays', 'Cedant Collection Days')):
        if payload.get(key) is None or not str(payload.get(key)).strip(): add(key, label + ' is required.')
    if not all_facility(payload):
        for key, label in (('reinsuredRetention', 'Reinsured’s Retention'), ('expressWarranties', 'Express Warranties'), ('conditionsPrecedent', 'Conditions Precedent')):
            if not str(payload.get(key) or '').strip(): add(key, label + ' is required.')
    def days(value):
        try:
            n = Decimal(str(value))
            return n.is_finite() and n >= 15 and n == n.to_integral_value()
        except (InvalidOperation, ValueError): return False
    if not days(payload.get('paymentTermsDays')):
        add('paymentTermsDays', 'Cedant Collection Days must be an integer of at least 15.')
    for i, row in enumerate(payload.get('reinsurers') or []):
        if not isinstance(row, dict): continue
        if row.get('taxPct') is None or not str(row.get('taxPct')).strip(): add(f'reinsurers.{i}.taxPct', f'Reinsurer {i + 1} Tax is required.')
        if not days(row.get('paymentTermsDays')): add(f'reinsurers.{i}.paymentTermsDays', f'Reinsurer {i + 1} Payment Terms Days must be an integer of at least 15.')
    if payload.get('installmentEnabled') and not payload.get('parentTwRef'):
        from datetime import date
        previous = None
        start, end = payload.get('policyFrom'), payload.get('policyTo')
        for i, row in enumerate(payload.get('performanceInstallments') or []):
            if not isinstance(row, dict): continue
            if _money(row.get('premium'),currency) is None:
                add(f'performanceInstallments.{i}.premium', f'Installment {i+1} Premium must be greater than 0 and use the currency precision.')
            stamp = row.get('paymentBaseDate')
            try:
                date.fromisoformat(stamp)
                valid_date = bool(start and end and start <= stamp <= end and (previous is None or previous < stamp))
            except (ValueError, TypeError): valid_date = False
            if not valid_date: add(f'performanceInstallments.{i}.paymentBaseDate', 'Payment Base Dates must be in the policy period and strictly increasing.')
            previous = stamp if valid_date else previous
            if row.get('paymentTermsDays') != payload.get('paymentTermsDays'):
                add(f'performanceInstallments.{i}.paymentTermsDays', 'Installment Cedant Collection Days must match the case.')
            mapping = row.get('reinsurerPaymentTerms') if isinstance(row.get('reinsurerPaymentTerms'), dict) else {}
            for j, ri in enumerate(payload.get('reinsurers') or []):
                if isinstance(ri, dict) and mapping.get(f'r{j+1}') != ri.get('paymentTermsDays'):
                    add(f'performanceInstallments.{i}.reinsurerPaymentTerms.r{j+1}', f'Installment Reinsurer {j+1} terms must match that reinsurer.')
    if not payload.get('parentTwRef'):
        if _money(payload.get('originalPremium'), currency) is None:
            add('originalPremium', '100% Premium must be greater than 0 and use the currency precision.')
        for i, row in enumerate(payload.get('reinsurers') or []):
            if isinstance(row, dict) and _money(row.get('premium'), currency) is None:
                add(f'reinsurers.{i}.premium', f'Reinsurer {i + 1} Premium must be greater than 0 and use the currency precision.')
    for i, row in enumerate(payload.get('lossRecord') or []):
        if isinstance(row,dict) and row.get('lossPaid') is not None:
            try:
                amount=Decimal(str(row['lossPaid']))
                if not amount.is_finite() or amount<=0: raise ValueError()
            except (InvalidOperation,ValueError):
                add(f'lossRecord.{i}.lossPaid', f'Loss {i + 1} Loss Amount must be greater than 0.')
    total = Decimal(0)
    for i, row in enumerate(payload.get('reinsurers') or []):
        if not isinstance(row, dict): continue
        try:
            share = Decimal(str(row.get('sharePct')))
            if not share.is_finite() or not 0 < share <= 100 or share != share.quantize(Decimal('.00000001')):
                raise ValueError()
            total += share
        except (InvalidOperation, ValueError):
            add(f'reinsurers.{i}.sharePct', f'Reinsurer {i + 1} share must be greater than 0, at most 100%, and have at most 8 decimal places.')
    if total > 100:
        add('reinsurers', 'Total Order Hereon must not exceed 100%.')
    if _money(payload.get('limitOfLiability'), currency) is None:
        add('limitOfLiability', 'Limit of Indemnity must be greater than 0 and use the currency precision.')
    underlying = _money(xol.get('underlyingAmount'), currency)
    if underlying is None:
        add('cglXol.underlyingAmount', 'Underlying Limits must be greater than 0 and use the currency precision.')
    for key, label in (('limitBasis', 'Limit of Indemnity'), ('underlyingBasis', 'Underlying Limits')):
        if xol.get(key) not in BASES:
            add('cglXol.' + key, label + ' requires an occurrence or claim option.')
    selected = xol.get('underlyingRetention')
    if selected not in RETENTIONS:
        add('cglXol.underlyingRetention', 'Select the underlying Deductible or Self-Insured Retention.')
    entries = xol.get('sublimits')
    if entries is not None and not isinstance(entries,list):
        add('cglXol.sublimits','Sub-Limits must be a list.')
    entries = entries if isinstance(entries, list) else []
    seen = set()
    for i, row in enumerate(entries):
        row = row if isinstance(row, dict) else {}
        amount = _money(row.get('amount'), currency)
        description = str(row.get('description') or '').strip() if isinstance(row.get('description'),str) else ''
        if amount is None:
            add(f'cglXol.sublimits.{i}.amount', f'Sub-Limit {i + 1} requires an amount greater than 0.')
        elif underlying is not None and amount > underlying:
            add(f'cglXol.sublimits.{i}.amount', f'Sub-Limit {i + 1} cannot exceed Underlying Limits.')
        if not description:
            add(f'cglXol.sublimits.{i}.description', f'Sub-Limit {i + 1} requires a description.')
        elif description.lower() in seen:
            add(f'cglXol.sublimits.{i}.description', 'Combine Sub-Limits with the same description.')
        seen.add(description.lower())
    groups = xol.get('retentions') if isinstance(xol.get('retentions'), dict) else {}
    for kind in RETENTIONS:
        row = groups.get(kind) if isinstance(groups.get(kind), dict) else {}
        active = row.get('active') is True
        if kind == selected and not active:
            add('cglXol.retentions.' + kind, 'Complete the selected Underlying Policy ' + kind + '.')
        if not active:
            continue
        amount = _money(row.get('amount'), currency)
        if amount is None:
            add('cglXol.retentions.' + kind + '.amount', kind + ' requires an amount greater than 0.')
        elif kind == 'Deductible' and underlying is not None and amount > underlying:
            add('cglXol.retentions.' + kind + '.amount', 'Deductible cannot exceed Underlying Limits.')
        if not isinstance(row.get('description'),str) or not row.get('description').strip():
            add('cglXol.retentions.' + kind + '.description', kind + ' requires a description.')
    return result


def sorted_sublimits(payload):
    xol = payload.get('cglXol') if isinstance(payload.get('cglXol'), dict) else {}
    rows = xol.get('sublimits') if isinstance(xol.get('sublimits'), list) else []
    currency = str(payload.get('currency') or '').upper()
    return sorted((row for row in rows if isinstance(row, dict)),
                  key=lambda row: _money(row.get('amount'), currency) or Decimal('-1'), reverse=True)


def document_terms(payload):
    """Build document wording only after formal validation has succeeded."""
    problems = issues(payload)
    if not scope(payload) or problems:
        raise ValueError('Complete CGL XOL risk terms before producing document wording.')
    xol = payload['cglXol']
    currency = payload['currency'].upper()
    def amount(value):
        return currency + format(Decimal(str(value)), ',.2f')
    limit = f"{amount(payload['limitOfLiability'])} {xol['limitBasis']} and in annual aggregate in excess of Underlying Policy"
    underlying = f"{amount(xol['underlyingAmount'])} {xol['underlyingBasis']} and in annual aggregate in excess of Underlying Policy {xol['underlyingRetention']}"
    sublimits = [f"{amount(row['amount'])} {row['description'].strip()}" for row in sorted_sublimits(payload)]
    retentions = []
    for kind in RETENTIONS:
        row = xol.get('retentions', {}).get(kind, {})
        if row.get('active') is True:
            retentions.append({'title': 'UNDERLYING POLICY ' + kind.upper(),
                               'text': f"{amount(row['amount'])} {row['description'].strip()}"})
    return {'limit': limit, 'underlying': underlying, 'sublimits': sublimits, 'retentions': retentions}

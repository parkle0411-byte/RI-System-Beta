"""Great American Singapore Facility Property: owner-confirmed quarterly/manual rules."""
from datetime import date
from .allianz_accounting import objects
from .claim_security import property_claim_reinsurer

NAME = 'Great American Insurance Company, Singapore Branch (Facility)'
FIELDS = ('greatAmericanFacility', 'greatAmericanCase', 'offsetAllowed', 'cedantReceiptConfirmed',
          'paymentAllowed', 'paymentBlockedReason', 'sourceBaseDate', 'accountingLeadDays')


def is_great_american(name):
    return ' '.join(str(name or '').split()).casefold() == NAME.casefold()


def target(payload, name):
    return payload.get('reinsuranceStructure') != 'FACILITY' and str(payload.get('classOfBusiness') or '').strip().casefold() in ('property', 'electronic equipment') and is_great_american(name)


def applies(payload):
    return any(target(payload, r.get('name')) for r in objects(payload.get('reinsurers')))


def payment_dates(payload, installment):
    from .calc.payment_terms import endorsement_base_date, add_calendar_days
    source = installment.get('baseDate', '')
    if payload.get('parentTwRef') and not payload.get('installmentEnabled'):
        source = endorsement_base_date(payload)
    try:
        value = date.fromisoformat(source)
        month = ((value.month - 1) // 3 + 1) * 3
        base = date(value.year, month, 31 if month in (3, 12) else 30).isoformat()
    except (ValueError, TypeError):
        base = ''
    return source, base, add_calendar_days(base, 90) if base else '', add_calendar_days(base, 80) if base else ''


def apply_schedules(payload, items, now):
    if applies(payload):
        for item in items:
            item.update(greatAmericanCase=True, offsetAllowed=False)
    return items


def claim_is_great_american(payload, tx):
    return is_great_american(property_claim_reinsurer(payload, tx))


def apply_details(payload, details, schedule, now):
    by_key = {r['scheduleKey']: r for r in schedule}
    for no, detail in details.items():
        if detail['_source'] == 'premium':
            rows = [by_key[p['scheduleKey']] for p in detail.get('cashParts', []) if p['scheduleKey'] in by_key]
            target = [r for r in rows if r.get('greatAmericanFacility')]
            if target or (applies(payload) and detail['partyType'] == 'cedant'):
                detail.update(greatAmericanCase=True, offsetAllowed=False)
            if target:
                detail['greatAmericanFacility'] = True
                if detail['amount'] > 0:
                    detail['canCancelSettlement'] = False
        else:
            if applies(payload):
                detail['greatAmericanCase'] = True
            if not claim_is_great_american(payload, detail['_tx']):
                continue
            detail['greatAmericanCaseClaim'] = True
            if detail['partyType'] == 'reinsurer' and detail['paymentDirection'] == 'receivable':
                detail.update(greatAmericanClaim=True, trackingHistory=[h for h in objects(payload.get('greatAmericanClaimTracking')) if h.get('txNo') == no])
    return details

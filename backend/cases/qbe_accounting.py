"""QBE Facility Property: owner-confirmed quarterly/manual rules."""
import re
from datetime import date
from .allianz_accounting import objects
from .claim_security import property_claim_reinsurer

NAME = 'QBE Hongkong & Shanghai Insurance Limited (Facility)'
FIELDS = ('qbeFacility', 'qbeCase', 'offsetAllowed', 'cedantReceiptConfirmed',
          'paymentAllowed', 'paymentBlockedReason', 'sourceBaseDate', 'accountingLeadDays', 'underwritingYear', 'underwritingQuarter', 'qbeLegacyCompleted')


def is_qbe(name):
    return ' '.join(str(name or '').split()).casefold() == NAME.casefold()


def target(payload, name):
    return payload.get('reinsuranceStructure') != 'FACILITY' and str(payload.get('classOfBusiness') or '').strip().casefold() in ('property', 'electronic equipment') and is_qbe(name)


def applies(payload):
    return any(target(payload, r.get('name')) for r in objects(payload.get('reinsurers')))


def payment_dates(payload, installment):
    from .calc.payment_terms import endorsement_base_date, add_calendar_days
    source = installment.get('baseDate', '')
    if payload.get('parentTwRef') and not payload.get('installmentEnabled'):
        source = endorsement_base_date(payload)
    try:
        value = date.fromisoformat(source)
        # Underwriting year: August 1 through July 31 of the following year.
        if value.month >= 11:
            base = date(value.year + 1, 1, 31)
        elif value.month >= 8:
            base = date(value.year, 10, 31)
        elif value.month >= 5:
            base = date(value.year, 7, 31)
        elif value.month >= 2:
            base = date(value.year, 4, 30)
        else:
            base = date(value.year, 1, 31)
        base = base.isoformat()
    except (ValueError, TypeError):
        base = ''
    return source, base, add_calendar_days(base, 90) if base else '', add_calendar_days(base, 80) if base else ''


def legacy_completed(payload, schedule_key, item=None):
    """Preserve dates of pre-QBE completed schedules, without rewriting history.

    New confirmations record the rule version. Existing confirmations without that
    marker retain the previously booked date calculation for this obligation.
    """
    from .facility_accounting import state_for, is_confirmed, schedule_signature
    state = state_for(payload, 'schedule:' + schedule_key)
    completed = bool(state.get('confirmed') and state.get('confirmedAt') and not state.get('qbeRuleVersion'))
    if not completed or item is None:
        return completed
    fingerprint = schedule_signature(payload, {**item, 'scheduleKey':schedule_key})
    return abs(item['outstanding']) < .005 and is_confirmed(payload, 'schedule:' + schedule_key, fingerprint)


def apply_schedules(payload, items, now):
    from .calc.payment_terms import taipei_date
    from .payment_policy import scheduled_payment_status
    today = taipei_date(now)
    if applies(payload):
        for item in items:
            item.update(qbeCase=True, offsetAllowed=False)
            rows = objects(payload.get('reinsurers'))
            match = re.fullmatch(r'r([1-9][0-9]*)', str(item.get('partyKey') or ''))
            index = int(match[1]) - 1 if match else -1
            if item.get('partyType') == 'reinsurer' and 0 <= index < len(rows) and target(payload, rows[index].get('name')):
                item['qbeFacility'] = True
                item['qbeLegacyCompleted'] = legacy_completed(payload, item['scheduleKey'], item)
                if item['amount'] < 0:
                    item['status'] = scheduled_payment_status(
                        item.get('contractDueDate'), item.get('dueDate'), item.get('manualSettlementConfirmed'),
                        abs(item['outstanding']) > .004, today,
                    )
                if item.get('sourceBaseDate'):
                    d = date.fromisoformat(item['sourceBaseDate'])
                    item['underwritingYear'] = d.year if d.month >= 8 else d.year - 1
                    item['underwritingQuarter'] = ((d.month - 8) % 12) // 3 + 1
    return items


def claim_is_qbe(payload, tx):
    return is_qbe(property_claim_reinsurer(payload, tx))


def apply_details(payload, details, schedule, now):
    from .calc.payment_terms import taipei_date
    from .payment_policy import scheduled_payment_status
    today = taipei_date(now)
    by_key = {r['scheduleKey']: r for r in schedule}
    for no, detail in details.items():
        if detail['_source'] == 'premium':
            rows = [by_key[p['scheduleKey']] for p in detail.get('cashParts', []) if p['scheduleKey'] in by_key]
            target = [r for r in rows if r.get('qbeFacility')]
            if target or (applies(payload) and detail['partyType'] == 'cedant'):
                detail.update(qbeCase=True, offsetAllowed=False)
            if target:
                detail['qbeFacility'] = True
                if detail['amount'] < 0:
                    detail['paymentStatus'] = scheduled_payment_status(
                        detail.get('contractDueDate'), detail.get('dueDate'), detail.get('manualSettlementConfirmed'),
                        abs(detail['outstanding']) > .004, today,
                    )
                if detail['amount'] > 0:
                    detail['canCancelSettlement'] = False
        else:
            if applies(payload):
                detail['qbeCase'] = True
            if not claim_is_qbe(payload, detail['_tx']):
                continue
            detail['qbeCaseClaim'] = True
            from .facility_accounting import state_for
            state = state_for(payload, 'tx:' + no)
            detail['qbeLegacyCompleted'] = bool(detail.get('manualSettlementConfirmed') and not state.get('qbeRuleVersion'))
            if detail['partyType'] == 'reinsurer' and detail['paymentDirection'] == 'receivable':
                detail.update(qbeClaim=True, trackingHistory=[h for h in objects(payload.get('qbeClaimTracking')) if h.get('txNo') == no])
    return details

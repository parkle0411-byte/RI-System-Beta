"""Property XOL terms for individually placed layers."""

from decimal import Decimal, InvalidOperation

VERSION = 'property-xol-v1'

def scope(payload):
    return (isinstance(payload, dict)
            and payload.get('propertyXolRules') == VERSION
            and str(payload.get('classOfBusiness') or '').strip().casefold() == 'property'
            and str(payload.get('reinsuranceStructure') or '').strip().upper() == 'XOL')

def issues(payload):
    if not scope(payload):
        return []
    problems = []
    def amount(value):
        if value is None or isinstance(value, bool) or not str(value).strip():
            return None
        try:
            result = Decimal(str(value))
            return result if result.is_finite() else None
        except (InvalidOperation, ValueError):
            return None
    limit = amount(payload.get('limitOfLiability'))
    excess = amount(payload.get('propertyXolExcess'))
    if limit is None or limit <= 0:
        problems.append({'field': 'limitOfLiability', 'label': 'Limit of Liability must be greater than 0.'})
    if excess is None or excess < 0:
        problems.append({'field': 'propertyXolExcess', 'label': 'Excess of must be 0 or greater.'})
    return problems

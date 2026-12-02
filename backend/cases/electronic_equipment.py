"""Electronic Equipment QS coverage information."""
import math

TYPE = 'Electronic Equipment Facultative Reinsurance'
COVERAGES = ('Loss of External Data Storage Media', 'Computer Extra Expenses', 'Business Interruption Insurance')


def scope(payload):
    return isinstance(payload, dict) and str(payload.get('classOfBusiness') or '').strip().casefold() == 'electronic equipment'


def normalize_coverage(rows, subject):
    remaining = [dict(row) for row in rows if isinstance(row, dict)]
    known = {name.casefold() for name in COVERAGES} | {'business interruption'}
    canonical = len(remaining) >= 4 and all(
        str(remaining[i + 1].get('name') or '').strip().casefold() == name.casefold()
        for i, name in enumerate(COVERAGES)
    )
    subject_index = next((i for i, row in enumerate(remaining)
                          if subject and str(row.get('name') or '').strip() == str(subject).strip()), None)
    if canonical:
        index = 0
    elif subject_index is not None:
        index = subject_index
    else:
        index = next((i for i, row in enumerate(remaining)
                      if str(row.get('name') or '').strip().casefold() not in known), None)
    first = remaining.pop(index) if index is not None else {}
    if subject and first.get('name') and first['name'] != subject and not first.get('legacyName'):
        first['legacyName'] = first['name']
    if first.get('notCovered') is True:
        first['legacyNotCovered'] = True
    result = [{**first, 'name': str(subject or first.get('name') or ''), 'amount': first.get('amount'), 'notCovered': False}]
    for name in COVERAGES:
        aliases = {name.casefold()}
        if name == 'Business Interruption Insurance':
            aliases.add('business interruption')
        index = next((i for i, row in enumerate(remaining)
                      if str(row.get('name') or '').strip().casefold() in aliases), None)
        row = remaining.pop(index) if index is not None else {}
        result.append({**row, 'name': name, 'amount': row.get('amount'), 'notCovered': True if index is None else row.get('notCovered') is True})
    return result + [row for row in remaining if str(row.get('name') or '').strip() or row.get('amount') is not None]


def issues(payload):
    if not scope(payload):
        return []
    result = []
    if str(payload.get('reinsuranceStructure') or '').upper() not in ('QS', 'FACULTATIVE'):
        result.append({'field': 'reinsuranceStructure', 'label': 'Electronic Equipment requires Quota Share'})
    coverage = payload.get('equipmentCoverage')
    if not isinstance(coverage, list) or not coverage:
        result.append({'field': 'equipmentCoverage', 'label': 'Add at least one Coverage & Sum Insured entry'})
        return result
    for index, row in enumerate(coverage[:4]):
        row = row if isinstance(row, dict) else {}
        if not str(row.get('name') or '').strip():
            result.append({'field': f'equipmentCoverage.{index}.name', 'label': f'Coverage {index + 1} name'})
        if row.get('notCovered') is True:
            continue
        amount = row.get('amount')
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
            result.append({'field': f'equipmentCoverage.{index}.amount', 'label': f'Coverage {index + 1} amount must be greater than 0'})
    return result

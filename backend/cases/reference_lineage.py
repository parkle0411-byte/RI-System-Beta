"""Resolve policy-year ancestry without guessing or modifying existing Cases.

Endorsements point at their year root. Renewal roots reference the latest
source by TW reference. A missing, duplicated or circular reference must be
reported for human review instead of merging unrelated document collections.
"""


def resolve_lineage(records, case_id):
    """Return ordered year-root IDs (oldest first), or a review reason.

    Records are dictionaries containing id, parent_id, tw_ref and renewed_from.
    Callers must include archived/recycled records when resolving identities;
    visibility and access checks are a separate concern.
    """
    by_id = {}
    for record in records:
        if record['id'] in by_id:
            return {'years': [], 'review': 'duplicate_case_id'}
        by_id[record['id']] = record
    by_ref = {}
    for record in records:
        previous = record.get('previous_refs') if isinstance(record.get('previous_refs'), list) else []
        for value in [record.get('tw_ref'), *previous]:
            reference = value.strip().casefold() if isinstance(value, str) else ''
            if reference:
                by_ref.setdefault(reference, {})[record['id']] = record
    visited, years = set(), []
    current = by_id.get(case_id)
    if current is None:
        return {'years': [], 'review': 'case_not_found'}
    while current:
        if current['id'] in visited:
            return {'years': [], 'review': 'cyclic_relationship'}
        visited.add(current['id'])
        parent_id = current.get('parent_id')
        if parent_id is not None:
            current = by_id.get(parent_id)
            if current is None:
                return {'years': [], 'review': 'missing_parent'}
            continue
        if current.get('case_kind') == 'endorsement':
            return {'years': [], 'review': 'missing_endorsement_parent'}
        years.append(current['id'])
        # A manually entered policy is the start of its own chain, even when
        # its business New/Renew field says Renew. That field describes the
        # business; only the system's Renewal workflow creates an ancestry.
        if current.get('case_kind') == 'original':
            break
        ref = str(current.get('renewed_from') or '').strip()
        if not ref:
            if current.get('case_kind') == 'renewal':
                return {'years': [], 'review': 'missing_renewal_source'}
            break
        if current.get('case_kind') not in (None, 'renewal'):
            return {'years': [], 'review': 'unverified_renewal_relationship'}
        candidates = list(by_ref.get(ref.casefold(), {}).values())
        if len(candidates) != 1:
            return {'years': [], 'review': 'missing_renewal_source' if not candidates else 'ambiguous_renewal_source'}
        current = candidates[0]
    return {'years': list(reversed(years)), 'review': None}


def plan_year_groups(records):
    """Preview safe annual groups; never write or guess unresolved relationships.

    An unresolved renewal remains ungrouped so a caller can show it for human
    review. Endorsements help resolve a source reference but are not year links.
    """
    groups = {}
    review = []
    for record in records:
        if record.get('parent_id') is not None:
            continue
        result = resolve_lineage(records, record['id'])
        if result['review']:
            review.append({'case_id': record['id'], 'reason': result['review']})
            continue
        years = result['years']
        groups.setdefault(years[0], set()).update(years)
    return {
        'groups': [sorted(years) for _, years in sorted(groups.items())],
        'review': sorted(review, key=lambda item: item['case_id']),
    }

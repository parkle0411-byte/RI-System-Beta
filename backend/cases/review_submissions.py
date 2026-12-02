"""Recover the original Mark reviewed submission for pre-existing review records."""
from collections import defaultdict

from audit.models import AuditLog
from legacy.models import LegacyAudit


REVIEW_ACTION = 'finance_accounts_reviewed'
LOOKUP_CHUNK_SIZE = 500


def _operation_identity(event):
    return (
        ' '.join(event.party_name.split()).casefold(),
        event.created_by,
        event.review_date,
        event.reference,
        event.note,
    )


def _audit_links(case_ids):
    """Read only the linked event IDs, without loading the audit payloads."""
    for start in range(0, len(case_ids), LOOKUP_CHUNK_SIZE):
        ids = case_ids[start:start + LOOKUP_CHUNK_SIZE]
        yield from AuditLog.objects.filter(
            action=REVIEW_ACTION, entity_type='case', entity_id__in=ids,
        ).values_list('entity_id', 'metadata__reviewEventIds').iterator()
        yield from LegacyAudit.objects.filter(
            action=REVIEW_ACTION, entity__in=ids,
        ).values_list('entity', 'after__financeOperation__reviewEventIds').iterator()


def historical_submission_keys(events):
    """Return a common key only when a persisted audit record proves the linkage.

    Currency partitions from a single submission share their review metadata.
    Matching metadata merely narrows the audit query. It cannot link events.
    """
    old_events = defaultdict(list)
    for event in events:
        if event.submission_id is None:
            old_events[_operation_identity(event)].append(event)

    eligible = {}
    for group in old_events.values():
        if any(event.status == 'active' for event in group) and len({event.currency for event in group}) > 1:
            eligible.update((str(event.pk), event) for event in group)
    if not eligible:
        return {}

    cases_by_event = {
        event_id: {member['caseUid'] for member in event.members
                   if isinstance(member, dict) and isinstance(member.get('caseUid'), str)}
        for event_id, event in eligible.items()
    }
    case_ids = sorted({case_id for ids in cases_by_event.values() for case_id in ids})
    proofs = defaultdict(set)
    for entity, ids in _audit_links(case_ids):
        if not isinstance(ids, list) or len(ids) < 2 or any(not isinstance(i, str) or i not in eligible for i in ids):
            continue
        linked = [eligible[i] for i in ids]
        if len({event.currency for event in linked}) != len(ids):
            continue
        if len({_operation_identity(event) for event in linked}) != 1:
            continue
        if not any(entity in cases_by_event[i] for i in ids):
            continue
        proof = frozenset(ids)
        for event_id in proof:
            proofs[event_id].add(proof)

    result = {}
    for event_id, alternatives in proofs.items():
        if len(alternatives) != 1:
            continue
        proof = next(iter(alternatives))
        if all(proofs[member] == {proof} for member in proof):
            result[event_id] = min(proof)
    return result

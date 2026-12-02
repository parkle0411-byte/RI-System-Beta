"""Resolve the reinsurer recorded on a Property claim transaction."""
import re

from .accounting_policy import rows

_CLAIM_REINSURER_SUFFIX = re.compile(r'-R([1-9][0-9]*)-T[12]$')


def property_claim_reinsurer(payload, tx):
    if tx.get('source') != 'claim':
        return None
    split = tx.get('splitSource')
    source = split if isinstance(split, dict) else payload
    class_name = source.get('classOfBusiness', payload.get('classOfBusiness'))
    if str(class_name or '').strip().casefold() != 'property':
        return None

    # Historical endorsements keep their own security. The payee, broker and
    # client-provided flags must not establish the reinsurer's identity.
    reinsurers = rows(source.get('reinsurers'))
    match = _CLAIM_REINSURER_SUFFIX.search(str(tx.get('txNo') or '')) if isinstance(split, dict) else None
    index = int(match[1]) - 1 if match else tx.get('reinsurerIdx')
    if (isinstance(index, (int, float)) and not isinstance(index, bool) and index >= 0
            and int(index) == index and index < len(reinsurers)):
        return reinsurers[int(index)].get('name')
    return None

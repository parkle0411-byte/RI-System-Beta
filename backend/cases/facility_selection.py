"""Case selection restrictions confirmed by the owner, 2026-10-22.

Selection scope is independent of accounting scope. Existing cases are never
rewritten; invalid combinations must be corrected before a new case write.
"""
import re
from .swiss_cgl import SWISS_NAME, SWISS_SINGAPORE_NAME

RULES = (("Lloyd's Underwriter Syndicate No. 0609 AUW (Facility)", 'AUW Facility', ('Property',)), ('Allianz Global Corporate & Specialty SE, Hong Kong Branch (Facility)', 'Allianz Facility', ('Property',)), ('Great American Insurance Company, Singapore Branch (Facility)', 'Great American Facility', ('Property',)), ('QBE Hongkong & Shanghai Insurance Limited (Facility)', 'QBE Facility', ('Property',)), ('Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)', 'Swiss Re Asia Facility', ('Property', 'Commercial General Liability')), (SWISS_SINGAPORE_NAME, 'Swiss Re Singapore Facility', ('Commercial General Liability',)))


def selection_issues(payload):
    if not isinstance(payload, dict):
        return []
    rows = payload.get("reinsurers")
    if not isinstance(rows, list):
        rows = []
    klass = str(payload.get("classOfBusiness") or "").strip().casefold()
    structure = str(payload.get("reinsuranceStructure") or "").strip().upper()
    issues = []
    if klass == 'electronic equipment' and structure and structure not in ('QS', 'FACULTATIVE'):
        issues.append({'field': 'reinsuranceStructure', 'label': 'Electronic Equipment requires Quota Share.'})
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        name = " ".join(str(row.get("name") or "").split()).casefold()
        if klass == 'product recall' and re.search(r'\bfacility\b', name):
            issues.append({'field': f'reinsurers.{index}.name', 'label': f'Reinsurer {index + 1}: Facility is not available for Product Recall.'})
            continue
        if klass == 'stock throughput' and re.search(r'\bfacility\b', name) and not any(name == target.casefold() for target, _, _ in RULES):
            issues.append({"field": f"reinsurers.{index}.name", "label": f"Reinsurer {index + 1}: Facility is not available for Stock Throughput."})
            continue
        for target, label, allowed in RULES:
            if name == target.casefold() and klass not in [c.casefold() for c in allowed] and not (klass == 'electronic equipment' and 'Property' in allowed):
                allowed = (*allowed, 'Electronic Equipment') if 'Property' in allowed else allowed
                issues.append({"field": f"reinsurers.{index}.name",
                               "label": f"Reinsurer {index + 1}: {label} is available only for {' or '.join(allowed)}."})
                break
            if name == target.casefold() and target in (SWISS_NAME, SWISS_SINGAPORE_NAME) and klass == 'commercial general liability' and structure not in ('QS', 'XOL'):
                issues.append({"field": "reinsuranceStructure",
                               "label": f"Reinsurer {index + 1}: Swiss Re CGL Facility is available only for Quota Share or Excess of Loss."})
                break
    return issues

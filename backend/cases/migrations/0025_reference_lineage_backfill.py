"""Conservative existing-year association; unresolved chains stay separate."""
from django.db import migrations


def backfill(apps, schema_editor):
    Case = apps.get_model('cases', 'Case')
    Collection = apps.get_model('cases', 'ReferenceCollection')
    Link = apps.get_model('cases', 'ReferenceYearLink')
    Review = apps.get_model('cases', 'ReferenceLineageReview')
    alias = schema_editor.connection.alias
    records = list(Case.objects.using(alias).values('id', 'parent_case_id', 'case_kind', 'tw_ref', 'announced_at', 'payload'))
    by_id = {row['id']: row for row in records}
    by_ref = {}
    for row in records:
        payload = row['payload'] if isinstance(row['payload'], dict) else {}
        previous = payload.get('previousTwRefs') if isinstance(payload.get('previousTwRefs'), list) else []
        for value in [row['tw_ref'], *previous]:
            ref = value.strip().casefold() if isinstance(value, str) else ''
            if ref:
                by_ref.setdefault(ref, {})[row['id']] = row

    def ancestry(row):
        visited, years = set(), []
        while row:
            if row['id'] in visited:
                return None, 'cyclic_relationship'
            visited.add(row['id'])
            if row['parent_case_id']:
                row = by_id.get(row['parent_case_id'])
                if not row:
                    return None, 'missing_parent'
                continue
            if row['case_kind'] == 'endorsement':
                return None, 'missing_endorsement_parent'
            years.append(row['id'])
            payload = row['payload'] if isinstance(row['payload'], dict) else {}
            ref = str(payload.get('renewedFromTwRef') or '').strip()
            if not ref:
                if row['case_kind'] == 'renewal' or str(payload.get('newOrRenew') or '').strip().casefold() == 'renew':
                    return None, 'missing_renewal_source'
                return list(reversed(years)), None
            if row['case_kind'] != 'renewal':
                return None, 'unverified_renewal_relationship'
            candidates = list(by_ref.get(ref.casefold(), {}).values())
            if len(candidates) != 1:
                return None, 'missing_renewal_source' if not candidates else 'ambiguous_renewal_source'
            row = candidates[0]
        return None, 'missing_renewal_source'

    grouped, unresolved = {}, []
    for row in records:
        if row['parent_case_id']:
            continue
        years, reason = ancestry(row)
        if reason:
            unresolved.append((row, reason))
        else:
            grouped.setdefault(years[0], set()).update(years)
    for oldest, years in grouped.items():
        origin = by_id[oldest]
        collection = Collection.objects.using(alias).create(is_temporary=not bool(origin['announced_at'] or origin['tw_ref']))
        Link.objects.using(alias).bulk_create([Link(case_id=case_id, collection=collection) for case_id in sorted(years)])
    for row, reason in unresolved:
        collection = Collection.objects.using(alias).create(is_temporary=not bool(row['announced_at'] or row['tw_ref']))
        Link.objects.using(alias).create(case_id=row['id'], collection=collection)
        Review.objects.using(alias).create(case_id=row['id'], reason=reason)


class Migration(migrations.Migration):
    dependencies = [('cases', '0024_reference_lineage_reviews')]
    operations = [migrations.RunPython(backfill, reverse_code=migrations.RunPython.noop, atomic=True)]

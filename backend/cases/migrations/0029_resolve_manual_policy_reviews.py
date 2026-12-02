"""Remove erroneous renewal-source reviews for manually created policies."""
from django.db import migrations
from django.utils import timezone


def resolve_manual_reviews(apps, schema_editor):
    Review = apps.get_model('cases', 'ReferenceLineageReview')
    Review.objects.using(schema_editor.connection.alias).filter(
        case__case_kind='original', case__parent_case_id__isnull=True, resolved_at__isnull=True,
    ).update(resolved_at=timezone.now(), resolved_by='system:manual-policy-not-renewal')


class Migration(migrations.Migration):
    dependencies = [('cases', '0028_reference_staged_timestamp')]
    operations = [migrations.RunPython(resolve_manual_reviews, reverse_code=migrations.RunPython.noop)]

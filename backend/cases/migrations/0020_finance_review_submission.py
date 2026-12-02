from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('cases', '0019_cgl_xol_generated_documents')]

    operations = [
        migrations.AddField(
            model_name='financereconciliationbatch',
            name='submission_id',
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
    ]

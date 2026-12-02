from django.core.management.base import BaseCommand, CommandError
from cases.models import ReferenceUploadBatch
from cases.reference_staging_retention import purge_upload_batch


class Command(BaseCommand):
    help = 'Preview or clean completed/cancelled reference upload staging after the retry window.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        ids = list(ReferenceUploadBatch.objects.order_by('pk').values_list('pk', flat=True))
        totals = {'purged': 0, 'busy': 0, 'failed': 0}
        for batch_id in ids:
            try:
                result = purge_upload_batch(batch_id, apply=options['apply'])
                if result in totals:
                    totals[result] += 1
            except Exception as exc:
                totals['failed'] += 1
                self.stderr.write(f'Batch {batch_id}: cleanup failed ({type(exc).__name__}); will retry.')
        self.stdout.write(f"{'Applied' if options['apply'] else 'Preview'}: {totals}")
        if totals['failed']:
            raise CommandError('Some reference upload staging could not be cleaned up; retry required.')

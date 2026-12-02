"""Preview or apply ten-year reference document retention cleanup."""
from django.core.management.base import BaseCommand

from cases.models import ReferenceDocument
from cases.reference_retention import purge_document


class Command(BaseCommand):
    help = 'Preview reference-document retention cleanup; use --apply with the maintenance DB account to delete.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Actually remove expired files and records.')

    def handle(self, *args, **options):
        totals = {'documents': 0, 'versions': 0, 'failed': 0}
        # Materialize IDs before nested queries: some MySQL drivers cannot issue
        # another statement while an iterator's result set is still open.
        ids = list(ReferenceDocument.objects.order_by('pk').values_list('pk', flat=True))
        for document_id in ids:
            try:
                result = purge_document(document_id, apply=options['apply'])
            except Exception as exc:
                totals['failed'] += 1
                self.stderr.write(f'Document {document_id}: cleanup failed ({type(exc).__name__}); will retry.')
                continue
            totals['documents'] += result['documents']
            totals['versions'] += result['versions']
        mode = 'Applied' if options['apply'] else 'Preview'
        self.stdout.write(f"{mode}: documents={totals['documents']} versions={totals['versions']} failed={totals['failed']}")
        if totals['failed']:
            from django.core.management.base import CommandError
            raise CommandError('Some reference documents could not be cleaned up; retry required.')

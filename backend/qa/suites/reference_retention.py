"""Isolated MySQL maintenance-account retention and retry checks."""
import os
import subprocess
import uuid
from datetime import datetime, timedelta, timezone as utc_timezone
from django.db import connection
from django.utils import timezone
from cases import storage
from cases.models import (Case, ReferenceCollection, ReferenceDocument, ReferenceDocumentVersion,
                          ReferenceUploadBatch, ReferenceUploadItem)
from cases.reference_document_policy import retention_due

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'
checks = []
def check(name, ok, detail=''):
    assert ok, (name, detail)
    checks.append(name)

check('retention leap-day follows Taipei calendar', retention_due(
    datetime(2020, 2, 28, 16, 30, tzinfo=utc_timezone.utc),
    datetime(2030, 2, 27, 16, 30, tzinfo=utc_timezone.utc)))

case = Case.objects.create(case_kind='original', status='draft', created_by='qa', updated_by='qa')
collection = ReferenceCollection.objects.create()
past = timezone.now() - timedelta(days=3700)
active = ReferenceDocument.objects.create(collection=collection, original_case=case, kind='survey', filename='current.pdf', created_by='qa')
storage.put('reference-retention/old.pdf', b'%PDF-old')
storage.put('reference-retention/current.pdf', b'%PDF-current')
old = ReferenceDocumentVersion.objects.create(document=active, number=1, filename='old.pdf', content_type='application/pdf',
    byte_size=8, sha256='a' * 64, storage_key='reference-retention/old.pdf', uploaded_by='qa', superseded_at=past)
current = ReferenceDocumentVersion.objects.create(document=active, number=2, filename='current.pdf', content_type='application/pdf',
    byte_size=12, sha256='b' * 64, storage_key='reference-retention/current.pdf', uploaded_by='qa')
deleted = ReferenceDocument.objects.create(collection=collection, original_case=case, kind='survey', filename='deleted.pdf',
    created_by='qa', deleted_at=past, deleted_by='qa', delete_reason='expired')
storage.put('reference-retention/deleted.pdf', b'%PDF-deleted')
ReferenceDocumentVersion.objects.create(document=deleted, number=1, filename='deleted.pdf', content_type='application/pdf',
    byte_size=12, sha256='c' * 64, storage_key='reference-retention/deleted.pdf', uploaded_by='qa')
failed = ReferenceDocument.objects.create(collection=collection, original_case=case, kind='survey', filename='failure.pdf',
    created_by='qa', deleted_at=past, deleted_by='qa', delete_reason='expired')
bad_version = ReferenceDocumentVersion.objects.create(document=failed, number=1, filename='failure.pdf', content_type='application/pdf',
    byte_size=1, sha256='d' * 64, storage_key='../outside-root.pdf', uploaded_by='qa')

environment = dict(os.environ, MYSQL_USER='ri_app', MYSQL_PASSWORD_FILE='/run/secrets/mysql_app_password')
def run(*args):
    return subprocess.run(['python', 'manage.py', 'purge_reference_documents', *args], env=environment,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=90)

preview = run()
check('preview does not delete files', preview.returncode == 0 and storage.exists('reference-retention/old.pdf'))
first = run('--apply')
old.refresh_from_db(); failed.refresh_from_db()
check('expired old version keeps metadata', old.storage_key is None and old.purged_at is not None)
check('current version remains accessible', storage.exists(current.storage_key))
check('expired deleted document is removed', not ReferenceDocument.objects.filter(pk=deleted.pk).exists())
check('failed file deletion keeps document and purge marker', first.returncode != 0 and failed.purge_started_at is not None)
storage.put('reference-retention/retry.pdf', b'%PDF-retry')
bad_version.storage_key = 'reference-retention/retry.pdf'; bad_version.save(update_fields=['storage_key'])
second = run('--apply')
check('retry completes after storage issue fixed', second.returncode == 0 and not ReferenceDocument.objects.filter(pk=failed.pk).exists(), second.stderr[-400:])
batch = ReferenceUploadBatch.objects.create(collection=collection, source_case=case, actor='qa', client_key=uuid.uuid4(), manifest_hash='a' * 64)
ReferenceUploadBatch.objects.filter(pk=batch.pk).update(created_at=timezone.now() - timedelta(days=100))
storage.put('reference-retention/staged.pdf', b'%PDF-staged')
ReferenceUploadItem.objects.create(batch=batch, position=0, filename='staged.pdf', kind='survey', status='valid',
                                   storage_key='reference-retention/staged.pdf')
staging = subprocess.run(['python', 'manage.py', 'purge_reference_staging', '--apply'], env=environment,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=90)
check('unfinished uploaded files remain resumable after 100 days', staging.returncode == 0 and
      ReferenceUploadBatch.objects.filter(pk=batch.pk).exists() and storage.exists('reference-retention/staged.pdf'))
print(f'{len(checks)} reference retention checks passed')

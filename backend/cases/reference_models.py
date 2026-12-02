"""Persistence for reference documents and independent workspace leases.

These tables are separate from placement evidence and the paused audit log.
An association is attached to a policy-year root, not an endorsement.
"""
import uuid

from django.db import models
from django.db.models import Q


class ReferenceCollection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # A new original's collection is temporary until its first Announce.
    is_temporary = models.BooleanField(default=True)

    class Meta:
        db_table = 'ri_reference_collections'


class ReferenceYearLink(models.Model):
    case = models.OneToOneField('cases.Case', on_delete=models.PROTECT, related_name='reference_year_link')
    collection = models.ForeignKey(ReferenceCollection, on_delete=models.PROTECT, related_name='years')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'ri_reference_year_links'


class ReferenceLineageReview(models.Model):
    case = models.OneToOneField('cases.Case', on_delete=models.PROTECT, related_name='reference_lineage_review')
    reason = models.CharField(max_length=80)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = 'ri_reference_lineage_reviews'


class ReferenceDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    collection = models.ForeignKey(ReferenceCollection, on_delete=models.PROTECT, related_name='documents')
    original_case = models.ForeignKey('cases.Case', on_delete=models.PROTECT, related_name='+')
    kind = models.CharField(max_length=16, choices=[('survey', 'Survey Report'), ('other', 'Other')])
    other_kind = models.CharField(max_length=180, blank=True)
    filename = models.CharField(max_length=180)
    created_by = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.CharField(max_length=120, blank=True)
    delete_reason = models.TextField(blank=True)
    purge_started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ri_reference_documents'
        indexes = [models.Index(fields=['collection', 'deleted_at'], name='ri_refdoc_active_idx')]
        constraints = [models.CheckConstraint(
            condition=(Q(kind='survey', other_kind='') | (Q(kind='other') & ~Q(other_kind=''))),
            name='ri_refdoc_kind_valid')]


class ReferenceDocumentVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(ReferenceDocument, on_delete=models.CASCADE, related_name='versions')
    number = models.PositiveIntegerField()
    filename = models.CharField(max_length=180)
    content_type = models.CharField(max_length=120)
    byte_size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=300, null=True, blank=True)
    description = models.CharField(max_length=500, blank=True)
    uploaded_by = models.CharField(max_length=120)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    request_key = models.UUIDField(null=True, blank=True)
    superseded_at = models.DateTimeField(null=True, blank=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ri_reference_document_versions'
        constraints = [
            models.UniqueConstraint(fields=['document', 'number'], name='ri_refdoc_version_unique'),
            models.UniqueConstraint(fields=['document', 'request_key'], name='ri_refdoc_request_unique'),
        ]


class ReferenceDocumentEvent(models.Model):
    document = models.ForeignKey(ReferenceDocument, on_delete=models.CASCADE, related_name='events')
    action = models.CharField(max_length=24)
    actor = models.CharField(max_length=120)
    at = models.DateTimeField(auto_now_add=True)
    details = models.JSONField(default=dict)

    class Meta:
        db_table = 'ri_reference_document_events'
        indexes = [models.Index(fields=['document', 'at'], name='ri_refdoc_event_idx')]


class ReferenceUploadBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    collection = models.ForeignKey(ReferenceCollection, on_delete=models.PROTECT, related_name='upload_batches')
    source_case = models.ForeignKey('cases.Case', on_delete=models.PROTECT, related_name='+')
    actor = models.CharField(max_length=120)
    client_key = models.UUIDField()
    manifest_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=16, default='pending')
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ri_reference_upload_batches'
        constraints = [models.UniqueConstraint(fields=['collection', 'actor', 'client_key'], name='ri_ref_batch_idempotency')]


class ReferenceUploadItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(ReferenceUploadBatch, on_delete=models.CASCADE, related_name='items')
    position = models.PositiveIntegerField()
    filename = models.CharField(max_length=180)
    kind = models.CharField(max_length=16)
    other_kind = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=16, default='pending')
    error = models.CharField(max_length=240, blank=True)
    content_type = models.CharField(max_length=120, blank=True)
    byte_size = models.PositiveIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    storage_key = models.CharField(max_length=300, blank=True)
    staged_at = models.DateTimeField(null=True, blank=True)
    document = models.ForeignKey(ReferenceDocument, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'ri_reference_upload_items'
        constraints = [models.UniqueConstraint(fields=['batch', 'position'], name='ri_ref_batch_item_position')]


class ReferenceMissingFile(models.Model):
    collection = models.ForeignKey(ReferenceCollection, on_delete=models.PROTECT, related_name='missing_files')
    document = models.ForeignKey(ReferenceDocument, on_delete=models.SET_NULL, null=True, blank=True)
    version = models.ForeignKey(ReferenceDocumentVersion, on_delete=models.SET_NULL, null=True, blank=True)
    details = models.JSONField(default=dict)
    detected_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = 'ri_reference_missing_files'


class CaseWorkspaceLease(models.Model):
    case = models.OneToOneField('cases.Case', on_delete=models.CASCADE, primary_key=True, related_name='workspace_lease')
    token_hash = models.CharField(max_length=64)
    holder_id = models.CharField(max_length=120)
    holder_name = models.CharField(max_length=240)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = 'ri_case_workspace_leases'


class ReferenceCollectionLease(models.Model):
    collection = models.OneToOneField(ReferenceCollection, on_delete=models.CASCADE, primary_key=True, related_name='lease')
    token_hash = models.CharField(max_length=64)
    holder_id = models.CharField(max_length=120)
    holder_name = models.CharField(max_length=240)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = 'ri_reference_collection_leases'

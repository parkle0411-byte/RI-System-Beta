import uuid

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

CASE_KIND_CHOICES = [
    ("original", "Original"),
    ("endorsement", "Endorsement"),
    ("renewal", "Renewal"),
]

CASE_STATUS_CHOICES = [
    ("draft", "Draft"),
    ("posted", "Posted"),
    ("closed", "Closed"),
    ("reversed", "Reversed"),
    ("archived", "Archived"),
]

REINSURANCE_STRUCTURE_CHOICES = [
    ("FACULTATIVE", "Facultative"),
    ("QS", "Quota Share"),
    ("XOL", "Excess of Loss"),
    ("OVERSEA", "Oversea Business"),
    ("FACILITY", "Facility"),
]

DOCUMENT_KIND_CHOICES = [
    ("offer", "Offer"),
    ("signed", "Signed"),
    ("confirmation", "Confirmation"),
    ("broker_credit", "RI Broker Credit Note"),
    ("broker_debit", "RI Broker Debit Note"),
    ("generated_cover", "Generated Cover Note"),
    ("generated_debit", "Generated Debit Note"),
    ("generated_credit", "Generated Credit Note"),
    ("generated_endorsement", "Generated Endorsement"),
    ("facility_attachment", "Facility attachment"),
]

# 單檔上限：VM 10 MB（2026-09-25 你的決定；Alpha 是 5 MB）。改這裡要一併產生 migration（資料表有 CHECK 約束）。
MAX_DOCUMENT_BYTES = 30 * 1024 * 1024


class PlacingSlipVersion(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    case = models.ForeignKey('Case', on_delete=models.CASCADE, related_name='placing_slip_versions')
    version = models.PositiveIntegerField()
    source = models.CharField(max_length=12, choices=[('generated', 'Generated'), ('uploaded', 'Uploaded')])
    filename = models.CharField(max_length=180)
    content_type = models.CharField(max_length=120)
    byte_size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=300)
    description = models.CharField(max_length=500)
    case_version = models.PositiveIntegerField()
    signature = models.CharField(max_length=64)
    snapshot = models.JSONField(default=dict)
    uploaded_by = models.CharField(max_length=120)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ri_placing_slip_versions'
        constraints = [models.UniqueConstraint(fields=['case', 'version'], name='placing_case_version_unique')]


class Case(models.Model):
    """
    對應 Hatchable Alpha 的 ri_cases 表。

    業務欄位大多存在 payload（JSON）；主檔以 FK + snapshot 名稱欄位並存，
    讓主檔日後改名時舊案件仍保留當時的名稱。
    """

    case_uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    legacy_case_id = models.BigIntegerField(null=True, blank=True, unique=True)
    parent_case = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="child_cases",
    )
    tw_ref = models.CharField(max_length=192, null=True, blank=True, unique=True)
    case_kind = models.CharField(
        max_length=20, choices=CASE_KIND_CHOICES, default="original"
    )
    status = models.CharField(max_length=20, choices=CASE_STATUS_CHOICES, default="draft")
    reinsurance_structure = models.CharField(
        max_length=20, choices=REINSURANCE_STRUCTURE_CHOICES, null=True, blank=True
    )

    class_master = models.ForeignKey(
        "masterdata.MasterRecord",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    class_code_snapshot = models.CharField(max_length=80, null=True, blank=True)
    class_name_snapshot = models.CharField(max_length=240, null=True, blank=True)
    reinsured_master = models.ForeignKey(
        "masterdata.MasterRecord",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    reinsured_name_snapshot = models.CharField(max_length=240, null=True, blank=True)
    insured_master = models.ForeignKey(
        "masterdata.MasterRecord", null=True, blank=True, on_delete=models.PROTECT,
        related_name="insured_cases", limit_choices_to={"entity_type": "insured"},
    )
    ae_master = models.ForeignKey(
        "masterdata.MasterRecord",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    ae_name_snapshot = models.CharField(max_length=240, null=True, blank=True)
    ae_personnel = models.ForeignKey(
        "personnel.Personnel", null=True, blank=True, on_delete=models.PROTECT,
        related_name="+",
    )
    owner_personnel = models.ForeignKey(
        "personnel.Personnel",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    currency = models.CharField(max_length=3, null=True, blank=True)
    effective_date = models.DateField(null=True, blank=True)
    expiration_date = models.DateField(null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    row_version = models.BigIntegerField(default=1)

    is_archived = models.BooleanField(default=False)
    archived_by = models.CharField(max_length=120, null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    recycled_by = models.CharField(max_length=120, null=True, blank=True)
    recycled_at = models.DateTimeField(null=True, blank=True)

    announced_by = models.CharField(max_length=120, null=True, blank=True)
    announced_at = models.DateTimeField(null=True, blank=True)

    # TODO: VM 尚未接上登入系統，created_by / updated_by 先由 view 端填入固定值
    # （對應 Alpha 的 actor.id），登入機制完成後改為實際使用者。
    created_by = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.CharField(max_length=120)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ri_cases"
        constraints = [
            models.CheckConstraint(
                condition=Q(case_kind__in=[c for c, _ in CASE_KIND_CHOICES]),
                name="ri_cases_case_kind_check",
            ),
            models.CheckConstraint(
                condition=Q(status__in=[c for c, _ in CASE_STATUS_CHOICES]),
                name="ri_cases_status_check",
            ),
            models.CheckConstraint(
                condition=(
                    Q(reinsurance_structure__isnull=True)
                    | Q(reinsurance_structure__in=[c for c, _ in REINSURANCE_STRUCTURE_CHOICES])
                ),
                name="ri_cases_reinsurance_structure_check",
            ),
            models.CheckConstraint(
                condition=Q(row_version__gt=0),
                name="ri_cases_row_version_check",
            ),
            models.CheckConstraint(
                condition=(
                    Q(effective_date__isnull=True)
                    | Q(expiration_date__isnull=True)
                    | Q(expiration_date__gte=F("effective_date"))
                ),
                name="ri_cases_policy_period_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(is_archived=False, archived_at__isnull=True, archived_by__isnull=True)
                    | Q(is_archived=True, archived_at__isnull=False, archived_by__isnull=False)
                ),
                name="ri_cases_archive_consistent",
            ),
            models.CheckConstraint(
                condition=Q(recycled_at__isnull=True) | Q(status="draft"),
                name="ri_cases_recycle_draft_only",
            ),
        ]
        indexes = [
            models.Index(fields=["owner_personnel"], name="ri_cases_owner_idx"),
        ]

    def __str__(self):
        return self.tw_ref or f"case:{self.pk}"


class CaseDocument(models.Model):
    """
    對應 Alpha 的 ri_case_documents 表（metadata）。
    檔案本體放在 Docker volume（settings.CASE_DOCUMENT_ROOT），路徑即 storage_key，見 cases/storage.py。
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        Case, on_delete=models.PROTECT, related_name="documents"
    )
    kind = models.CharField(max_length=32, choices=DOCUMENT_KIND_CHOICES)
    reinsurers = models.JSONField(default=list, blank=True)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=255)
    byte_size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    generation_signature = models.CharField(max_length=64, blank=True, default='')
    storage_key = models.CharField(max_length=255, unique=True)
    is_selected = models.BooleanField(default=True)
    uploaded_by = models.CharField(max_length=120)
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "ri_case_documents"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=[c for c, _ in DOCUMENT_KIND_CHOICES]),
                name="ri_case_documents_kind_check",
            ),
            models.CheckConstraint(
                condition=Q(byte_size__gt=0, byte_size__lte=MAX_DOCUMENT_BYTES),
                name="ri_case_documents_byte_size_check",
            ),
        ]
        indexes = [
            models.Index(
                fields=["case", "uploaded_at", "id"], name="ri_case_documents_case_id_idx"
            ),
        ]

    def __str__(self):
        return f"{self.kind}:{self.filename}"


class FacilityDeclaration(models.Model):
    """Separate declaration snapshots; closing history is never overwritten."""
    declaration_uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    facility = models.ForeignKey(Case, on_delete=models.PROTECT, related_name='facility_declarations')
    statement_no = models.CharField(max_length=160)
    period_from = models.DateField()
    period_to = models.DateField()
    status = models.CharField(max_length=16, choices=[('draft', 'Draft'), ('posted', 'Announced')], default='draft')
    payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    row_version = models.PositiveBigIntegerField(default=1)
    created_by = models.CharField(max_length=120)
    updated_by = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    announced_at = models.DateTimeField(null=True, blank=True)
    announced_by = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = 'ri_facility_declarations'
        constraints = [
            models.UniqueConstraint(fields=['facility', 'statement_no'], name='facility_statement_unique'),
            models.CheckConstraint(condition=Q(period_to__gte=F('period_from')), name='facility_declaration_period_valid'),
            models.CheckConstraint(condition=Q(row_version__gt=0), name='facility_declaration_version_valid'),
            models.CheckConstraint(condition=Q(status__in=['draft', 'posted']), name='facility_declaration_status_valid'),
        ]
        indexes = [models.Index(fields=['facility', 'period_from', 'period_to'], name='facility_declaration_dates_idx')]


class FacilityDeclarationDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    declaration = models.ForeignKey(FacilityDeclaration, on_delete=models.PROTECT, related_name='documents')
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=255)
    byte_size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=255, unique=True)
    uploaded_by = models.CharField(max_length=120)
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'ri_facility_declaration_documents'
        constraints = [models.CheckConstraint(condition=Q(byte_size__gt=0, byte_size__lte=MAX_DOCUMENT_BYTES), name='facility_decl_document_size')]


class ReferenceSequence(models.Model):
    """對應 Alpha 的 ri_reference_sequences：Announce 時產生 TW Reference 的流水號。"""

    prefix = models.CharField(max_length=192, primary_key=True)
    last_value = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ri_reference_sequences"
        constraints = [
            models.CheckConstraint(
                condition=Q(last_value__gt=0),
                name="ri_reference_sequences_last_value_check",
            ),
        ]

    def __str__(self):
        return f"{self.prefix}:{self.last_value}"


RECYCLE_RETENTION_YEARS = 5


class DraftRecycleBin(models.Model):
    """
    對應 Alpha 的 ri_draft_recycle_bin（0005、0019、0032）：被丟進回收桶的 Draft。

    - 案件本身不刪除，只標記 recycled_at；這裡保存丟棄當下的完整案件內容（case_snapshot）與還原期限。
    - 永久刪除一律禁止：permanently_deleted_* 欄位保留（與 Alpha 相同），但 CHECK 約束讓它們永遠只能是 NULL；
      網站使用的 ri_runtime 對這張表也沒有 DELETE 權限。
    """

    original_case = models.ForeignKey(
        Case, on_delete=models.PROTECT, related_name="recycle_entries", db_column="original_case_id"
    )
    original_case_version = models.BigIntegerField()
    case_snapshot = models.JSONField(encoder=DjangoJSONEncoder)
    deleted_by = models.CharField(max_length=120)
    deleted_at = models.DateTimeField()
    restore_deadline = models.DateTimeField()
    restored_by = models.CharField(max_length=120, null=True, blank=True)
    restored_at = models.DateTimeField(null=True, blank=True)
    permanently_deleted_by = models.CharField(max_length=120, null=True, blank=True)
    permanently_deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ri_draft_recycle_bin"
        constraints = [
            models.CheckConstraint(condition=Q(original_case_version__gt=0),
                                   name="ri_draft_recycle_bin_version_check"),
            models.CheckConstraint(
                condition=Q(restored_at__isnull=True, restored_by__isnull=True)
                | Q(restored_at__isnull=False, restored_by__isnull=False),
                name="ri_draft_recycle_bin_restore_actor",
            ),
            models.CheckConstraint(
                condition=Q(permanently_deleted_by__isnull=True, permanently_deleted_at__isnull=True),
                name="ri_draft_recycle_bin_no_permanent_delete",
            ),
        ]
        indexes = [models.Index(fields=["-deleted_at"], name="ri_draft_recycle_bin_pending")]

    def __str__(self):
        return f"recycle:{self.pk} case:{self.original_case_id}"


class FinanceReconciliationBatch(models.Model):
    """Finance checked these accounts; no assertion of counterparty agreement."""
    id = models.UUIDField(primary_key=True, editable=False)
    submission_id = models.UUIDField(null=True, blank=True, editable=False)
    status = models.CharField(max_length=12, default='active')
    review_date = models.DateField()
    currency = models.CharField(max_length=3)
    party_name = models.CharField(max_length=500)
    reference = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=1000, blank=True)
    members = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=120)
    created_by_name = models.CharField(max_length=240)
    cancelled_at = models.DateTimeField(null=True)
    cancelled_by = models.CharField(max_length=120, blank=True)
    cancelled_by_name = models.CharField(max_length=240, blank=True)
    cancel_reason = models.CharField(max_length=1000, blank=True)
    # 2026-11-19: single-account cancellations inside a still-active review event
    # ({caseUid, txNo, cancelledAt, cancelledBy, cancelledByName, reason}); members stay as originally reviewed.
    cancelled_members = models.JSONField(default=list)

    class Meta:
        db_table = 'ri_finance_reconciliation_batches'
        constraints = [models.CheckConstraint(condition=Q(status__in=['active', 'cancelled']), name='finance_review_status_valid')]


# Register the reference-document models under the cases application.
from .reference_models import (  # noqa: E402,F401
    CaseWorkspaceLease, ReferenceCollection, ReferenceCollectionLease,
    ReferenceDocument, ReferenceDocumentEvent, ReferenceDocumentVersion,
    ReferenceLineageReview, ReferenceMissingFile, ReferenceUploadBatch, ReferenceUploadItem, ReferenceYearLink,
)

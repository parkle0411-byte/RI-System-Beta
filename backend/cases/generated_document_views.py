"""Store generated QS Word versions without changing placement evidence."""
import hashlib
import json
import uuid

from django.db import transaction
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record_audit, request_id_from
from ri_system.authz import NoStoreMixin, RIPermission, actor_from

from . import documents as docs, storage
from .document_generation_views import _check_case
from .document_views import _delete_quietly, _error, file_row
from .models import MAX_DOCUMENT_BYTES, Case, CaseDocument
from .qs_documents import GENERATED_KINDS, storage_scope

COMMON_FIELDS = ('currency','reinsured','reinsuredAddress','originalInsured','type','policyFrom','policyTo','policyFromTime','policyToTime','ae','aePersonnelId','aeEmail','twRef','parentTwRef','endorsementSeq')
COVER_FIELDS = COMMON_FIELDS + tuple('interest situations coverages coveragesOther coveragesOtherItems cglXol cglInformation limitOfLiability propertyXolExcess propertyXolRules originalExclusions originalConditions reinsuredRetention expressWarranties conditionsPrecedent subjectivities notices coReinsuranceWarranty specialAgreement clauseDetails manualClauses originalPremium riCommPct taxPct paymentTermsDays installmentEnabled performanceInstallments reinsurers cglAnnual lossRecord lossRecordYears lossAdvisedDate claimLossSnapshots'.split())
NOTE_FIELDS = COMMON_FIELDS + tuple('originalPremium riCommPct taxPct paymentTermsDays installmentEnabled performanceInstallments reinsurers endoEffectiveDate premiumRounding'.split())
ENDO_FIELDS = COMMON_FIELDS + ('endoEffectiveDate','endoTypes','endoText')

def document_signature(case, kind):
    payload = case.payload or {}
    def sort_amount(value):
        try: return float(value or 0)
        except (TypeError,ValueError,OverflowError): return 0.0
    fields = COVER_FIELDS if kind == 'cover' else ENDO_FIELDS if kind == 'endorsement' else NOTE_FIELDS
    data = {key: payload.get(key) for key in fields}
    if 'reinsurers' in data:
        keys = ('name','sharePct') if kind == 'cover' else ('sharePct','premium','riCommPct','taxPct')
        data['reinsurers'] = [{k:r.get(k) for k in keys} for r in (data['reinsurers'] or []) if isinstance(r,dict)]
        if kind == 'cover':
            data['reinsurers'].sort(key=lambda r:(-sort_amount(r.get('sharePct')),str(r.get('name') or '').casefold()))
    if 'performanceInstallments' in data:
        keys = ('paymentBaseDate',) if kind == 'cover' else ('paymentBaseDate','premium','ratio')
        data['performanceInstallments'] = [{k:r.get(k) for k in keys} for r in (data['performanceInstallments'] or []) if isinstance(r,dict)] if data.get('installmentEnabled') else []
    if kind == 'cover' and isinstance(data.get('cglXol'), dict):
        import copy
        data['cglXol'] = copy.deepcopy(data['cglXol'])
        retentions = data['cglXol'].get('retentions') or {}
        data['cglXol']['retentions'] = {k:v for k,v in retentions.items() if isinstance(v,dict) and v.get('active') is True}
        sublimits = data['cglXol'].get('sublimits')
        if isinstance(sublimits,list):
            data['cglXol']['sublimits'] = sorted(sublimits,key=lambda r:-sort_amount(r.get('amount')) if isinstance(r,dict) else 0)
        from .sum_insured import all_facility
        if all_facility(payload):
            for key in ('interest','reinsuredRetention','expressWarranties','conditionsPrecedent','coReinsuranceWarranty'):
                data.pop(key,None)
    from .document_generation_views import _ae_email
    data['_aeEmail'] = _ae_email(payload)
    if kind == 'cover':
        import copy
        from .resolve import resolve_clause_titles
        resolved=resolve_clause_titles(copy.deepcopy(payload))
        data['clauseDetails']=resolved.get('clauseDetails')
    if not data.get('reinsuredAddress'):
        from masterdata.models import MasterRecord
        record=MasterRecord.objects.filter(entity_type='reinsured',name__iexact=str(payload.get('reinsured') or '').strip()).first()
        data['reinsuredAddress']=(record.payload or {}).get('address','') if record else ''
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,default=str,separators=(',',':')).encode()).hexdigest()


def generated_state(case):
    """Version history is separate from the manually uploaded evidence list."""
    latest, history = [], []
    for kind in GENERATED_KINDS:
        records = list(CaseDocument.objects.filter(case=case, kind=kind).order_by("uploaded_at", "id"))
        for index, record in enumerate(records):
            generation_kind = kind.removeprefix('generated_')
            row = {**file_row(record), "version": index + 1, "is_latest": index == len(records) - 1,
                   "generation_kind": generation_kind,
                   "stale": bool(record.generation_signature and record.generation_signature != document_signature(case,generation_kind))}
            (latest if row["is_latest"] else history).append(row)
    return {"generatedFiles": latest, "generatedHistory": history}


class GeneratedCaseDocumentView(NoStoreMixin, APIView):
    permission_classes = [RIPermission]
    permission_map = {"POST": "documents.write"}

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        case, kind, error = _check_case(request, body)
        if error is not None:
            return error
        if not storage_scope(case.payload, kind):
            return _error(400, "generated_document_scope", "Automatic Word saving is available for QS Property Cover Note and Debit Note.")
        try:
            file_id = uuid.UUID(str(body.get("generationId", "")))
        except (TypeError, ValueError, AttributeError):
            return _error(400, "generation_id_required", "Generate a new Word document before saving it.")
        if type(body.get("rowVersion")) is not int or body.get("rowVersion") != case.row_version:
            return _error(409, "document_case_changed", "The case changed. Refresh it and generate the Word document again.")
        filename = docs.safe_filename(body.get("filename"))
        if not filename.lower().endswith(".docx"):
            return _error(415, "invalid_file", "Generated files must be Word (.docx) documents.")
        decoded = docs.decode_and_validate(filename, body.get("base64"), MAX_DOCUMENT_BYTES)
        if "error" in decoded:
            return _error(decoded["error"][0], "invalid_file", decoded["error"][1])
        filename = docs.storable_text(filename)
        content = decoded["bytes"]
        digest = hashlib.sha256(content).hexdigest()
        stored_kind = "generated_" + kind
        storage_key = f"case-documents/{case.case_uid}/{file_id}.docx"
        actor = actor_from(request.ri_principal)
        written = False
        try:
            with transaction.atomic():
                locked = Case.objects.select_for_update().get(pk=case.pk)
                from .reference_leases import enforce_case_lease
                enforce_case_lease(request, locked)
                # Recheck access/status/data after taking the same Case lock as uploads.
                case, _, error = _check_case(request, body)
                if error is not None:
                    return error
                if not storage_scope(locked.payload, kind) or body.get("rowVersion") != locked.row_version:
                    return _error(409, "document_case_changed", "The case changed. Refresh it and generate the Word document again.")
                existing = CaseDocument.objects.filter(pk=file_id).first()
                if existing is not None:
                    if existing.case_id != locked.pk or existing.kind != stored_kind or existing.sha256 != digest or existing.filename != filename:
                        return _error(409, "generation_id_conflict", "Generate a new Word document before saving it.")
                    if not storage.exists(existing.storage_key):
                        return _error(409, "generated_content_missing", "The saved document is unavailable. Generate it again or contact the system administrator.")
                    return Response({"ok": True, "file": file_row(existing), **generated_state(locked)})
                # Generated Word and all history are intentionally outside the manual 50-file cap.
                storage.put(storage_key, content)
                written = True
                document = CaseDocument.objects.create(
                    id=file_id, case=locked, kind=stored_kind, reinsurers=[],
                    filename=filename, content_type=decoded["contentType"], byte_size=len(content),
                    sha256=digest, generation_signature=document_signature(locked,kind), storage_key=storage_key, is_selected=False, uploaded_by=actor["id"])
                record_audit(entity_type="case_document", entity_id=locked.case_uid,
                             action="generate_and_store_document", before=None,
                             after={"id": str(document.pk), "kind": kind, "filename": filename,
                                    "sha256": digest, "rowVersion": locked.row_version,
                                    "uploadedAt": document.uploaded_at.isoformat()},
                             actor=actor, request_id=request_id_from(request),
                             metadata={"kind": kind, "format": "docx", "source": "generated_qs_word"})
        except BaseException:
            if written:
                _delete_quietly(storage_key)
            raise
        return Response({"ok": True, "file": file_row(document), **generated_state(locked)}, status=201)

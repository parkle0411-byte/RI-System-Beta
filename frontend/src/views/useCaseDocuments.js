import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiFetch } from '../api'
import { overseaEnabled } from '../alpha/oversea'
import { propertyScope } from '../alpha/propertyOriginal'
import { isStp } from '../alpha/stp'

const MAX_DOCUMENT_BYTES = 30 * 1024 * 1024
const STANDARD_DOCUMENT_BYTES = 10 * 1024 * 1024

const emptyCoverage = () => ({ offer: false, required: [], covered: [], missing: [], ready: false, selected: [] })
const emptyReminder = () => ({ complete: false, missing: [], eligibleStatus: false, daysSinceEffective: null, firstReminderOn: '', due: false, today: '', cadenceDays: 7, outboundEnabled: false })

export function useCaseDocuments({ selectedCase, selectedPayload, draft, can, onEvidenceChanged }) {
  const documentsLoading = ref(false)
  const documentsSaving = ref(false)
  const caseDocuments = ref([])
  const generatedWordFiles = ref([])
  const generatedWordHistory = ref([])
  const documentCoverage = ref(emptyCoverage())
  const signedSlipReminder = ref(emptyReminder())
  const documentForm = reactive({ kind: 'offer', reinsurers: [], file: null })
  const documentFileList = ref([])

  function resetCaseDocuments({ resetReminder = false } = {}) {
    caseDocuments.value = []
    documentCoverage.value = emptyCoverage()
    if (resetReminder) signedSlipReminder.value = emptyReminder()
    resetDocumentForm()
  }

  function documentKindLabel(kind) {
    return { facility_attachment: 'Facility attachment', broker_credit: 'RI Broker Credit Note', broker_debit: 'RI Broker Debit Note', offer: selectedPayload.value.parentTwRef ? 'Endorsement' : 'Offer Slip', signed: 'Reinsurer Signed Slip', confirmation: 'Reinsurer Confirmation E-mail' }[kind] || kind
  }
  function resetDocumentForm() {
    documentForm.kind = selectedPayload.value.reinsuranceStructure === 'FACILITY' ? 'facility_attachment' : overseaEnabled(selectedPayload.value) ? 'broker_credit' : 'offer'
    documentForm.reinsurers = []
    documentForm.file = null
    documentFileList.value = []
  }
  function onDocumentKindChange() { documentForm.reinsurers = [] }
  function onDocumentFileChange(uploadFile) { documentForm.file = uploadFile?.raw || null; documentFileList.value = uploadFile ? [uploadFile] : [] }
  function onDocumentFileRemove() { documentForm.file = null; documentFileList.value = [] }

  async function documentRequest(path, options = {}) {
    const response = await apiFetch(path, options)
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new Error(body.message || body.error || `Document request failed (HTTP ${response.status}).`)
    }
    return response
  }

  async function loadCaseDocuments() {
    if (!selectedCase.value?.caseUid || !can('documents.read')) return
    documentsLoading.value = true
    try {
      const caseUid = selectedCase.value.caseUid
      const response = await documentRequest('/api/case-documents?caseUid=' + encodeURIComponent(caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (selectedCase.value?.caseUid !== caseUid) return
      caseDocuments.value = Array.isArray(body.files) ? body.files : []
      if (overseaEnabled(selectedPayload.value) && (!['broker_credit','broker_debit'].includes(documentForm.kind) || !selectedPayload.value.parentTwRef && documentForm.kind === 'broker_debit')) documentForm.kind = 'broker_credit'
      generatedWordFiles.value = Array.isArray(body.generatedFiles) ? body.generatedFiles : []
      generatedWordHistory.value = Array.isArray(body.generatedHistory) ? body.generatedHistory : []
      documentCoverage.value = body.coverage || documentCoverage.value
      signedSlipReminder.value = body.signedSlipReminder || signedSlipReminder.value
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally { documentsLoading.value = false }
  }

  function fileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '')
      reader.onerror = () => reject(new Error('The selected file could not be read.'))
      reader.readAsDataURL(file)
    })
  }

  async function uploadCaseDocument() {
    const file = documentForm.file
    if (!file) return ElMessage.error('Select a document to upload.')
    const payload = selectedPayload.value
    const largeDocument = payload.reinsuranceStructure === 'FACILITY' || propertyScope(payload) || propertyScope(draft)
      || (isStp(payload) && !payload.parentTwRef) || (isStp(draft) && !draft.parentTwRef)
    if (!file.size || file.size > (largeDocument ? MAX_DOCUMENT_BYTES : STANDARD_DOCUMENT_BYTES)) return ElMessage.error(overseaEnabled(selectedPayload.value) ? 'Each document must be nonempty and no larger than 10 MB.' : 'Each document must be nonempty and no larger than 30 MB.')
    if (!['offer','broker_credit','broker_debit','facility_attachment'].includes(documentForm.kind) && !documentForm.reinsurers.length) return ElMessage.error('Select the reinsurer(s) covered by this evidence.')
    documentsSaving.value = true
    try {
      const base64 = await fileAsBase64(file)
      const response = await documentRequest('/api/case-documents', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ caseUid: selectedCase.value.caseUid, kind: documentForm.kind, reinsurers: documentForm.reinsurers, filename: file.name, base64 })
      })
      const body = await response.json()
      caseDocuments.value.push(body.file)
      documentCoverage.value = body.coverage
      onEvidenceChanged()
      signedSlipReminder.value = body.signedSlipReminder || signedSlipReminder.value
      resetDocumentForm()
      ElMessage.success('Placement document uploaded and selected.')
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally { documentsSaving.value = false }
  }

  async function toggleDocumentSelection(row, selected) {
    const previous = !selected
    documentsSaving.value = true
    try {
      const response = await documentRequest('/api/case-documents', {
        method: 'PUT', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ caseUid: selectedCase.value.caseUid, fileId: row.id, selected })
      })
      const body = await response.json()
      documentCoverage.value = body.coverage
      row.is_selected = selected
      onEvidenceChanged()
    } catch (err) {
      row.is_selected = previous
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally { documentsSaving.value = false }
  }

  async function downloadCaseDocument(row) {
    try {
      const response = await documentRequest('/api/case-documents?caseUid=' + encodeURIComponent(selectedCase.value.caseUid) + '&fileId=' + encodeURIComponent(row.id))
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url; anchor.download = row.filename; document.body.appendChild(anchor); anchor.click(); anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) { ElMessage.error(err instanceof Error ? err.message : String(err)) }
  }

  async function deleteCaseDocument(row) {
    try {
      await ElMessageBox.confirm(`Delete “${row.filename}” permanently?`, 'Delete placement document', { type: 'warning', confirmButtonText: 'Delete', cancelButtonText: 'Cancel' })
    } catch (_) { return }
    documentsSaving.value = true
    try {
      const response = await documentRequest('/api/case-documents?caseUid=' + encodeURIComponent(selectedCase.value.caseUid) + '&fileId=' + encodeURIComponent(row.id), { method: 'DELETE', headers: { Accept: 'application/json' } })
      const body = await response.json()
      caseDocuments.value = caseDocuments.value.filter((file) => file.id !== row.id)
      documentCoverage.value = body.coverage
      onEvidenceChanged()
      signedSlipReminder.value = body.signedSlipReminder || signedSlipReminder.value
      ElMessage.success('Placement document deleted.')
    } catch (err) { ElMessage.error(err instanceof Error ? err.message : String(err)) }
    finally { documentsSaving.value = false }
  }

  return {
    documentsLoading, documentsSaving, caseDocuments, generatedWordFiles, generatedWordHistory,
    documentCoverage, signedSlipReminder, documentForm, documentFileList, documentKindLabel,
    resetCaseDocuments, onDocumentKindChange, onDocumentFileChange, onDocumentFileRemove,
    loadCaseDocuments, uploadCaseDocument, toggleDocumentSelection, downloadCaseDocument, deleteCaseDocument,
  }
}

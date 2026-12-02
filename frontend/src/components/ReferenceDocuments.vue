<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiFetch } from '../api'
import { newPageToken } from '../alpha/workspaceLeases'
import LineageReview from './LineageReview.vue'

const props = defineProps({ caseUid: { type: String, required: true }, canManage: Boolean, lease: { type: Object, required: true }, evidence: { type: Array, default: () => [] } })
const emit = defineEmits(['acquire', 'evidenceChanged'])
const rows = ref([]), deleted = ref([]), missing = ref([]), pending = ref([]), busy = ref(false), showDeleted = ref(false)
const queue = ref([]), batchId = ref(''), requestId = ref(''), history = ref(null), historyVisible = ref(false), historyEvents = ref([])
const pendingReplacements = new Map()
let loadEpoch = 0
const writable = computed(() => props.canManage && !!props.lease.referenceToken)
const formatTime = value => value ? new Date(value).toLocaleString('en-GB', { timeZone: 'Asia/Taipei' }) : '—'
const errorLabel = value => ({ duplicate_in_batch: 'Another selected file has the same name.', duplicate_filename: 'A reference document with this name already exists.',
  collection_limit_exceeded: 'The shared list is full. Exclude files and retry.', invalid_filename: 'The filename is invalid.',
  invalid_document_type: 'Choose a document type and enter the Other description.', staged_file_missing: 'The uploaded file is missing; select it again.',
  excluded_by_user: 'Excluded.' }[value] || value)
const query = action => `/api/reference-documents?caseUid=${encodeURIComponent(props.caseUid)}&action=${action}`
async function call(url, options) {
  const response = await apiFetch(url, options)
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.message || `HTTP ${response.status}`) }
  return response
}
async function send(action, data = {}) {
  const response = await call('/api/reference-documents', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ caseUid: props.caseUid, action, ...data }) })
  return response.json()
}
async function load(silent = false) {
  const epoch = ++loadEpoch, uid = props.caseUid
  try {
    const requests = [call(query('list')).then(response => response.json()), call(query('missing')).then(response => response.json()),
      props.canManage ? call(query('pending')).then(response => response.json()) : Promise.resolve({ batches: [] }),
      props.canManage && showDeleted.value ? call(query('deleted')).then(response => response.json()) : Promise.resolve({ documents: [] })]
    const [activeData, missingData, pendingData, deletedData] = await Promise.all(requests)
    if (epoch !== loadEpoch || uid !== props.caseUid) return
    rows.value = activeData.documents || []
    missing.value = missingData.missing || []
    pending.value = pendingData.batches || []
    deleted.value = deletedData.documents || []
  } catch (error) { if (!silent) ElMessage.error(error.message) }
}
watch(() => props.caseUid, () => { queue.value = []; batchId.value = ''; requestId.value = ''; void load() }, { immediate: true })
watch(() => props.lease.referenceToken, () => { void load() })
watch(showDeleted, () => { void load() })
let refreshTimer
function refreshVisible() { if (document.visibilityState === 'visible' && !busy.value) void load(true) }
onMounted(() => { refreshTimer = window.setInterval(refreshVisible, 5000); document.addEventListener('visibilitychange', refreshVisible) })
onBeforeUnmount(() => { window.clearInterval(refreshTimer); document.removeEventListener('visibilitychange', refreshVisible) })
function selected(event) {
  if (batchId.value) return
  queue.value.push(...Array.from(event.target.files || [], file => ({ file, filename: file.name, kind: 'survey', otherKind: '', excluded: false, status: 'pending', error: '' })))
  event.target.value = ''
}
function base64(file) {
  return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = () => reject(new Error('Unable to read the selected file.')); reader.readAsDataURL(file) })
}
async function upload() {
  if (!writable.value || !queue.value.length) return
  busy.value = true
  try {
    if (!batchId.value) {
      queue.value = queue.value.filter(item => !item.excluded)
      if (!queue.value.length) return
      requestId.value ||= newPageToken()
      const result = await send('begin', { requestId: requestId.value, files: queue.value.map(item => ({ filename: item.filename, kind: item.kind, otherKind: item.otherKind })) })
      batchId.value = result.batchId
      result.items.forEach((item, i) => { queue.value[i].id = item.id; queue.value[i].status = item.status; queue.value[i].error = item.error })
    }
    for (const item of queue.value) {
      if (item.excluded && item.status !== 'skipped') {
        const result = await send('skip', { batchId: batchId.value, itemId: item.id }); item.status = result.status; item.error = result.error
      } else if (!item.excluded && item.status === 'pending') {
        if (!item.file) throw new Error(`Reselect ${item.filename} to continue this upload.`)
        const result = await send('stage', { batchId: batchId.value, itemId: item.id, base64: await base64(item.file) })
        item.status = result.status; item.error = result.error
      }
    }
    const result = await send('commit', { batchId: batchId.value })
    result.items.forEach((item, i) => { queue.value[i].error = item.error || ''; if (item.documentId) queue.value[i].status = 'uploaded' })
    if (!result.completed) { ElMessage.warning('The reference document limit is 50. Exclude files and try again.'); return }
    ElMessage.success('Upload completed. Review any individual file errors below.')
    batchId.value = ''; requestId.value = ''
    queue.value = queue.value.filter(item => item.error && !item.excluded).map(item => ({ ...item, id: null, status: 'pending' }))
    await load()
  } catch (error) { ElMessage.error(error.message) }
  finally { busy.value = false }
}
async function resetBatch() {
  try {
    if (batchId.value) await send('cancelBatch', { batchId: batchId.value })
    batchId.value = ''; requestId.value = ''; queue.value = []
  } catch (error) { ElMessage.error(error.message) }
}
async function cancelPending(batch) { try { await send('cancelBatch', { batchId: batch.id }); await load() } catch (error) { ElMessage.error(error.message) } }
function resumePending(batch) {
  batchId.value = batch.id
  queue.value = batch.items.map(item => ({ ...item, file: null, excluded: item.status === 'skipped' }))
}
function reselect(item, event) {
  const file = event.target.files?.[0]
  const key = name => String(name).trim().replace(/[A-Z]/g, char => char.toLowerCase())
  if (file && key(file.name) !== key(item.filename)) { ElMessage.warning(`Select the file named ${item.filename}.`); event.target.value = ''; return }
  item.file = file || null
}
async function showHistory(row) {
  try {
    history.value = await (await call(`${query('versions')}&documentId=${encodeURIComponent(row.id)}`)).json()
    historyEvents.value = props.canManage ? (await (await call(`${query('events')}&documentId=${encodeURIComponent(row.id)}`)).json()).events : []
    historyVisible.value = true
  }
  catch (error) { ElMessage.error(error.message) }
}
async function download(row, version = null) {
  try {
    const url = `${query('download')}&documentId=${encodeURIComponent(row.id)}${version ? `&versionId=${encodeURIComponent(version.id)}` : ''}`
    const response = await call(url), blob = await response.blob(), href = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = href; a.download = version?.filename || row.filename; a.click(); window.setTimeout(() => URL.revokeObjectURL(href), 1000)
  } catch (error) { ElMessage.error(error.message) }
}
async function remove(row) {
  try {
    const answer = await ElMessageBox.prompt('Deleting this shared document affects all related policy years. Enter the reason.', 'Delete reference document', { inputValidator: v => !!String(v || '').trim() || 'A reason is required.', confirmButtonText: 'Delete', type: 'warning' })
    await send('delete', { documentId: row.id, reason: answer.value }); await load()
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
}
async function restore(row) {
  try {
    const answer = await ElMessageBox.prompt('Keep the original extension. If the name is already used, enter a different name.', 'Restore reference document', { inputValue: row.filename, inputValidator: v => !!String(v || '').trim() || 'A filename is required.' })
    await send('restore', { documentId: row.id, filename: answer.value }); await load()
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
}
async function edit(row) {
  try {
    const answer = await ElMessageBox.prompt('Change the display name while retaining its extension.', 'Edit reference document', { inputValue: row.filename })
    const choice = await ElMessageBox.confirm('Use Survey Report? Choose Other to enter another type.', 'Document type', { confirmButtonText: 'Survey Report', cancelButtonText: 'Other', distinguishCancelAndClose: true }).then(() => 'survey').catch(action => action === 'cancel' ? 'other' : Promise.reject(action))
    let otherKind = ''
    if (choice === 'other') otherKind = (await ElMessageBox.prompt('Enter the document type.', 'Other', { inputValue: row.otherKind || '', inputValidator: v => !!String(v || '').trim() || 'A type is required.' })).value
    await send('edit', { documentId: row.id, filename: answer.value, kind: choice, otherKind }); await load()
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
}
async function replace(row) {
  const input = document.createElement('input'); input.type = 'file'; input.accept = '.pdf,.docx,.xlsx,.xls,.png,.jpg,.jpeg,.eml,.msg'
  input.onchange = async () => {
    const file = input.files?.[0]; if (!file) return
    try {
      const description = (await ElMessageBox.prompt('Optional version description:', 'Replace reference file', { inputValue: '' })).value || ''
      const signature = `${file.name}:${file.size}:${file.lastModified}:${description}`
      let pending = pendingReplacements.get(row.id)
      if (!pending || pending.signature !== signature) { pending = { signature, id: newPageToken() }; pendingReplacements.set(row.id, pending) }
      await send('replace', { documentId: row.id, filename: file.name, base64: await base64(file), requestId: pending.id, description })
      pendingReplacements.delete(row.id)
      await load(); ElMessage.success('New version saved.')
    } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
  }
  input.click()
}
async function resolveMissing(item) { try { await send('resolveMissing', { missingId: item.id }); await load() } catch (error) { ElMessage.error(error.message) } }
function eventDetails(row) {
  const d = row.details || {}
  if (row.action === 'delete') return d.reason || ''
  if (row.action === 'restore' || row.action === 'replace') return `${d.previousFilename || ''} → ${d.filename || ''}`
  if (row.action === 'edit') return `${d.before?.filename || ''} → ${d.after?.filename || ''}; ${d.before?.otherKind || d.before?.kind || ''} → ${d.after?.otherKind || d.after?.kind || ''}`
  if (row.action === 'upload' || row.action === 'replace') return `Version ${d.version || ''}`
  return ''
}
const eventAction = value => ({ upload: 'Uploaded', replace: 'Replaced', edit: 'Edited', delete: 'Deleted',
  restore: 'Restored', move_evidence: 'Moved from attachments', link_years: 'Policy years linked' }[value] || value)
async function moveEvidence(row) {
  try {
    const choice = await ElMessageBox.confirm('Move this unselected attachment to the shared reference list? Evidence used for Announce cannot be moved.', 'Move attachment', { confirmButtonText: 'Survey Report', cancelButtonText: 'Other', distinguishCancelAndClose: true }).then(() => 'survey').catch(action => action === 'cancel' ? 'other' : Promise.reject(action))
    let otherKind = ''
    if (choice === 'other') otherKind = (await ElMessageBox.prompt('Enter the document type.', 'Other', { inputValidator: v => !!String(v || '').trim() || 'A type is required.' })).value
    await send('moveEvidence', { fileId: row.id, kind: choice, otherKind })
    emit('evidenceChanged'); await load(); ElMessage.success('Attachment moved to Reference Documents.')
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
}
</script>

<template>
  <section class="overview-card" data-testid="reference-documents">
    <div class="section-heading"><div><h2>Reference Documents</h2><p>Shared across related policy years and endorsements.</p></div>
      <el-button v-if="canManage && !lease.referenceToken" @click="emit('acquire')">Acquire control</el-button></div>
    <el-alert v-if="canManage && !lease.referenceToken" type="info" :closable="false" :title="lease.referenceHolder ? `Read-only — ${lease.referenceHolder} is using the shared document list.` : 'Read-only — acquire control to manage reference documents.'" />
    <p v-if="lease.referenceToken" class="document-help">Reference documents in use by {{ lease.referenceHolder }}.</p>
    <LineageReview v-if="canManage" :case-uid="caseUid" :lease="lease" @resolved="load" />
    <el-table :data="rows" row-key="id" empty-text="No reference documents.">
      <el-table-column prop="filename" label="Document" min-width="200" />
      <el-table-column label="Type" min-width="150"><template #default="{row}">{{ row.kind === 'survey' ? 'Survey Report' : row.otherKind }}</template></el-table-column>
      <el-table-column label="Current version" min-width="175"><template #default="{row}">{{ row.currentVersion ? `V${row.currentVersion} · ${formatTime(row.currentVersionAt)}` : '—' }}</template></el-table-column>
      <el-table-column label="Original upload" min-width="210"><template #default="{row}">{{ row.sourceReference || 'Draft' }} · {{ row.uploadedByName }} · {{ formatTime(row.uploadedAt) }}</template></el-table-column>
      <el-table-column label="Actions" min-width="260"><template #default="{row}"><el-button text @click="download(row)">Download</el-button><el-button text @click="showHistory(row)">Versions</el-button><template v-if="writable"><el-button text @click="edit(row)">Edit</el-button><el-button text @click="replace(row)">Replace</el-button><el-button text type="danger" @click="remove(row)">Delete</el-button></template></template></el-table-column>
    </el-table>
    <div v-if="writable || queue.length" style="margin-top:16px">
      <p v-if="!writable && queue.length">The pending file list is retained. Acquire control to continue uploading.</p>
      <input v-if="writable" type="file" multiple accept=".pdf,.docx,.xlsx,.xls,.png,.jpg,.jpeg,.eml,.msg" :disabled="busy || !!batchId" @change="selected" />
      <div v-for="(item, index) in queue" :key="index" style="display:flex;gap:8px;align-items:center;margin:8px 0;flex-wrap:wrap">
        <span>{{ item.filename }} <small v-if="item.error">— {{ errorLabel(item.error) }}</small><small v-else-if="item.status === 'valid'"> — Uploaded and awaiting batch completion</small></span>
        <input v-if="item.status === 'pending' && !item.file && writable" type="file" :aria-label="`Reselect ${item.filename}`" @change="reselect(item, $event)" />
        <el-select v-model="item.kind" :disabled="busy || !!batchId || !writable" style="width:150px"><el-option label="Survey Report" value="survey" /><el-option label="Other" value="other" /></el-select>
        <el-input v-if="item.kind === 'other'" v-model="item.otherKind" :readonly="!writable || !!batchId" :disabled="busy" placeholder="Document type" style="width:180px" />
        <el-checkbox v-model="item.excluded" :disabled="busy || !writable">Exclude</el-checkbox>
        <el-button v-if="writable && !batchId" text :disabled="busy" @click="queue.splice(index, 1)">Remove</el-button>
      </div>
      <el-button v-if="writable && queue.length" :loading="busy" type="primary" @click="upload">Upload selected files</el-button>
      <el-button v-if="writable && queue.length" :disabled="busy" @click="resetBatch">Clear upload list</el-button>
    </div>
    <div v-if="missing.length" style="margin-top:16px"><h3>Missing files</h3><div v-for="item in missing" :key="item.id">{{ item.details.filename }} · {{ item.details.kind === 'survey' ? 'Survey Report' : item.details.otherKind }} · {{ item.details.sourceReference || 'Draft' }} · {{ item.details.uploadedByName }} · {{ formatTime(item.details.uploadedAt) }} — {{ item.resolved_at ? `Resolved by ${item.resolvedByName} · ${formatTime(item.resolved_at)}` : 'Missing' }} <el-button v-if="writable && !item.resolved_at" text @click="resolveMissing(item)">Mark resolved</el-button></div></div>
    <div v-if="writable && pending.some(item => item.id !== batchId)" style="margin-top:16px"><h3>Unfinished upload batches</h3><div v-for="item in pending.filter(item => item.id !== batchId)" :key="item.id">{{ item.items.map(file => file.filename).join(', ') }} <el-button text :disabled="!!batchId || !!queue.length" @click="resumePending(item)">Resume batch</el-button><el-button text @click="cancelPending(item)">Discard batch</el-button></div></div>
    <div v-if="writable && lease.caseToken && evidence.some(item => !item.is_selected)" style="margin-top:16px"><h3>Review existing attachments</h3><p>Selected evidence remains in its case. Previously used Announce evidence cannot be moved.</p><div v-for="item in evidence.filter(item => !item.is_selected)" :key="item.id">{{ item.filename }} <el-button text @click="moveEvidence(item)">Move to Reference Documents</el-button></div></div>
    <div v-if="canManage" style="margin-top:16px"><el-button text @click="showDeleted = !showDeleted">{{ showDeleted ? 'Hide deleted documents' : 'Deleted documents' }}</el-button>
      <el-table v-if="showDeleted" :data="deleted" row-key="id" empty-text="No deleted documents."><el-table-column prop="filename" label="Document" /><el-table-column prop="deletedAt" label="Deleted at" /><el-table-column label="Actions"><template #default="{row}"><el-button text @click="showHistory(row)">Versions</el-button><el-button v-if="writable" text @click="restore(row)">Restore</el-button></template></el-table-column></el-table></div>
    <el-dialog v-model="historyVisible" title="Reference document versions" width="min(950px, 95vw)"><el-table v-if="history" :data="history.versions"><el-table-column prop="number" label="Version" width="90" /><el-table-column prop="filename" label="Filename" /><el-table-column prop="description" label="Description" /><el-table-column prop="uploadedByName" label="Uploaded by" /><el-table-column label="Uploaded at"><template #default="{row}">{{ formatTime(row.uploadedAt) }}</template></el-table-column><el-table-column label="File"><template #default="{row}"><el-button v-if="row.available" text @click="download(history.document, row)">Download</el-button><span v-else>{{ row.purgedAt ? 'Purged' : 'Missing' }}</span></template></el-table-column></el-table><template v-if="historyEvents.length"><h3>Change history</h3><el-table :data="historyEvents"><el-table-column label="Action"><template #default="{row}">{{ eventAction(row.action) }}</template></el-table-column><el-table-column prop="actorName" label="By" /><el-table-column label="Time"><template #default="{row}">{{ formatTime(row.at) }}</template></el-table-column><el-table-column label="Details"><template #default="{row}">{{ eventDetails(row) }}</template></el-table-column></el-table></template></el-dialog>
  </section>
</template>

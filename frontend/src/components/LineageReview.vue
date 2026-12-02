<script setup>
import { ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiFetch } from '../api'
const props = defineProps({ caseUid: { type: String, default: '' }, lease: { type: Object, default: () => ({}) } })
const emit = defineEmits(['open', 'resolved'])
const reviews = ref([]), page = ref(1), total = ref(0), current = ref(null), query = ref(''), results = ref([]), target = ref(''), preview = ref(null), busy = ref(false)
const reasonLabel = reason => ({ missing_renewal_source: 'Renewal source not found', ambiguous_renewal_source: 'More than one possible source',
  missing_endorsement_parent: 'Original policy not found', missing_parent: 'Original policy not found',
  cyclic_relationship: 'Policy relationship needs correction', unverified_renewal_relationship: 'Renewal source needs confirmation' }[reason] || 'Policy relationship needs review')
async function get(params) {
  const response = await apiFetch('/api/reference-lineage?' + new URLSearchParams(params))
  const body = await response.json()
  if (!response.ok) throw new Error(body.message || `HTTP ${response.status}`)
  return body
}
async function load() {
  try {
    if (props.caseUid) current.value = (await get({ action: 'review', caseUid: props.caseUid })).review
    else { const result = await get({ action: 'list', page: page.value }); reviews.value = result.reviews; total.value = result.total }
  } catch (error) { ElMessage.error(error.message) }
}
watch(() => props.caseUid, load, { immediate: true })
async function search() { try { results.value = (await get({ action: 'search', q: query.value })).cases; preview.value = null } catch (error) { ElMessage.error(error.message) } }
async function inspect() {
  if (!target.value) return
  try { preview.value = await get({ action: 'preview', caseUid: props.caseUid, targetCaseUid: target.value }) }
  catch (error) { ElMessage.error(error.message) }
}
async function resolve() {
  if (!preview.value || !props.lease.caseToken || !props.lease.referenceToken) return
  try {
    await ElMessageBox.confirm('Link the displayed policy chains and share all their reference documents? This affects every listed policy year.', 'Confirm policy relationship', { type: 'warning', confirmButtonText: 'Link policy years', cancelButtonText: 'Cancel' })
    busy.value = true
    const response = await apiFetch('/api/reference-lineage', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ caseUid: props.caseUid, targetCaseUid: target.value, confirmed: true }) })
    const result = await response.json()
    if (!response.ok) throw new Error(result.holder ? `${result.message} (${result.holder})` : result.message || `HTTP ${response.status}`)
    current.value = null; preview.value = null; emit('resolved'); ElMessage.success('Policy years linked.')
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
  finally { busy.value = false }
}
</script>

<template>
  <section v-if="!caseUid && reviews.length" class="overview-card"><h2>Policy relationships requiring review</h2><p>These policy years were kept separate because the renewal source could not be verified.</p>
    <el-table :data="reviews"><el-table-column prop="reference" label="Reference" /><el-table-column prop="insured" label="Insured" /><el-table-column label="Reason"><template #default="{row}">{{ reasonLabel(row.reason) }}</template></el-table-column><el-table-column label="Action"><template #default="{row}"><el-button text @click="emit('open', row)">Open case</el-button></template></el-table-column></el-table>
    <el-pagination v-if="total > 100" v-model:current-page="page" :page-size="100" :total="total" layout="prev, pager, next" @current-change="load" />
  </section>
  <div v-else-if="caseUid && current" style="margin-top:16px"><el-alert type="warning" :closable="false" title="The renewal relationship needs review. Reference documents remain separate." />
    <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap"><el-input v-model="query" placeholder="Search source reference or insured" style="width:260px" @keyup.enter="search" /><el-button @click="search">Search</el-button>
      <el-select v-model="target" placeholder="Select verified source" style="width:320px" @change="preview = null"><el-option v-for="item in results" :key="item.caseUid" :value="item.caseUid" :label="`${item.reference || 'Draft'} — ${item.insured || ''}`" /></el-select><el-button :disabled="!target" @click="inspect">Review affected years</el-button></div>
    <div v-if="preview"><p>Current chain: {{ preview.source.years.map(y => y.reference || 'Draft').join(', ') }} ({{ preview.source.activeDocuments }} documents)</p><p>Selected chain: {{ preview.target.years.map(y => y.reference || 'Draft').join(', ') }} ({{ preview.target.activeDocuments }} documents)</p>
      <el-button type="primary" :disabled="!lease.caseToken || !lease.referenceToken" :loading="busy" @click="resolve">Confirm and link</el-button></div>
  </div>
</template>

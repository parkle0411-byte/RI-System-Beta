<script setup>
import { ALL_CURRENCIES, FX_CURRENCIES } from '../alpha/currencies'
import OverseaBusinessForm from '../components/OverseaBusinessForm.vue'
import StpInformation from '../components/StpInformation.vue'
import { formatStpAmount } from '../alpha/stp'
import OverseaBrokerEvidence from '../components/OverseaBrokerEvidence.vue'
import OverseaBusinessSummary from '../components/OverseaBusinessSummary.vue'
// Case workspace template is maintained directly in this file.
// Form state and actions are maintained in case-workspace.script.js.
import { computed, ref, provide, watch, onBeforeUnmount } from 'vue'
import vAccountingScroll from '../directives/accountingScroll'
import ClauseList from '../components/ClauseList.vue'
import FacilityRulesDialog from '../components/FacilityRulesDialog.vue'
import CaseFormSection, { SECTION_EDIT_CONTEXT } from '../components/CaseFormSection.vue'
import PlacingSlipPanel from '../components/PlacingSlipPanel.vue'
import ReferenceDocuments from '../components/ReferenceDocuments.vue'
import LineageReview from '../components/LineageReview.vue'
import { can as roleCan } from '../auth'
import PropertyConstruction from '../components/PropertyConstruction.vue'
import { placingRulesEnabled, newCgl, propertyExtraFields } from '../alpha/placingRules'
import { propertyQsFacility, fixedFacilityInterest } from '../alpha/facilityRules'
import ReconciliationReferences from '../components/ReconciliationReferences.vue'
import DraftNumber from '../components/DraftNumber.vue'
import GeneratedWordDocuments from '../components/GeneratedWordDocuments.vue'
import DraftDate from '../components/DraftDate.vue'
import CglInformation from '../components/CglInformation.vue'
import CglCoverages from '../components/CglCoverages.vue'
import CglXolTerms from '../components/CglXolTerms.vue'
import CglXolSummary from '../components/CglXolSummary.vue'
import { cglXolScope } from '../alpha/cglXol'
import { CGL_TYPE_PREFIXES, cglTypeSuffix, cglTypeIssues, liabilityLimitLabel, cglCoveragesText, cglRiskDetailsIssues } from '../alpha/cglRiskDetails'
import CaseInformationSections from '../components/CaseInformationSections.vue'
import CglInformationSummary from '../components/CglInformationSummary.vue'
import { useCaseWorkspace } from './case-workspace.script'
import vSyncInputNumberAria from '../directives/syncInputNumberAria'
import { displayAccountExecutiveText, filled } from '../alpha/format'
import { claimCurrencyScope } from '../alpha/productRecall'
import { recallScope, orderedRecallRows } from '../alpha/productRecall'
import ProductRecallRisk from '../components/ProductRecallRisk.vue'
import ClaimLossSnapshots from '../components/ClaimLossSnapshots.vue'
import CasePersonnelHistory from '../components/CasePersonnelHistory.vue'
import CaseHistory from '../components/CaseHistory.vue'
import FacilityPlacementForm from '../components/FacilityPlacementForm.vue'
import FacilityDeclarations from '../components/FacilityDeclarations.vue'
import FacilityCaseSummary from '../components/FacilityCaseSummary.vue'
import { apiFetch } from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'

const {
  refreshSelectedCase, can, activeView, currentHeader, loading, saving, saveMessage, leaseState, workspaceLeases, newPageToken, acquireCurrentCase, acquireReferenceControl,
  displayTwRef, isAuwReinsurer, isAllianzReinsurer, isAllianzTarget, hasAllianz, isGreatAmericanTarget, hasGreatAmerican, isQbeTarget, hasQbe, isPureAuwCase, requiresManualTwRef, hasManualTwRefReinsurer, filters, filteredCases, draft, openSections, startNewCase, cancelNewCase, onPolicyFromChange, onPolicyFromTimeChange,
  recycleSaving, recycleDraft,
  addSituation, removeSituation, addReinsurer, removeReinsurer, addSumInsured, removeSumInsured,
  insuranceValidationIssues, markRenewalPremium, isEditing, isEndorsementDraft, auwRefLocked, editingRowVersion, editingOriginalStatus, editingEndorsementSection, sectionEditorBusy, editEndorsementSection, finishEndorsementSection, startEditCase, startViewCase,
  casePreviewVisible, casePreview, openCasePreview, openPreviewFullCase, formatPolicyDateTime, formatPolicyPeriod,
  selectedCase, selectedPayload, selectedSumInsuredIssues, selectedSumInsuredWarning, selectedOverview, selectedCaseTransactions, caseDetailLoading, caseDetailTab, caseDetailTabLabel, backToCases, editSelectedCase,
  caseWorkflow, workflowLoading, workflowSaving, loadCaseWorkflow, createEndorsement, createRenewal, reverseSelectedCase, viewWorkflowCase,
  accountingDialogVisible, accountingForm, openAccountingNotification, saveAccountingNotification,
  claimsLoading, claimsSaving, claimsState, claimForm, paymentDialogVisible, paymentForm, createClaim, updateClaimReserve, updateClaimLossDate, updateClaimCause, openClaimPayment, recordClaimPayment, claimTotalPaid, claimCurrencyTotals, loadClaims, claimCurrencyDialogVisible, claimCurrencyForm, openClaimCurrency, saveClaimCurrency, claimSnapshotSaving, saveClaimSnapshot, retryClaimSnapshot,
  generatedWordFiles, generatedWordHistory, generatedWordIssues, isQsWordCase,
  documentsLoading, documentsSaving, documentGenerating, generatedDocumentCase, endorsementNoteKind, endorsementNoteIssue, unsupportedDebitBankCurrency, missingDebitPaymentTerms, missingDebitInstallmentBaseDates, missingDebitInstallmentPaymentTerms, missingDebitInstallmentAllocation, invalidDebitInstallmentAllocation, caseDocuments, documentCoverage, signedSlipReminder, documentForm, documentFileList, selectedReinsurers, documentReadinessText, selectedAnnounceIssues,
  downloadGeneratedDocument, loadCaseDocuments, onCaseDetailTabChange, onDocumentKindChange, onDocumentFileChange, onDocumentFileRemove, uploadCaseDocument,
  toggleDocumentSelection, downloadCaseDocument, deleteCaseDocument, documentKindLabel, displayReinsurerName, formatFileSize, formatDateTime,
  announceDialogVisible, announceConfirmed, announcing, openAnnounceReview, announceSelectedCase,
  personnelRecords, eligiblePersonnel, onOwnerSelected, onAeSelected, departmentLabel,
  overseaEnabled, RICaseCalculations, masterOptions, caseEntryAllowed, onClassSelected, structureLabel, recomputeType, onStructureSelected, onReinsurerSelected, facilityStructureAllowed,
  draftClauseDetails, caseClauseDraft, addCaseClause, removeCaseClause, isManualClause, clauseSourceLabel, CGL_CLAUSE_PRESETS, toggleCglTemplateClause, cglAnnual,
  reviewPreparing, reviewDraftCase, reviewAttempted, reviewReady, validationMessage, fieldInvalid, rowInvalid, reviewAndConfirm,
  onAggregateInput, followCglAggregate, isCglInformation, isStandardCgl, cglInformationIssues, isSwissCgl, isSwissProperty, isSwissFacility, reviewDialogVisible, totalOrderHereon, totalSumInsured, draftSumInsuredWarning, sumInsuredGroups, unassignedSumInsured, sumGroupInvalid, allSumInsuredFacility, allFacilityReinsurers, hasNonFacilityReinsurer, lossRecordSummary, lossRecordYearsMin, installmentAllocations, installmentStatus,
  addInstallment, removeInstallment, onInstallmentToggle, installmentRowInvalid,
  propertyScope, propertyEnabled, fixedCedant, propertyInputLocked, validPostcode, onInstallmentDateChange, onInstallmentMonthChange, onSplitPctChange,
  splitStatus, onSplitToggle, splitPartyInvalid, splitPersonOptions, onSplitPersonSelected,
  formatAmount, formatMoney, selectedMoney, selectedDataIssues, formatCurrency, formatMoneyInput, parseMoneyInput, saveReviewedDraft,
  addLossRecord, removeLossRecord, lossRowInvalid,
  statusLabel, loadData, saveDraft, saveFacilityDraft, cglQsScope, propertyQsCurrencyScope, keyInScope, relaxedDraft, autosaveMessage, autosaveError, autosaveTouch, autosaveBlur, retryAutosave, onCurrencySelected,
  caseReminders, remindersLoading, loadCaseReminders, reminderPreview, reminderPreviewVisible, openReminderPreview, reminderStatusLabel, reminderStatusType, paymentReminderLabel
  , filterMemory, savedSort, onSortChange
} = useCaseWorkspace()
provide(SECTION_EDIT_CONTEXT, { guarded: isEndorsementDraft, active: editingEndorsementSection, busy: sectionEditorBusy, edit: editEndorsementSection, done: finishEndorsementSection })

const facilityRulesVisible = ref(false)
const facilityRules = computed(() => {
  const groups = [], seen = new Set()
  for (const row of draft.reinsurers) {
    if (!String(row.name || '').trim() || seen.has(row.name)) continue
    const notes = []
    if (isAuwReinsurer(row.name)) notes.push('AUW is bound to Howden Specialty Limited.', 'Month-end + 120 calendar days. Accounting date is 10 days earlier.')
    else if (isAllianzTarget(draft,row.name)) notes.push('Month-end + 90 calendar days due. Accounting reminder: the third following month-end minus 10 calendar days; no holiday adjustment.')
    else if (isQbeTarget(draft,row.name)) notes.push('QBE underwriting quarters: Aug–Oct, Nov–Jan, Feb–Apr, May–Jul. Quarter-end + 90 calendar days due; + 80 days reminder; no holiday adjustment.')
    else if (isGreatAmericanTarget(draft,row.name)) notes.push('Quarter-end + 90 calendar days. Reminder: quarter-end + 80 days; no holiday adjustment.')
    else if (isSwissCgl.value && isSwissFacility(row.name)) notes.push('Base month-end + 90 calendar days; Accounting reminder 10 days before due. No holiday adjustment.')
    else if (isSwissProperty.value && isSwissFacility(row.name)) notes.push('Swiss settlement dates: 02/14, 05/14, 08/14 and 11/14.')
    if (notes.length || /\(Facility\)\s*$/i.test(row.name)) { seen.add(row.name); groups.push({name:row.name,notes}) }
  }
  const common = []
  if (groups.length) {
    if (isSwissCgl.value) common.push('Fixed 90 calendar days; Accounting reminder 15 days before due. Swiss payment deadlines do not restart after late Cedant receipts.')
    else if (isSwissProperty.value) common.push('Fixed 90 calendar days; Accounting reminder is day 80. Swiss settlement periods use day 90 and actual automatic-settlement confirmation dates.')
    else if (fixedCedant(draft)) common.push('Fixed 90 calendar days; Cedant reminder is day 75.')
    if (allFacilityReinsurers.value) common.push('All selected reinsurers are Facility arrangements. Their standard terms are applied through fixed clauses.')
  }
  return {groups,common,clauseHint:groups.length > 0 && !hasNonFacilityReinsurer.value}
})
watch(() => [activeView.value, facilityRules.value.groups.length], ([view,count]) => { if (view !== 'case-create' || !count) facilityRulesVisible.value=false })

const referenceEditor = ref(null)
const formatShare = value => value == null || value === "" ? "—" : Number(value).toLocaleString("en-US", {maximumFractionDigits: 8})
async function refreshReferences() { await refreshSelectedCase(); await loadData() }
async function announceFacility() {
  try {
    await ElMessageBox.confirm('Confirm the Facility terms before Announce?', 'Review Facility', { confirmButtonText: 'Announce', cancelButtonText: 'Back to review' })
    const response = await apiFetch('/api/facility-announce', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ caseUid: selectedCase.value.caseUid, rowVersion: selectedCase.value.rowVersion, confirmed: true }) })
    const data = await response.json()
    if (!response.ok) throw new Error(data.message || data.error || 'Unable to announce Facility.')
    ElMessage.success('Facility Announced.')
    await refreshSelectedCase(); await loadData()
  } catch (err) { if (err !== 'cancel' && err !== 'close') ElMessage.error(err?.message || String(err)) }
}
async function renewFacility() {
  try {
    const nextWorkspaceToken = newPageToken()
    const response = await apiFetch('/api/facility-renewal', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ caseUid: selectedCase.value.caseUid, rowVersion: selectedCase.value.rowVersion, nextWorkspaceToken }) })
    const data = await response.json()
    if (!response.ok) throw new Error((data.message || data.error || 'Unable to create Facility renewal.') + (data.holder ? ` (${data.holder})` : ''))
    await workspaceLeases.enterCase(data.case.caseUid, data.workspaceLease)
    if (data.missingReferenceFiles?.length) ElMessage.warning(`${data.missingReferenceFiles.length} reference file(s) are missing. See Documentation.`)
    ElMessage.success('Facility renewal Draft created.')
    await loadData(); await startEditCase(data.case)
  } catch (err) { ElMessage.error(err?.message || String(err)) }
}
// 2026-11-20 業主決定：Account List 的左右滑動比照 Accounting —— 上方左右拉桿、表格固定高度（視窗 65%，240–720）讓標題列不動、Insured (EN) 固定在左；
// 底部捲軸不一直顯示（滑鼠移到表格上才出現）。
const listViewportHeight = ref(Math.max(240, Math.min(720, Math.round(window.innerHeight * .65))))
const resizeList = () => { listViewportHeight.value = Math.max(240, Math.min(720, Math.round(window.innerHeight * .65))) }
window.addEventListener('resize', resizeList)
onBeforeUnmount(() => window.removeEventListener('resize', resizeList))
</script>

<template>
  <Teleport defer to="#page-header-actions">
            <div v-if="activeView === 'case-create'" class="header-action-group">
              <el-button class="header-secondary-button" @click="cancelNewCase">Cancel</el-button>
              <el-button v-if="draft.reinsuranceStructure === 'FACILITY' && draft.classOfBusiness === 'Personal Accident'" class="primary-button" :disabled="isEditing && !leaseState.caseToken" :loading="saving" @click="saveFacilityDraft">{{ isEditing ? 'Save changes' : 'Save draft' }}</el-button>
              <el-button v-if="draft.reinsuranceStructure && draft.reinsuranceStructure !== 'FACILITY' && draft.classOfBusiness" class="primary-button" :disabled="isEditing && !leaseState.caseToken" :loading="saving" @click="saveDraft">{{ isEditing ? 'Save changes' : 'Save draft' }}</el-button>
            </div>
            <div v-else-if="activeView === 'case-detail'" class="detail-header-actions">
              <el-button class="header-secondary-button" @click="backToCases">Back to Account List</el-button>
              <el-button v-if="selectedPayload.reinsuranceStructure === 'FACILITY' && selectedCase?.status === 'draft' && can('cases.announce')" class="primary-button" @click="announceFacility">Review &amp; Announce</el-button>
              <el-button v-if="selectedPayload.reinsuranceStructure === 'FACILITY' && ['posted','closed'].includes(selectedCase?.status) && can('cases.write')" class="secondary-button" @click="renewFacility">Create renewal</el-button>
              <el-button v-if="(['draft', 'posted', 'reversed'].includes(selectedCase?.status) || selectedCase?.status === 'closed' && (propertyEnabled(selectedPayload) || selectedPayload.reinsuranceStructure === 'FACILITY')) && can('cases.write')" class="primary-button" @click="editSelectedCase">{{ selectedCase?.status === 'reversed' ? 'Correct reversed case' : ['posted', 'closed'].includes(selectedCase?.status) ? 'Edit announced case' : 'Edit draft' }}</el-button>
              <el-button v-if="caseWorkflow?.actions?.canReverse && can('cases.write')" class="secondary-button" :loading="workflowSaving" @click="reverseSelectedCase">Reverse case</el-button>
              <el-button v-if="caseWorkflow?.actions?.canRenew && can('cases.write') && caseEntryAllowed(selectedPayload)" class="secondary-button" :loading="workflowSaving" @click="createRenewal">Create renewal</el-button>
            </div>
  </Teleport>

          <template v-if="activeView === 'cases'">
            <LineageReview v-if="roleCan('cases.write')" @open="startViewCase" />
            <section class="table-card account-list-panel">
              <div class="account-list-head">
                <h2>All cases</h2>
                <el-button v-if="can('cases.write')" class="primary-button" @click="startNewCase">+ New case</el-button>
              </div>
              <div class="list-toolbar">
                <el-input v-model="filters.search" clearable placeholder="Search insured, TW Ref, reinsurer, cedant, class…" class="search-field"></el-input>
                <el-select v-model="filters.status" class="status-filter" aria-label="Status filter">
                  <el-option label="All statuses" value="all"></el-option><el-option label="Draft" value="draft"></el-option>
                  <el-option label="Announced" value="posted"></el-option><el-option label="Confirmed" value="closed"></el-option>
                  <el-option label="Reversed" value="reversed"></el-option>
                </el-select>
                <span v-if="filterMemory.activeCount()" class="ri-filter-chip" data-testid="filter-chip"><b>{{ filterMemory.activeCount() }}</b> filter{{ filterMemory.activeCount() === 1 ? '' : 's' }} applied · <button type="button" @click="filterMemory.reset()">Clear all</button></span>
              </div>
              <el-table v-accounting-scroll="'Scroll account list horizontally'" v-skeleton="{ on: loading && !filteredCases.length, kind: 'table', rows: 8, rowH: 51 }" :max-height="listViewportHeight" :data="filteredCases" class="case-table development-case-table" data-testid="account-list-table" :default-sort="savedSort" @sort-change="onSortChange" empty-text="No cases yet. Select + New case to create the first draft." row-key="id" @row-click="openCasePreview">
                <el-table-column prop="originalInsured" label="Insured (EN)" min-width="220" fixed="left" sortable><template #default="{ row }"><el-button link type="primary" class="insured-preview-link" @click.stop="openCasePreview(row)">{{ row.originalInsured || (overseaEnabled(row) ? 'Oversea Business' : 'Unnamed case') }}</el-button></template></el-table-column>
                <el-table-column prop="originalInsuredCn" label="Insured (CN)" min-width="180" sortable><template #default="{ row }">{{ row.originalInsuredCn || '—' }}</template></el-table-column>
                <el-table-column label="Year" width="90" sortable :sort-method="(a,b) => String(a.effectiveDate || '').localeCompare(String(b.effectiveDate || ''))"><template #default="{ row }">{{ String(row.effectiveDate || '').slice(0,4) || '—' }}</template></el-table-column>
                <el-table-column prop="className" label="Class" min-width="130" sortable><template #default="{ row }">{{ row.className || '—' }}</template></el-table-column>
                <el-table-column prop="twRef" label="TW Ref. No." min-width="200" sortable><template #default="{ row }"><span v-copy="displayTwRef(row)" class="case-ref">{{ displayTwRef(row) }}</span></template></el-table-column>
                <el-table-column label="Reinsurer" min-width="180"><template #default="{ row }">{{ Array.isArray(row.reinsurerDisplayNames) && row.reinsurerDisplayNames.length ? row.reinsurerDisplayNames.join(', ') : '—' }}</template></el-table-column>
                <el-table-column prop="reinsuredDisplayName" label="Cedant" min-width="150" sortable><template #default="{ row }">{{ row.reinsuredDisplayName || '—' }}</template></el-table-column>
                <el-table-column label="Policy Period" min-width="300"><template #default="{ row }">{{ formatPolicyPeriod(row) }}</template></el-table-column>
                <el-table-column label="Status" width="125"><template #default="{ row }"><span class="status-badge" :class="'status-' + row.status">{{ statusLabel(row.status) }}</span></template></el-table-column>
              </el-table>
            </section>

            <el-dialog v-model="casePreviewVisible" title="Case Preview" width="min(820px, 94vw)" class="case-preview-dialog" destroy-on-close>
              <div v-if="casePreview" class="case-preview-grid">
                <div class="case-preview-item"><span>{{ casePreview.reinsuranceStructure === 'FACILITY' ? 'Facility Name' : 'Insured (EN)' }}</span><strong>{{ casePreview.originalInsured || '—' }}</strong></div>
                <div v-if="casePreview.reinsuranceStructure !== 'FACILITY'" class="case-preview-item"><span>Insured (CN)</span><strong>{{ casePreview.originalInsuredCn || '—' }}</strong></div>
                <div class="case-preview-item"><span>Year</span><strong>{{ String(casePreview.effectiveDate || '').slice(0,4) || '—' }}</strong></div>
                <div class="case-preview-item"><span>Class</span><strong>{{ casePreview.className || '—' }}</strong></div>
                <div class="case-preview-item"><span>TW Ref. No.</span><strong v-copy="displayTwRef(casePreview)">{{ displayTwRef(casePreview) }}</strong></div>
                <div class="case-preview-item"><span>Reinsurer</span><strong>{{ Array.isArray(casePreview.reinsurers) && casePreview.reinsurers.length ? casePreview.reinsurers.join(', ') : '—' }}</strong></div>
                <div class="case-preview-item"><span>Cedant</span><strong>{{ casePreview.reinsured || '—' }}</strong></div>
                <div class="case-preview-item"><span>Effective Date</span><strong>{{ formatPolicyDateTime(casePreview.effectiveDate, casePreview.effectiveTime) }}</strong></div>
                <div class="case-preview-item"><span>Expiry Date</span><strong>{{ formatPolicyDateTime(casePreview.expirationDate, casePreview.expirationTime) }}</strong></div>
                <div class="case-preview-item"><span>Account Executive</span><strong>{{ casePreview.aeName || '—' }}</strong></div>
                <div class="case-preview-item"><span>Our Share Premium</span><strong>{{ casePreview.currency || '' }} {{ casePreview.dataError ? 'Pending confirmation' : formatMoney(casePreview.ourSharePremium || 0, casePreview.currency) }}</strong></div>
                <div class="case-preview-item"><span>Brokerage</span><strong>{{ casePreview.currency || '' }} {{ casePreview.dataError ? 'Pending confirmation' : formatMoney(casePreview.brokerage || 0, casePreview.currency) }}</strong></div>
                <div class="case-preview-item"><span>Status</span><strong><span class="status-badge" :class="'status-' + casePreview.status">{{ statusLabel(casePreview.status) }}</span></strong></div>
                <div v-if="casePreview.caseKind === 'endorsement'" class="case-preview-item"><span>Endorsement effective date</span><strong>{{ casePreview.endoEffectiveDate || '—' }}</strong></div>
              </div>
              <template #footer><div class="case-preview-actions"><el-button v-if="casePreview?.status === 'draft' && can('recycle.write')" type="danger" plain :disabled="recycleSaving" @click="casePreviewVisible = false; recycleDraft(casePreview)">Recycle Draft</el-button><span></span><el-button @click="casePreviewVisible = false">Close</el-button><el-button class="primary-button" @click="openPreviewFullCase">Open full case</el-button></div></template>
            </el-dialog>
          </template>

          <template v-else-if="activeView === 'case-detail'">
            <el-alert v-if="selectedCase" type="info" :closable="false" show-icon :title="`${selectedCase.caseKind === 'endorsement' ? 'Endorsement' : selectedCase.caseKind === 'renewal' ? 'Renewal' : 'Original'} · ${displayTwRef(selectedCase, 'Draft')} · ${statusLabel(selectedCase.status)}${selectedCase.caseKind === 'endorsement' ? ' · Effective ' + (selectedPayload.endoEffectiveDate || '—') : ''}`" />
            <p v-if="leaseState.caseToken" class="document-help">In use by {{ leaseState.caseHolder }}.</p>
            <el-alert v-if="leaseState.caseUid && !leaseState.caseToken" type="info" :closable="false" show-icon :title="leaseState.caseHolder ? `Read-only — ${leaseState.caseHolder} is using this case.` : 'This case is read-only.'"><el-button v-if="roleCan('cases.write')" @click="acquireCurrentCase">Acquire control</el-button></el-alert>
            <div v-if="selectedCase && selectedPayload.reinsuranceStructure === 'FACILITY'" v-skeleton="{ on: caseDetailLoading, rows: 4 }">
              <el-tabs v-model="caseDetailTab" class="case-detail-tabs" @tab-change="onCaseDetailTabChange"><el-tab-pane label="Overview" name="overview" /><el-tab-pane v-if="roleCan('documents.read')" label="Documentation" name="documents" /></el-tabs>
              <template v-if="caseDetailTab === 'overview'">
              <FacilityCaseSummary :payload="selectedPayload" />
              <FacilityDeclarations v-if="['posted','closed'].includes(selectedCase.status)" :facility="selectedCase" :writable="can('cases.write')" @changed="refreshSelectedCase" />
              <section v-if="['posted','closed'].includes(selectedCase.status)" class="overview-card" data-testid="facility-soa"><h2>Statement of Account — {{ displayTwRef(selectedCase) }}</h2><p>Settlement changes are made in Accounting.</p>
                <el-table :data="selectedCaseTransactions" row-key="key" empty-text="No Declaration transactions yet.">
                  <el-table-column prop="displayTxNo" label="Transaction no." min-width="240" /><el-table-column prop="legType" label="Leg" />
                  <el-table-column prop="displayParty" label="Party" /><el-table-column prop="paymentDirection" label="Direction" />
                  <el-table-column label="Amount"><template #default="{ row }">{{ selectedPayload.currency }} {{ selectedMoney(row.amount, selectedPayload.currency) }}</template></el-table-column>
                  <el-table-column prop="reconciliationRef" label="SoA Reference" /><el-table-column label="Status"><template #default="{ row }">{{ row.reversed ? 'Reversed' : row.isReversalEntry ? 'Reversal' : row.settlement }}</template></el-table-column>
                </el-table>
              </section>
              </template>
              <template v-else-if="caseDetailTab === 'documents' && roleCan('documents.read')">
                <ReferenceDocuments :case-uid="selectedCase.caseUid" :can-manage="roleCan('documents.write')" :lease="leaseState" :evidence="caseDocuments" @acquire="acquireReferenceControl" @evidence-changed="loadCaseDocuments" />
                <section class="overview-card"><h2>Facility attachments</h2>
                  <div v-for="doc in caseDocuments" :key="doc.id"><el-button link @click="downloadCaseDocument(doc)">{{ doc.filename }}</el-button><el-button v-if="selectedCase.status === 'draft' && can('documents.write')" link @click="deleteCaseDocument(doc)">Remove</el-button></div>
                  <div v-if="can('documents.write')"><el-upload action="#" :auto-upload="false" :limit="1" :file-list="documentFileList" :on-change="onDocumentFileChange" :on-remove="onDocumentFileRemove"><el-button>Select attachment</el-button></el-upload><el-button :loading="documentsSaving" @click="documentForm.kind = 'facility_attachment'; uploadCaseDocument()">Upload attachment</el-button></div>
                </section>
              </template>
            </div>
            <PlacingSlipPanel v-if="selectedCase && selectedPayload.reinsuranceStructure !== 'FACILITY' && placingRulesEnabled(selectedCase.payload)" :case-record="selectedCase" :operation-allowed="!!leaseState.caseToken" />
            <div v-if="selectedPayload.reinsuranceStructure !== 'FACILITY'" v-skeleton="{ on: caseDetailLoading, rows: 4 }">
              <el-alert v-if="selectedDataIssues.length" data-testid="case-data-error" type="error" :closable="false" show-icon title="Case data is invalid — amounts pending confirmation" :description="selectedDataIssues.map(i=>i.label).join('; ')" />
              <el-alert v-if="caseWorkflow?.actions?.renewalNotice && can('cases.write')" class="case-readiness-alert renewal-notice" :title="caseWorkflow.actions.renewalNotice" type="info" :closable="false" show-icon></el-alert>
              <el-tabs v-model="caseDetailTab" class="case-detail-tabs" @tab-change="onCaseDetailTabChange">
                <el-tab-pane label="Overview" name="overview"></el-tab-pane>
                <el-tab-pane v-if="can('documents.read')" label="Documentation" name="documents"></el-tab-pane>
                <el-tab-pane label="SOA / Transactions" name="soa"></el-tab-pane>
                <el-tab-pane v-if="!overseaEnabled(selectedPayload)" label="Claim" name="claims"></el-tab-pane>
                <el-tab-pane label="Endorsements" name="endorsements"></el-tab-pane>
                <el-tab-pane label="Reminders" name="reminders"></el-tab-pane>
                <el-tab-pane label="History" name="history"></el-tab-pane>
              </el-tabs>

              <template v-if="caseDetailTab === 'overview' && selectedCase">
                <div v-if="overseaEnabled(selectedPayload) && can('documents.read')" class="overview-card"><OverseaBrokerEvidence :endorsement="!!selectedPayload.parentTwRef" :documents="caseDocuments" :coverage="documentCoverage" :loading="documentsLoading" :saving="documentsSaving || announcing" :writable="can('documents.write')" :can-delete="selectedCase.status === 'draft'" v-model:kind="documentForm.kind" :file-list="documentFileList" @file-change="onDocumentFileChange" @file-remove="onDocumentFileRemove" @upload="uploadCaseDocument" @select="toggleDocumentSelection" @download="downloadCaseDocument" @delete="deleteCaseDocument" /></div>
                <section v-if="overseaEnabled(selectedPayload) && selectedCase.status === 'draft'" class="overview-card"><el-button v-if="can('cases.announce')" class="primary-button" :disabled="selectedAnnounceIssues.length > 0" @click="openAnnounceReview">Review &amp; Announce</el-button><p v-if="selectedAnnounceIssues.length" class="document-help">{{ selectedAnnounceIssues.join(', ') }}</p></section>
                <div v-if="!overseaEnabled(selectedPayload) &amp;&amp; can('documents.read') &amp;&amp; (can('documents.write') || can('cases.announce'))" class="case-placement-actions" data-testid="overview-placement-actions" v-skeleton="{ on: documentsLoading, rows: 2 }">
                    <section v-if="can('documents.write')" class="overview-card document-upload-card">
                      <h2>Upload Evidence</h2>
                      <p class="document-help">Supported: PDF, DOCX, PNG, JPG, EML, MSG, XLSX and XLS. Maximum 30 MB per file.</p>
                      <el-form label-position="top">
                        <el-form-item label="Document type">
                          <el-select v-model="documentForm.kind" @change="onDocumentKindChange">
                            <el-option v-if="selectedPayload.reinsuranceStructure === 'FACILITY'" label="Facility attachment" value="facility_attachment"></el-option>
                            <el-option :label="selectedPayload.parentTwRef ? 'Endorsement' : 'Offer Slip'" value="offer"></el-option>
                            <el-option label="Reinsurer Signed Slip" value="signed"></el-option>
                            <el-option label="Reinsurer Confirmation E-mail" value="confirmation"></el-option>
                          </el-select>
                        </el-form-item>
                        <el-form-item v-if="!['offer', 'facility_attachment'].includes(documentForm.kind)" :label="documentForm.kind === 'signed' ? 'Signed by reinsurer(s)' : 'Confirmed by reinsurer(s)'" required>
                          <el-select v-model="documentForm.reinsurers" multiple collapse-tags collapse-tags-tooltip placeholder="Select reinsurer(s)">
                            <el-option v-for="row in selectedReinsurers" :key="row.key" :label="row.label" :value="row.key"></el-option>
                          </el-select>
                        </el-form-item>
                        <el-form-item label="File" required>
                          <el-upload drag action="#" :auto-upload="false" :limit="1" accept=".pdf,.docx,.png,.jpg,.jpeg,.eml,.msg,.xlsx,.xls" :file-list="documentFileList" :on-change="onDocumentFileChange" :on-remove="onDocumentFileRemove">
                            <div class="el-upload__text">Drop a file here or <em>select file</em></div>
                            <template #tip><div class="el-upload__tip">The uploaded file is automatically selected for the current review.</div></template>
                          </el-upload>
                        </el-form-item>
                        <el-button class="primary-button document-upload-button" :loading="documentsSaving" @click="uploadCaseDocument">Upload Evidence</el-button>
                      </el-form>
                    </section>
                    <section class="overview-card" data-testid="overview-announce-card">
                      <h2>Review & Announce</h2>
                      <p v-if="selectedCase.status === 'draft'" class="document-help">After all evidence is available, confirm that the selected files and e-mails match the case's latest terms. Announce assigns the TW Reference.</p>
                      <p v-else class="document-help">This case was Announced as {{ displayTwRef(selectedCase) }}. Placement evidence remains available for upload, download and review.</p>

                      <el-alert :title="documentReadinessText" :type="documentCoverage.ready ? 'success' : 'warning'" :closable="false" show-icon></el-alert>
                      <el-alert v-if="selectedCase.status === 'draft' && selectedAnnounceIssues.length" class="case-readiness-alert" :title="`Complete ${selectedAnnounceIssues.length} required case fields before Announce.`" :description="selectedAnnounceIssues.join(', ')" type="warning" :closable="false" show-icon></el-alert>
                      <div class="document-summary">
                        <article><span>{{ selectedPayload.parentTwRef ? 'Endorsement' : 'Offer Slip' }}</span><strong>{{ documentCoverage.offer ? 'Available' : 'Missing' }}</strong></article>
                        <article><span>Reinsurer coverage</span><strong>{{ (documentCoverage.covered || []).length }} / {{ (documentCoverage.required || []).length }}</strong></article>
                        <article><span>Announce readiness</span><strong>{{ documentCoverage.ready ? 'Ready' : 'Not ready' }}</strong></article>
                      </div>
                      <div v-if="caseDocuments.some(file => file.is_selected)" class="review-list">
                        <div v-for="file in caseDocuments.filter(row => row.is_selected)" :key="'overview-evidence-' + file.id"><strong>{{ documentKindLabel(file.kind) }}</strong><span>{{ file.filename }}<template v-if="file.kind !== 'offer'"> · {{ (file.reinsurers || []).map(displayReinsurerName).join(', ') }}</template></span></div>
                      </div>
                      <el-button v-if="selectedCase.status === 'draft' && can('cases.announce')" class="primary-button" :disabled="!documentCoverage.ready || selectedAnnounceIssues.length > 0 || documentsLoading || documentsSaving" @click="openAnnounceReview">Review & Announce</el-button>
                      <span v-else class="status-badge" :class="'status-' + selectedCase.status">{{ statusLabel(selectedCase.status) }}</span>
                    </section>
                </div>
                <OverseaBusinessSummary v-if="overseaEnabled(selectedPayload)" :payload="selectedPayload" />
                <div v-else class="overview-grid">
                  <div class="overview-stack">
                    <section class="overview-card">
                      <div class="section-heading"><div><h2>Risk details</h2><p>Current saved case snapshot · version {{ selectedCase.rowVersion }}</p></div><span class="status-badge" :class="'status-' + selectedCase.status">{{ statusLabel(selectedCase.status) }}</span></div>
                      <dl class="overview-kv">
                        <dt>TW Ref.</dt><dd><span v-copy="displayTwRef(selectedCase)">{{ displayTwRef(selectedCase) }}</span></dd>
                        <dt>Type</dt><dd>{{ selectedPayload.type || '—' }}</dd>
                        <dt>Original insured (EN)</dt><dd>{{ selectedPayload.originalInsured || '—' }}</dd>
                        <dt>Insured master</dt><dd><router-link v-if="selectedCase.insuredMaster &amp;&amp; can('cases.read.all')" :to="{path:'/insured',query:{id:selectedCase.insuredMaster.id}}">{{ selectedCase.insuredMaster.name }}</router-link><span v-else-if="selectedCase.insuredMaster">{{ selectedCase.insuredMaster.name }}</span><span v-else>Not linked</span></dd>
                        <dt>Original insured (CN)</dt><dd>{{ selectedPayload.originalInsuredCn || '—' }} <small v-if="selectedPayload.originalInsuredCn">(internal only)</small></dd>
                        <dt>Reinsured</dt><dd>{{ selectedPayload.reinsured || '—' }}</dd>
                        <dt>Reinsurance Type</dt><dd>{{ structureLabel(selectedPayload.reinsuranceStructure) }}</dd>
                        <dt>Class</dt><dd>{{ selectedPayload.classOfBusiness || '—' }}<span v-if="selectedPayload.classCode"> · {{ selectedPayload.classCode }}</span></dd>
                        <dt>{{ isStandardCgl(selectedPayload) ? 'Period' : 'Policy period' }}</dt><dd>{{ formatPolicyDateTime(selectedPayload.policyFrom, selectedPayload.policyFromTime) }} ~ {{ formatPolicyDateTime(selectedPayload.policyTo, selectedPayload.policyToTime) }}</dd>
                        <template v-if="selectedPayload.parentTwRef">
                          <dt>Endorsement of</dt><dd>{{ selectedPayload.parentTwRef }}</dd>
                          <dt>Effective date</dt><dd>{{ selectedPayload.endoEffectiveDate || '—' }}</dd>
                          <dt>Endorsement types</dt><dd>{{ (selectedPayload.endoTypes || []).join(', ') || '—' }}</dd>
                          <dt>Endorsement wording</dt><dd>{{ selectedPayload.endoText || '—' }}</dd>
                        </template>
                        <template v-if="selectedPayload.renewedFromTwRef"><dt>Renewed from</dt><dd>{{ selectedPayload.renewedFromTwRef }}</dd></template>
                        <dt>{{ selectedPayload.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address' : (isStandardCgl(selectedPayload) || recallScope(selectedPayload)) ? 'Principal Address' : 'Situation' }}</dt><dd><div v-for="(row,index) in selectedPayload.situations || []" :key="'detail-situation-' + index">{{ row.address || '—' }}<span v-if="row.postcode"> · {{ row.postcode }}</span></div><span v-if="!(selectedPayload.situations || []).length">—</span></dd>
                        <dt>Case owner</dt><dd>{{ selectedPayload.ownerPersonnelName || '—' }}</dd>
                        <dt>Account Executive</dt><dd>{{ selectedPayload.ae || '—' }}</dd>
                        <dt v-if="!isStandardCgl(selectedPayload) &amp;&amp; !recallScope(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; selectedPayload.classOfBusiness !== 'Electronic Equipment'">Total Sum Insured</dt><dd v-if="!isStandardCgl(selectedPayload) &amp;&amp; !recallScope(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; selectedPayload.classOfBusiness !== 'Electronic Equipment'">{{ selectedPayload.currency || '—' }} {{ formatCurrency(selectedOverview.totalSumInsured, selectedPayload.currency) }}</dd>
                        <template v-if="selectedPayload.classOfBusiness !== 'Stock Throughput'"><dt>{{ (newCgl(selectedPayload) || recallScope(selectedPayload)) ? 'Adj. Rate' : 'Avg. Rate' }}</dt><dd class="overview-emphasis" data-testid="avg-rate">{{ selectedOverview.avgRate }}</dd></template><template v-else-if="selectedPayload.stpPremiumRate"><dt>Premium Rate</dt><dd style="white-space:pre-wrap">{{ selectedPayload.stpPremiumRate }}</dd></template>
                      </dl>
                      <CasePersonnelHistory v-if="can('cases.write')" :case-uid="selectedCase.caseUid" :payload="selectedPayload" @changed="refreshSelectedCase" />
                    </section>

                    <section class="overview-card">
                      <h2>Schedule of security</h2>
                      <div class="overview-table-wrap">
                        <table class="overview-table"><thead><tr><th>Reinsurer</th><th>Foreign RI Broker</th><th class="number-cell">Order hereon</th><th>Reference</th></tr></thead><tbody>
                          <tr v-for="(row,index) in selectedPayload.reinsurers || []" :key="'detail-reinsurer-' + index"><td>{{ row.name || '—' }}</td><td>{{ row.foreignBroker || '—' }}</td><td class="number-cell">{{ formatShare(row.sharePct) }}%</td><td>{{ row.settlementRef || '—' }}</td></tr>
                        </tbody><tfoot><tr><th colspan="2">Total</th><th class="number-cell">{{ formatShare(selectedOverview.totalOrderHereon) }}%</th><th></th></tr></tfoot></table>
                      </div>
                    </section>

                    <section v-if="isStandardCgl(selectedPayload)" class="overview-card"><h2>Information</h2><CglInformationSummary :payload="selectedPayload" /></section>
                    <section v-else class="overview-card">
                      <div class="section-heading"><div><h2>Loss Record</h2><p>Advised by broker on {{ selectedPayload.lossAdvisedDate || '—' }}</p></div><span class="pending-badge">{{ selectedOverview.lossRecordSummary }}</span></div>
                      <div v-if="(selectedPayload.lossRecord || []).length" class="review-list"><div v-for="(row,index) in selectedPayload.lossRecord" :key="'overview-loss-' + index"><strong>Loss {{ index + 1 }} · {{ row.date || '—' }}</strong><span>{{ row.cause || '—' }} · {{ selectedPayload.currency || '—' }} {{ formatAmount(row.lossPaid) }}</span></div></div>
                      <p v-else class="document-help">Clean — no losses recorded.</p>
                      <p v-if="selectedPayload.lossRecordText" class="document-help">{{ selectedPayload.lossRecordText }}</p>
                    </section>

                    <section v-if="selectedCase.claimLossRecord?.length" class="overview-card" data-testid="claim-loss-record">
                      <h2>Claims during this policy period</h2>
                      <div class="review-list"><div v-for="row in selectedCase.claimLossRecord" :key="row.sourceCaseUid + ':' + row.claimId"><strong>{{ row.sourceTwRef }} · Claim #{{ row.claimId }} · {{ row.date || '—' }}</strong><span>{{ row.cause || '—' }} · {{ row.currency || '—' }} {{ formatAmount(row.lossPaid) }}</span></div></div>
                    </section>
                    <ClaimLossSnapshots :rows="selectedPayload.claimLossSnapshots || []" :can-retry="can('cases.write')" :busy="claimSnapshotSaving" @retry="(index, decisions) => retryClaimSnapshot(index, decisions, true)" />

                    <section v-if="selectedPayload.classOfBusiness === 'Stock Throughput'" class="overview-card">
                      <h2>STP Information</h2>
                      <dl class="overview-kv"><template v-for="[label, value] in [['Conveyance',selectedPayload.conveyance],['Voyage',selectedPayload.voyage],['Attachment and Termination',selectedPayload.attachmentTermination],['Storage',selectedPayload.storage],['Geographical Scope',selectedPayload.geographicalScope],['Basis of Valuation',selectedPayload.basisOfValuation],['Occupation',selectedPayload.occupation],['Insured’s Website',selectedPayload.stpWebsite],['Special Agreement',selectedPayload.specialAgreement]]" :key="label"><template v-if="filled(value)"><dt>{{ label }}</dt><dd style="white-space:pre-wrap">{{ value }}</dd></template></template></dl>
                      <h3>Estimated Turnover</h3><div class="review-list"><div v-for="(row,index) in selectedPayload.stpTurnover || []" :key="'overview-turnover-'+index"><strong>{{ selectedPayload.stpTurnoverMode === 'companies' ? row.company : 'Combined' }}</strong><span>{{ row.currency }} {{ formatStpAmount(row.amount) }}</span></div></div>
                      <h3>HUB List</h3><div class="review-list"><div v-for="(row,index) in selectedPayload.stpHubs || []" :key="'overview-hub-'+index"><strong>{{ row.name }}</strong><span>{{ row.address }} · {{ row.currency }} {{ formatStpAmount(row.amount) }}</span></div></div>
                    </section>

                    <section v-if="selectedPayload.classOfBusiness === 'Electronic Equipment'" class="overview-card">
                      <h2>Coverage &amp; Sum Insured</h2>
                      <div class="review-list"><div v-for="(row, index) in selectedPayload.equipmentCoverage || []" :key="index"><strong>{{ row.name }}</strong><span>{{ row.notCovered ? 'Not Covered' : selectedPayload.currency + ' ' + formatAmount(row.amount) }}</span></div></div>
                    </section>

                    <section class="overview-card">
                      <h2>Reinsurance conditions</h2>
                      <ClauseList :clauses="selectedOverview.clauseDetails" />
                    </section>
                  </div>

                  <div class="overview-stack">
                    <section class="overview-card">
                      <h2>Computed amounts ({{ selectedPayload.currency || '—' }})</h2>
                      <div class="calculation-list">
                        <div class="calculation-row"><span>100% Premium<template v-if="isStandardCgl(selectedPayload) && cglAnnual(selectedPayload)"> (Annual)</template></span><strong>{{ selectedMoney(selectedPayload.originalPremium, selectedPayload.currency) }}</strong></div>
                        <div class="calculation-row"><span>Ceded premium ({{ formatShare(selectedOverview.totalOrderHereon) }}%)</span><strong>{{ selectedMoney(selectedOverview.legs.cedantPremium, selectedPayload.currency) }}</strong></div>
                        <div v-if="!overseaEnabled(selectedPayload)" class="calculation-row leg"><span>{{ selectedOverview.legLabels.leg1 }}</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg1, selectedPayload.currency) }}</strong></div>
                        <div v-if="!overseaEnabled(selectedPayload)" class="calculation-row leg"><span>{{ selectedOverview.legLabels.leg2 }}</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg2, selectedPayload.currency) }}</strong></div>
                        <div class="calculation-row leg"><span>Brokerage</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg3, selectedPayload.currency) }}</strong></div>
                      </div>
                    </section>

                    <section v-if="!overseaEnabled(selectedPayload)" class="overview-card">
                      <h2>Premium breakdown</h2>
                      <dl class="overview-kv">
                        <dt>Cedant commission</dt><dd>{{ selectedMoney(selectedOverview.legs.cedantCommission, selectedPayload.currency) }}</dd>
                        <dt>Cedant tax</dt><dd>{{ selectedMoney(selectedOverview.legs.cedantTax, selectedPayload.currency) }}</dd>
                        <dt>Reinsurer premium</dt><dd>{{ selectedMoney(selectedOverview.legs.reinsurerPremium, selectedPayload.currency) }}</dd>
                        <dt>Reinsurer deductions</dt><dd>{{ selectedMoney(selectedOverview.legs.reinsurerDeductions, selectedPayload.currency) }}</dd>
                        <dt>Reinsurer tax</dt><dd>{{ selectedMoney(selectedOverview.legs.reinsurerTax, selectedPayload.currency) }}</dd>
                      </dl>
                    </section>

                    <section v-if="selectedPayload.installmentEnabled" class="overview-card">
                      <div class="section-heading"><div><h2>Premium Installments</h2><p>Future Production Report performance allocation</p></div><span class="pending-badge">{{ selectedOverview.installments.length }} installments</span></div>
                      <div class="review-list"><div v-for="(row,index) in selectedOverview.installments" :key="'overview-installment-' + row.id"><strong>Installment {{ index + 1 }} · {{ row.performanceMonth || '—' }}</strong><span>{{ Number(selectedPayload.originalPremium || 0) === 0 ? formatAmount(row.ratio * 100) + '%' : (selectedPayload.currency || '—') + ' ' + formatAmount(row.premium) }} · Income {{ selectedPayload.currency || '—' }} {{ selectedMoney(row.income, selectedPayload.currency) }}</span></div></div>
                    </section>

                    <section v-if="selectedPayload.splitEnabled" class="overview-card">
                      <div class="section-heading"><div><h2>Performance Split</h2><p>Internal production credit only</p></div><span class="pending-badge">100%</span></div>
                      <div class="review-list"><div v-for="(row,index) in selectedPayload.splitParties || []" :key="'overview-split-' + index"><strong>{{ index === 0 ? 'Reinsurance Staff' : 'Other Staff' }} · {{ row.name || '—' }}</strong><span>{{ formatAmount(row.pct) }}%</span></div></div>
                    </section>

                    <section v-if="caseWorkflow?.actions?.canNotifyAccounting || (caseWorkflow?.notifications || []).length" class="overview-card">
                      <div class="section-heading"><div><h2>Accounting notifications</h2><p>Non-blocking record of the staff member notified</p></div><el-button v-if="caseWorkflow?.actions?.canNotifyAccounting && can('cases.write')" class="secondary-button" :loading="workflowSaving" @click="openAccountingNotification">Record notification</el-button></div>
                      <div v-if="(caseWorkflow?.notifications || []).length" class="review-list">
                        <div v-for="row in caseWorkflow.notifications" :key="row.id"><strong>{{ row.accountingStaffName }}</strong><span>{{ formatDateTime(row.notifiedAt) }} · by {{ row.notifiedByName }}<template v-if="row.note"> · {{ row.note }}</template></span></div>
                      </div>
                      <p v-else class="document-help">No Accounting notification has been recorded.</p>
                    </section>

                    <section class="overview-card">
                      <h2>Terms & conditions</h2>
                      <CglXolSummary v-if="cglXolScope(selectedPayload)" :payload="selectedPayload"/>
                      <dl class="overview-kv">
                        <dt v-if="!cglXolScope(selectedPayload)">{{ liabilityLimitLabel(selectedPayload) }}</dt><dd v-if="!cglXolScope(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness === 'Stock Throughput'" style="white-space:pre-wrap">{{ selectedPayload.limitOfLiability }}</dd><dd v-else-if="!cglXolScope(selectedPayload)">{{ selectedPayload.currency || '—' }} {{ formatCurrency(selectedPayload.limitOfLiability, selectedPayload.currency) }}<span v-if="selectedPayload.propertyXolRules === 'property-xol-v1'"> xs {{ selectedPayload.currency }} {{ formatCurrency(selectedPayload.propertyXolExcess, selectedPayload.currency) }}</span><span v-if="newCgl(selectedPayload)"> each occurrence</span></dd>
                        <template v-if="!cglXolScope(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!cglQsScope(selectedPayload) || isStandardCgl(selectedPayload) || placingRulesEnabled(selectedPayload)) &amp;&amp; (!isStandardCgl(selectedPayload) || filled(selectedPayload.aggregateLimit))"><dt>Aggregate Limit</dt><dd>{{ selectedPayload.aggregateLimit === null || selectedPayload.aggregateLimit === undefined ? '—' : (selectedPayload.currency || '—') + ' ' + formatCurrency(selectedPayload.aggregateLimit, selectedPayload.currency) }}</dd></template>
                        <template v-if="selectedPayload.propertyXolRules === 'property-xol-v1' &amp;&amp; Number(selectedPayload.propertyXolExcess) > 0"><dt>Underlying Limits</dt><dd>{{ selectedPayload.currency }} {{ formatCurrency(selectedPayload.propertyXolExcess, selectedPayload.currency) }}</dd></template>
                        <template v-else-if="selectedPayload.propertyXolRules !== 'property-xol-v1' &amp;&amp; !cglXolScope(selectedPayload) &amp;&amp; (isStandardCgl(selectedPayload) ? String(selectedPayload.reinsuranceStructure || '').trim().toUpperCase() === 'XOL' : selectedPayload.reinsuranceStructure !== 'QS')"><dt>Underlying Limits</dt><dd :style="isStandardCgl(selectedPayload) ? { whiteSpace: 'pre-wrap' } : null">{{ selectedPayload.underlyingLimits || '—' }}</dd></template>
                        <template v-if="!recallScope(selectedPayload) && (!isStandardCgl(selectedPayload) || filled(selectedPayload.subLimits))"><dt>Sub-Limits</dt><dd :style="isStandardCgl(selectedPayload) ? { whiteSpace: 'pre-wrap' } : null">{{ selectedPayload.subLimits || '—' }}</dd></template>
                        <template v-if="recallScope(selectedPayload)">
                          <template v-for="group in ['events','losses']" :key="group"><dt>{{ group === 'events' ? 'Covered Events' : 'Covered Loss' }}</dt><dd><div v-for="row in orderedRecallRows(selectedPayload.productRecall?.[group], group).filter(r => r.selected)" :key="row.id">{{ row.name }}<template v-if="group === 'losses'"> — {{ row.currency || selectedPayload.currency }} {{ formatCurrency(row.amount, row.currency || selectedPayload.currency) }}</template></div></dd></template>
                        </template>
                        <template v-if="isStandardCgl(selectedPayload)"><dt>Coverages</dt><dd style="white-space: pre-wrap">{{ cglCoveragesText(selectedPayload) || '—' }}</dd></template>
                        <template v-if="!cglXolScope(selectedPayload)"><dt>Deductibles</dt><dd>{{ recallScope(selectedPayload) ? (filled(selectedPayload.deductibles) ? formatMoneyInput(selectedPayload.deductibles) : '—') : (selectedPayload.deductibles || '—') }}</dd></template>
                        <template v-if="(isStandardCgl(selectedPayload) || propertyExtraFields(selectedPayload)) && String(selectedPayload.selfInsuredRetention || '').trim()"><dt>Self-Insured Retention</dt><dd style="white-space: pre-wrap">{{ selectedPayload.selfInsuredRetention }}</dd></template>
                        <template v-if="!cglXolScope(selectedPayload)"><dt>Reinstatement Provisions</dt><dd>{{ selectedPayload.reinstatementProvisions || '—' }}</dd></template><template v-if="(newCgl(selectedPayload) || cglXolScope(selectedPayload) || propertyExtraFields(selectedPayload)) && selectedPayload.coReinsuranceWarranty"><dt>Co-Reinsurance Warranty</dt><dd>{{ selectedPayload.coReinsuranceWarranty }}</dd></template><template v-if="propertyExtraFields(selectedPayload) && selectedPayload.lossPayee"><dt>Loss Payee</dt><dd>{{ selectedPayload.lossPayee }}</dd></template>
                        <template v-if="(isStandardCgl(selectedPayload) || placingRulesEnabled(selectedPayload)) && filled(selectedPayload.notices)"><dt>Notices</dt><dd style="white-space: pre-wrap">{{ selectedPayload.notices }}</dd></template>
                        <template v-if="!isStandardCgl(selectedPayload)"><dt>Indemnity Period</dt><dd>{{ selectedPayload.indemnityPeriod || '—' }}</dd></template>
                      </dl>
                    </section>
                  </div>
                </div>
              </template>

              <template v-else-if="caseDetailTab === 'documents' && selectedCase">
                <ReferenceDocuments :case-uid="selectedCase.caseUid" :can-manage="roleCan('documents.write')" :lease="leaseState" :evidence="caseDocuments" @acquire="acquireReferenceControl" @evidence-changed="loadCaseDocuments" />
                <section v-if="overseaEnabled(selectedPayload)" class="overview-card"><OverseaBrokerEvidence :endorsement="!!selectedPayload.parentTwRef" :documents="caseDocuments" :coverage="documentCoverage" :loading="documentsLoading" :saving="documentsSaving || announcing" :writable="can('documents.write')" :can-delete="selectedCase.status === 'draft'" v-model:kind="documentForm.kind" :file-list="documentFileList" @file-change="onDocumentFileChange" @file-remove="onDocumentFileRemove" @upload="uploadCaseDocument" @select="toggleDocumentSelection" @download="downloadCaseDocument" @delete="deleteCaseDocument" /></section>
                <div v-else class="documents-grid" v-skeleton="{ on: documentsLoading, rows: 5 }">
                  <div class="overview-stack">
                    <section v-if="!overseaEnabled(selectedPayload)" class="overview-card">
                      <div class="section-heading">
                        <div><h2>Generated documents</h2><p>{{ isQsWordCase ? 'Word is saved to Case Documents before downloading; export to PDF in Word if needed.' : 'Download Word documents; export to PDF in Word if needed.' }}</p></div>
                        <span class="pending-badge">{{ selectedPayload.parentTwRef ? (endorsementNoteKind && selectedCase.status !== 'draft' ? 'Endorsement + ' + (endorsementNoteKind === 'credit' ? 'Credit' : 'Debit') + ' Note' : 'Endorsement Word') : (!selectedCase.twRef ? 'Awaiting TW Reference' : 'Cover + Debit Note') }}</span>
                      </div>
                      <div class="generated-document-list">
                        <article v-if="!selectedPayload.parentTwRef" class="generated-document-card">
                          <div>
                            <strong>Cover Note</strong>
                            <span>{{ selectedCase.twRef || 'Awaiting TW Reference' }} · {{ selectedPayload.reinsuranceStructure || 'Property' }}</span>
                          </div>
                          <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (cglInformationIssues(selectedPayload).length)" type="warning" :closable="false" show-icon title="Complete Information before generating a Cover Note." :description="cglInformationIssues(selectedPayload).map(issue => issue.label).join('; ')" />
                          <el-alert v-if="!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; selectedSumInsuredWarning" class="sum-limit-warning" type="warning" :closable="false" show-icon title="Total Sum Insured differs from Limit of Liability" :description="selectedSumInsuredWarning.message"></el-alert>
                      <div class="generated-document-actions">
                            <el-button class="primary-button" :loading="documentGenerating === 'cover-docx'" :disabled="!leaseState.caseToken || selectedDataIssues.length > 0 || Boolean(documentGenerating) || (!selectedCase.twRef || Boolean(selectedPayload.draftInput))" @click="downloadGeneratedDocument('cover', 'docx')">Download Word (.docx)</el-button>
                          </div>
                        </article>
                        <article v-if="selectedPayload.parentTwRef" class="generated-document-card">
                          <div>
                            <strong>Endorsement</strong>
                            <span>{{ displayTwRef(selectedCase, 'DRAFT') }} · effective {{ selectedPayload.endoEffectiveDate || 'not set' }}</span>
                          </div>
                          <div class="generated-document-actions">
                            <el-button class="primary-button" :loading="documentGenerating === 'endorsement-docx'" :disabled="!leaseState.caseToken || selectedDataIssues.length > 0 || Boolean(documentGenerating)" @click="downloadGeneratedDocument('endorsement', 'docx')">Download Word (.docx)</el-button>
                          </div>
                        </article>
                        <article v-if="selectedPayload.parentTwRef &amp;&amp; endorsementNoteKind &amp;&amp; selectedCase.status !== 'draft'" class="generated-document-card" data-testid="endorsement-note-card">
                          <div>
                            <strong>{{ endorsementNoteKind === 'credit' ? 'Credit Note' : 'Debit Note' }}</strong>
                            <span>{{ displayTwRef(selectedCase, 'DRAFT') }} · {{ selectedPayload.currency || '—' }} · {{ endorsementNoteKind === 'credit' ? 'return premium' : 'additional premium' }}</span>
                          </div>
                          <el-alert v-if="endorsementNoteIssue" type="warning" :closable="false" show-icon :title="endorsementNoteIssue"></el-alert>
                          <div class="generated-document-actions">
                            <el-button class="primary-button" :loading="documentGenerating === endorsementNoteKind + '-docx'" :disabled="!leaseState.caseToken || selectedDataIssues.length > 0 || Boolean(documentGenerating) || Boolean(endorsementNoteIssue)" @click="downloadGeneratedDocument(endorsementNoteKind, 'docx')">Download Word (.docx)</el-button>
                          </div>
                        </article>
                        <article v-if="!selectedPayload.parentTwRef &amp;&amp; selectedCase.status !== 'draft'" class="generated-document-card">
                          <div>
                            <strong>Debit Note</strong>
                            <span>{{ displayTwRef(selectedCase) }} · {{ selectedPayload.currency || '—' }}</span>
                            <el-alert v-if="!isQsWordCase &amp;&amp; (unsupportedDebitBankCurrency(selectedPayload))" type="warning" :closable="false" show-icon title="Debit Note generation is available only for USD and TWD. The receiving bank account for other currencies is pending confirmation."></el-alert>
                          </div>
                          <div class="generated-document-actions">
                            <el-button class="primary-button" :loading="documentGenerating === 'debit-docx'" :disabled="!leaseState.caseToken || selectedDataIssues.length > 0 || Boolean(documentGenerating) || Boolean(selectedPayload.draftInput)" @click="downloadGeneratedDocument('debit', 'docx')">Download Word (.docx)</el-button>
                          </div>
                        </article>
                      </div>
                      <el-alert v-if="selectedPayload.draftInput" type="warning" :closable="false" show-icon title="Review and Announce the revised Draft before generating documents." />
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !String(selectedPayload.reinsured || '').trim()))" type="warning" :closable="false" show-icon title="Complete Reinsured in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !String(selectedPayload.originalInsured || '').trim()))" type="warning" :closable="false" show-icon title="Complete Original Insured in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !String(selectedPayload.type || '').trim()))" type="warning" :closable="false" show-icon title="Complete Type in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; (!String(selectedPayload.policyFrom || '').trim() || !String(selectedPayload.policyTo || '').trim())))" type="warning" :closable="false" show-icon title="Complete the policy start and end dates in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!String(selectedPayload.ae || '').trim()))" type="warning" :closable="false" show-icon title="Select an Account Executive in the case before generating a document."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((String(selectedPayload.ae || '').trim() &amp;&amp; !String(generatedDocumentCase.aeEmail || '').trim()))" type="warning" :closable="false" show-icon title="Complete the Account Executive Email in the case or Personnel before generating a document."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (cglTypeIssues(selectedPayload).length)" type="warning" :closable="false" show-icon title="Select Products Liability or Commercial General Liability for Type before generating a Cover Note." />
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (cglRiskDetailsIssues(selectedPayload).length)" type="warning" :closable="false" show-icon title="Complete Coverages before generating a Cover Note." :description="cglRiskDetailsIssues(selectedPayload).map(issue => issue.label).join('; ')" />
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !String(selectedPayload.interest || '').trim()))" type="warning" :closable="false" show-icon title="Complete Interest in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !String(selectedPayload.limitOfLiability ?? '').trim()))" type="warning" :closable="false" show-icon :title="`Complete ${liabilityLimitLabel(selectedPayload)} in the case before generating a Cover Note.`"></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; String(selectedPayload.reinsuranceStructure || '').trim() === 'XOL' &amp;&amp; !String(selectedPayload.underlyingLimits || '').trim()))" type="warning" :closable="false" show-icon title="Complete Underlying Limits in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; !String(selectedPayload.deductibles || '').trim()))" type="warning" :closable="false" show-icon title="Complete Deductibles in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; !allSumInsuredFacility(selectedPayload) &amp;&amp; !String(selectedPayload.reinsuredRetention || '').trim()))" type="warning" :closable="false" show-icon title="Complete Reinsured’s Retention in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; (!Array.isArray(selectedPayload.situations) || !selectedPayload.situations.length || selectedPayload.situations.some(row =&gt; !String(row?.address || '').trim()))))" type="warning" :closable="false" show-icon :title="isStandardCgl(selectedPayload) ? 'Complete Principal Address in the case before generating a Cover Note.' : 'Complete Risk Address for every Situation in the case before generating a Cover Note.'"></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; (!Array.isArray(selectedPayload.situations) || !selectedPayload.situations.length || selectedPayload.situations.some(row =&gt; !validPostcode(row?.postcode,selectedPayload)))))" type="warning" :closable="false" show-icon :title="isStandardCgl(selectedPayload) ? 'Complete a 3–6 digit Postcode for every Principal Address in the case before generating a Cover Note.' : 'Complete a 3–6 digit Postcode for every Situation in the case before generating a Cover Note.'"></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; !String(selectedPayload.originalPremium ?? '').trim()))" type="warning" :closable="false" show-icon title="Complete 100% Premium in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; (!Array.isArray(selectedPayload.reinsurers) || !selectedPayload.reinsurers.length || selectedPayload.reinsurers.some(row =&gt; !String(row?.sharePct ?? '').trim()))))" type="warning" :closable="false" show-icon title="Add at least one Reinsurer and complete Order hereon for every Reinsurer in the case before generating a Cover Note or Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (!isStandardCgl(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; (!Array.isArray(selectedPayload.sumInsured) || !selectedPayload.sumInsured.length || selectedPayload.sumInsured.some(row =&gt; !String(row?.category ?? '').trim()))))" type="warning" :closable="false" show-icon title="Add at least one Sum Insured entry and complete Interest insured for every entry before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (!isStandardCgl(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; (!Array.isArray(selectedPayload.sumInsured) || !selectedPayload.sumInsured.length || selectedPayload.sumInsured.some(row =&gt; !Number.isFinite(Number(row?.amount)) || Number(row?.amount) &lt;= 0))))" type="warning" :closable="false" show-icon title="Enter an Amount greater than 0 for every Sum Insured entry before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (!isStandardCgl(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; selectedSumInsuredIssues.some(issue =&gt; issue.kind === 'location')))" type="warning" :closable="false" show-icon title="Assign every Sum Insured entry to a valid Location and add at least one entry for every Location before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; (!isStandardCgl(selectedPayload) &amp;&amp; selectedPayload.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; selectedSumInsuredIssues.some(issue =&gt; issue.kind === 'duplicate')))" type="warning" :closable="false" show-icon title="Use unique Interest insured names within each Location or the Facility items before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; !String(selectedPayload.lossAdvisedDate ?? '').trim()))" type="warning" :closable="false" show-icon title="Complete the Loss Record advised date in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; !String(selectedPayload.lossRecordYears ?? '').trim()))" type="warning" :closable="false" show-icon title="Complete Past year(s) in the Loss Record section of the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; Array.isArray(selectedPayload.lossRecord) &amp;&amp; selectedPayload.lossRecord.some(row =&gt; !String(row?.date ?? '').trim())))" type="warning" :closable="false" show-icon title="Complete Date of Loss for every Loss Record entry in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; Array.isArray(selectedPayload.lossRecord) &amp;&amp; selectedPayload.lossRecord.some(row =&gt; !String(row?.cause ?? '').trim())))" type="warning" :closable="false" show-icon title="Complete Cause for every Loss Record entry in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; Array.isArray(selectedPayload.lossRecord) &amp;&amp; selectedPayload.lossRecord.some(row =&gt; !String(row?.lossPaid ?? '').trim())))" type="warning" :closable="false" show-icon title="Complete Loss Amount for every Loss Record entry in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; !placingRulesEnabled(selectedPayload) &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; ['QS', 'XOL'].includes(String(selectedPayload.reinsuranceStructure || '').trim()) &amp;&amp; Array.isArray(selectedPayload.reinsurers) &amp;&amp; selectedPayload.reinsurers.some(row =&gt; !String(row?.name ?? '').trim())))" type="warning" :closable="false" show-icon title="Complete the Reinsurer name for every Schedule of Security entry in the case before generating a Cover Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; missingDebitPaymentTerms(selectedPayload)))" type="warning" :closable="false" show-icon title="Complete valid Payment Terms Days (an integer of at least 15) for every Reinsurer, using the Case default when needed, before generating a Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; missingDebitInstallmentBaseDates(selectedPayload)))" type="warning" :closable="false" show-icon title="Add at least one installment and complete a valid Payment Base Date for every installment before generating a Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; missingDebitInstallmentPaymentTerms(selectedPayload)))" type="warning" :closable="false" show-icon title="Complete valid Payment Terms Days (an integer of at least 15) for every Reinsurer in every installment before generating a Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; missingDebitInstallmentAllocation(selectedPayload)))" type="warning" :closable="false" show-icon title="Complete Premium or Ratio for every installment before generating a Debit Note."></el-alert>
                      <el-alert v-if="!isQsWordCase &amp;&amp; ((!selectedPayload.parentTwRef &amp;&amp; !missingDebitInstallmentAllocation(selectedPayload) &amp;&amp; invalidDebitInstallmentAllocation(selectedPayload)))" type="warning" :closable="false" show-icon title="Use a Premium or Ratio greater than 0 for every installment before generating a Debit Note."></el-alert>
                      <p class="document-help">{{ selectedPayload.parentTwRef ? (endorsementNoteKind && selectedCase.status !== 'draft' ? `Endorsement and ${endorsementNoteKind === 'credit' ? 'Credit' : 'Debit'} Note are available as Word documents. Export to PDF in Word if needed.` : 'Endorsement is available as a Word document. Export to PDF in Word if needed.') : 'Cover Note and Debit Note are available after Announce assigns the TW Reference.' }}</p>
                    </section>

                    <GeneratedWordDocuments v-if="isQsWordCase" :files="generatedWordFiles" :history="generatedWordHistory" :issues="generatedWordIssues" :busy="Boolean(documentGenerating) || documentsLoading" :format-date="formatDateTime" :format-size="formatFileSize" @download="downloadCaseDocument" />

                    <section class="overview-card">
                      <div class="section-heading">
                        <div><h2>Placement documents</h2><p>Evidence used for placement review and Announce readiness</p></div>
                        <el-button class="secondary-button" :loading="documentsLoading" @click="loadCaseDocuments">Refresh</el-button>
                      </div>
                      <el-alert :title="documentReadinessText" :type="documentCoverage.ready ? 'success' : 'warning'" :closable="false" show-icon></el-alert>
                      <el-alert v-if="selectedCase.status === 'draft' && selectedAnnounceIssues.length" class="case-readiness-alert" :title="`Complete ${selectedAnnounceIssues.length} required case fields before Announce.`" :description="selectedAnnounceIssues.join(', ')" type="warning" :closable="false" show-icon></el-alert>
                      <div class="document-summary">
                        <article><span>{{ selectedPayload.parentTwRef ? 'Endorsement' : 'Offer Slip' }}</span><strong>{{ documentCoverage.offer ? 'Available' : 'Missing' }}</strong></article>
                        <article><span>Reinsurer coverage</span><strong>{{ (documentCoverage.covered || []).length }} / {{ (documentCoverage.required || []).length }}</strong></article>
                        <article><span>Announce readiness</span><strong>{{ documentCoverage.ready ? 'Ready' : 'Not ready' }}</strong></article>
                      </div>
                    </section>

                    <section class="overview-card">
                      <div class="section-heading">
                        <div><h2>Signed Slip reminder</h2><p>Tracked separately from Announce evidence. Confirmation E-mail does not complete this follow-up.</p></div>
                        <span class="status-badge" :class="signedSlipReminder.due ? 'status-reversed' : signedSlipReminder.complete ? 'status-posted' : 'status-draft'">
                          {{ signedSlipReminder.due ? 'Due' : signedSlipReminder.complete ? 'Complete' : 'Tracking' }}
                        </span>
                      </div>
                      <el-alert v-if="!signedSlipReminder.outboundEnabled" title="Internal review only — automated e-mail delivery is not enabled." type="info" :closable="false" show-icon></el-alert>
                      <el-alert v-else :title="propertyScope(selectedPayload) &amp;&amp; !(selectedPayload.reinsurers || []).some(r => /facility|\bpws\b/i.test(r.name || '')) ? 'Daily automatic reminder is enabled. Due notices are sent to the Account Executive and Case Owner.' : 'Daily automatic reminder is enabled. Due notices are sent to the case Account Executive and the supervisor recorded in Personnel.'" type="success" :closable="false" show-icon></el-alert>
                      <dl class="overview-kv" style="margin-top:16px;">
                        <dt>Tracking starts</dt><dd>{{ propertyScope(selectedPayload) &amp;&amp; !(selectedPayload.reinsurers || []).some(r => /facility|\bpws\b/i.test(r.name || '')) ? 30 : 60 }} days after policy effective date</dd>
                        <dt>First reminder date</dt><dd>{{ signedSlipReminder.firstReminderOn || '—' }}</dd>
                        <dt>Review date</dt><dd>{{ signedSlipReminder.today || '—' }}</dd>
                        <dt>Days since effective</dt><dd>{{ signedSlipReminder.daysSinceEffective === null ? '—' : signedSlipReminder.daysSinceEffective }}</dd>
                        <dt>Repeat cadence</dt><dd>Every {{ signedSlipReminder.cadenceDays || 7 }} days while Signed Slips remain missing</dd>
                      </dl>
                      <div v-if="selectedReinsurers.length && (signedSlipReminder.missing || []).length" class="coverage-list" style="margin-top:16px;">
                        <div v-for="name in signedSlipReminder.missing" :key="'signed-missing-' + name"><span>{{ displayReinsurerName(name) }}</span><span class="status-badge status-draft">Signed Slip missing</span></div>
                      </div>
                      <p v-else-if="selectedReinsurers.length" class="document-help">Every named reinsurer has a stored Reinsurer Signed Slip.</p>
                      <p v-else class="document-help">Add at least one named reinsurer before Signed Slip tracking can be completed.</p>
                      <p v-if="!signedSlipReminder.eligibleStatus" class="document-help">The reminder timer becomes actionable after the case is Announced.</p>
                    </section>

                    <section class="overview-card">
                      <div class="section-heading"><div><h2>Stored evidence</h2><p>Checked documents are included in the current readiness review.</p></div><span class="pending-badge">{{ caseDocuments.length }} files</span></div>
                      <el-table :data="caseDocuments" empty-text="No placement documents uploaded yet." class="document-table" row-key="id">
                        <el-table-column label="Use" width="72" align="center"><template #default="{ row }"><el-checkbox v-model="row.is_selected" :disabled="documentsSaving || !can('documents.write') || propertyScope(selectedPayload) && Boolean(selectedCase?.announcedAt || selectedCase?.twRef) && row.is_selected" aria-label="Use this document" @change="toggleDocumentSelection(row, $event)"></el-checkbox></template></el-table-column>
                        <el-table-column label="Document" min-width="270"><template #default="{ row }"><div class="document-name"><strong>{{ row.filename }}</strong><span>{{ documentKindLabel(row.kind) }} · {{ formatFileSize(row.byte_size) }}</span></div></template></el-table-column>
                        <el-table-column label="Reinsurer coverage" min-width="220"><template #default="{ row }"><span v-if="row.kind === 'offer'">All placement terms</span><span v-else>{{ (row.reinsurers || []).map(displayReinsurerName).join(', ') || '—' }}</span></template></el-table-column>
                        <el-table-column label="Uploaded" min-width="175"><template #default="{ row }">{{ formatDateTime(row.uploaded_at) }}</template></el-table-column>
                        <el-table-column label="Action" width="155"><template #default="{ row }"><el-button text class="table-action" @click="downloadCaseDocument(row)">Download</el-button><el-button v-if="can('documents.write')" text class="table-action danger-action" :disabled="documentsSaving" @click="deleteCaseDocument(row)">Delete</el-button></template></el-table-column>
                      </el-table>
                    </section>
                  </div>

                  <div class="overview-stack">
                    <section v-if="can('documents.write')" class="overview-card document-upload-card">
                      <h2>Upload Evidence</h2>
                      <p class="document-help">Supported: PDF, DOCX, PNG, JPG, EML, MSG, XLSX and XLS. Maximum 30 MB per file.</p>
                      <el-form label-position="top">
                        <el-form-item label="Document type">
                          <el-select v-model="documentForm.kind" @change="onDocumentKindChange">
                            <el-option v-if="selectedPayload.reinsuranceStructure === 'FACILITY'" label="Facility attachment" value="facility_attachment"></el-option>
                            <el-option :label="selectedPayload.parentTwRef ? 'Endorsement' : 'Offer Slip'" value="offer"></el-option>
                            <el-option label="Reinsurer Signed Slip" value="signed"></el-option>
                            <el-option label="Reinsurer Confirmation E-mail" value="confirmation"></el-option>
                          </el-select>
                        </el-form-item>
                        <el-form-item v-if="!['offer', 'facility_attachment'].includes(documentForm.kind)" :label="documentForm.kind === 'signed' ? 'Signed by reinsurer(s)' : 'Confirmed by reinsurer(s)'" required>
                          <el-select v-model="documentForm.reinsurers" multiple collapse-tags collapse-tags-tooltip placeholder="Select reinsurer(s)">
                            <el-option v-for="row in selectedReinsurers" :key="row.key" :label="row.label" :value="row.key"></el-option>
                          </el-select>
                        </el-form-item>
                        <el-form-item label="File" required>
                          <el-upload drag action="#" :auto-upload="false" :limit="1" accept=".pdf,.docx,.png,.jpg,.jpeg,.eml,.msg,.xlsx,.xls" :file-list="documentFileList" :on-change="onDocumentFileChange" :on-remove="onDocumentFileRemove">
                            <div class="el-upload__text">Drop a file here or <em>select file</em></div>
                            <template #tip><div class="el-upload__tip">The uploaded file is automatically selected for the current review.</div></template>
                          </el-upload>
                        </el-form-item>
                        <el-button class="primary-button document-upload-button" :loading="documentsSaving" @click="uploadCaseDocument">Upload Evidence</el-button>
                      </el-form>
                    </section>

                    <section class="overview-card">
                      <h2>Coverage by reinsurer</h2>
                      <div v-if="selectedReinsurers.length" class="coverage-list">
                        <div v-for="row in selectedReinsurers" :key="'coverage-' + row.key"><span>{{ row.label }}</span><span class="status-badge" :class="(documentCoverage.covered || []).includes(row.key) ? 'status-posted' : 'status-draft'">{{ (documentCoverage.covered || []).includes(row.key) ? 'Covered' : 'Missing' }}</span></div>
                      </div>
                      <p v-else class="document-help">Add at least one named reinsurer in Schedule of Security before completing the Announce evidence check.</p>
                    </section>


                  </div>
                </div>
              </template>

              <template v-else-if="caseDetailTab === 'soa' && selectedCase">
                <div class="overview-stack">
                  <section class="overview-card">
                    <div class="section-heading">
                      <div><span class="pending-badge">Case statement</span><h2>Statement of Account — {{ displayTwRef(selectedCase, 'Draft') }}</h2><p>Settlement changes are made only from the consolidated Accounting ledger.</p></div>
                      <div><span class="status-badge" :class="'status-' + selectedCase.status">{{ statusLabel(selectedCase.status) }}</span><el-button v-if="roleCan('cases.write') && ['posted', 'closed'].includes(selectedCase.status)" :disabled="!leaseState.caseToken" class="secondary-button" data-testid="case-edit-references" @click="referenceEditor.open(selectedCase.caseUid)">Edit references</el-button></div>
                    </div>
                    <dl class="overview-kv" style="margin-bottom:18px;">
                      <dt>Statement No.</dt><dd>{{ selectedPayload.statementNo || '—' }}</dd>
                      <dt>Reinsurer Ref.</dt><dd><div v-for="(row,index) in selectedPayload.reinsurers || []" :key="'soa-reference-' + index">{{ row.name || '—' }}: {{ row.settlementRef || '—' }}</div></dd>
                      <dt>Currency</dt><dd>{{ selectedPayload.currency || '—' }}</dd>
                      <dt>Transactions</dt><dd>{{ selectedCaseTransactions.length }}</dd>
                    </dl>
                    <div class="overview-table-wrap">
                      <el-table :data="selectedCaseTransactions" row-key="key" empty-text="Premium transactions are created at Announce, including all installments. Production confirms performance without creating duplicate transactions.">
                        <el-table-column prop="txNo" label="Transaction no." min-width="210">
                          <template #default="{ row }"><strong>{{ row.displayTxNo }}</strong><el-tag v-if="row.reversed" size="small" type="danger" effect="plain" style="margin-left:6px;">Reversed</el-tag><el-tag v-if="row.isReversalEntry" size="small" type="warning" effect="plain" style="margin-left:6px;">Reversal entry</el-tag></template>
                        </el-table-column>
                        <el-table-column prop="sourceLabel" label="Type" min-width="130"></el-table-column>
                        <el-table-column label="Reinsurer allocation" min-width="200"><template #default="{row}">{{ row.reinsurerName||row.reinsurer||'—' }}</template></el-table-column>
                        <el-table-column prop="legType" label="Leg" min-width="140"><template #default="{ row }">{{ row.legType }}<br><small>{{ row.paymentDirection }}</small></template></el-table-column>
                        <el-table-column prop="displayParty" label="Reinsurer / R/I Broker / Cedant" min-width="240"></el-table-column>
                        <el-table-column prop="displayLabel" label="Recipient" min-width="320"></el-table-column>
                        <el-table-column label="Amount" min-width="150" align="right"><template #default="{ row }">{{ selectedPayload.currency || '—' }} {{ selectedMoney(row.amount, selectedPayload.currency) }}</template></el-table-column>
                        <el-table-column label="Reconciliation Ref" min-width="180"><template #default="{ row }">{{ row.reconciliationRef || '—' }}</template></el-table-column>
                        <el-table-column label="Settlement" width="130"><template #default="{ row }"><el-tag :type="{ settled: 'success', partial: 'warning', open: 'info', not_tracked: 'info' }[row.settlement] || 'info'" effect="plain">{{ { settled: 'Settled', partial: 'Partial', open: 'Open', pending_confirmation: 'Awaiting confirmation', not_tracked: 'Not tracked' }[row.settlement] || 'Open' }}</el-tag></template></el-table-column>
                      </el-table>
                    </div>
                  </section>
                </div>
              </template>

              <template v-else-if="caseDetailTab === 'claims' && selectedCase">
                <div class="overview-stack" v-skeleton="{ on: claimsLoading, rows: 5 }">
                  <section class="overview-card">
                    <div class="section-heading">
                      <div><span class="pending-badge">Policy-period record</span><h2>Claims — {{ claimsState.rootTwRef || 'Draft' }}</h2><p>Claims are stored once on the root case and remain the same from every endorsement view.</p></div>
                      <span class="status-badge" :class="'status-' + claimsState.rootStatus">{{ statusLabel(claimsState.rootStatus) }}</span>
                    </div>
                    <el-alert v-if="!claimsState.rootTwRef" title="This case has not been Announced yet. Claims can be recorded after a TW Reference is assigned." type="info" :closable="false" show-icon></el-alert>
                    <dl v-else class="overview-kv">
                      <dt>Root TW Reference</dt><dd>{{ claimsState.rootTwRef }}</dd>
                      <dt>{{ claimCurrencyScope(selectedPayload) ? 'Case currency' : 'Currency' }}</dt><dd>{{ claimsState.currency || '—' }}</dd>
                      <dt>Allocation rule</dt><dd>Policy / endorsement effective on the Date of Loss; the source is retained with each obligation.</dd>
                    </dl>
                    <div v-if="claimCurrencyTotals.length" class="review-list"><div v-for="total in claimCurrencyTotals" :key="total.currency"><strong>{{ total.currency || '—' }}</strong><span>Outstanding Reserve {{ formatMoney(total.reserve, total.currency) }} · Claim obligations {{ formatMoney(total.obligations, total.currency) }}</span></div></div>
                  </section>

                  <section v-if="claimsState.actions?.canWrite && can('cases.write')" class="overview-card">
                    <div class="section-heading"><div><h2>Add claim</h2><p>Enter the Date of Loss and initial Outstanding Reserve. The reserve can be updated later.</p></div></div>
                    <el-form label-position="top" class="form-grid">
                      <el-form-item label="Claim / Loss No."><el-input v-model="claimForm.lossNo" maxlength="160"></el-input></el-form-item>
                      <el-form-item label="Date of Loss" required><DraftDate :relaxed="relaxedDraft" v-model="claimForm.dateOfLoss" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD" style="width:100%"></DraftDate></el-form-item>
                      <el-form-item v-if="claimCurrencyScope(selectedPayload)" label="Claim currency" required><el-select v-model="claimForm.currency"><el-option v-for="currency in ALL_CURRENCIES" :key="currency" :label="currency" :value="currency" /></el-select></el-form-item>
                      <el-form-item label="Outstanding Reserve" required><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="claimForm.outstandingReserve" :controls="false" style="width:100%"></DraftNumber></el-form-item>
                      <el-form-item label="Cause of Loss" class="full-width"><el-input v-model="claimForm.causeOfLoss" type="textarea" :rows="3" maxlength="2000"></el-input></el-form-item>
                    </el-form>
                    <el-button class="primary-button" :loading="claimsSaving" @click="createClaim">Add claim</el-button>
                  </section>

                  <section v-if="!(claimsState.claims || []).length && claimsState.rootTwRef" class="overview-card overview-empty">
                    <h2>No claims recorded</h2><p>This policy period does not yet have a Claim record.</p>
                  </section>

                  <section v-for="claim in claimsState.claims || []" :key="'claim-' + claim.id" class="overview-card">
                    <div class="section-heading">
                      <div><span class="pending-badge">Claim #{{ claim.id }}</span><h2>{{ claim.lossNo || ('Claim #' + claim.id) }}</h2><p>{{ claim.dateOfLoss || 'Date of loss not recorded' }} · {{ claim.causeOfLoss || 'Cause of loss not recorded' }}</p></div>
                      <el-button v-if="claimsState.actions?.canWrite && can('cases.write')" class="secondary-button" :disabled="claimsSaving" @click="openClaimPayment(claim)">Add claim obligation</el-button>
                      <el-button v-if="claimsState.actions?.canWrite && can('cases.write')" class="secondary-button" :disabled="claimsSaving" @click="updateClaimLossDate(claim)">Change Date of Loss</el-button>
                      <el-button v-if="claimsState.actions?.canWrite && can('cases.write')" class="secondary-button" :disabled="claimsSaving" @click="updateClaimCause(claim)">Change Cause of Loss</el-button>
                      <el-button v-if="claimsState.actions?.canWrite && can('cases.write') && claimCurrencyScope(selectedPayload)" class="secondary-button" :disabled="claimsSaving" @click="openClaimCurrency(claim)">Change currency</el-button>
                    </div>
                    <dl class="overview-kv" style="margin-bottom:18px;">
                      <dt>Cumulative claim obligations</dt><dd>{{ claim.currency || claimsState.currency || '—' }} {{ formatMoney(claimTotalPaid(claim), claim.currency || claimsState.currency) }}</dd>
                      <dt>Outstanding Reserve</dt>
                      <dd>
                        <DraftNumber :relaxed="relaxedDraft" v-sync-input-number-aria :formatter="formatMoneyInput" :parser="parseMoneyInput" v-if="claimsState.actions?.canWrite && can('cases.write')" v-model="claim.outstandingReserve" :controls="false" :disabled="claimsSaving" @change="updateClaimReserve(claim)" style="width:220px"></DraftNumber>
                        <span v-else>{{ claim.currency || claimsState.currency || '—' }} {{ formatMoney(claim.outstandingReserve, claim.currency || claimsState.currency) }}</span>
                      </dd>
                    </dl>
                    <details v-if="claim.lossDateHistory?.length" class="overview-card">
                      <summary>Date of Loss history</summary>
                      <p v-for="(change, index) in claim.lossDateHistory" :key="index">{{ change.before }} → {{ change.after }} · {{ change.changedAt }} · {{ change.changedByName || change.changedBy }} · {{ change.reason }}</p>
                    </details>
                    <details v-if="claim.causeHistory?.length" class="overview-card">
                      <summary>Cause of Loss history</summary>
                      <p v-for="(change, index) in claim.causeHistory" :key="index">{{ change.before || '—' }} → {{ change.after || '—' }} · {{ change.changedAt }} · {{ change.changedByName || change.changedBy }}</p>
                    </details>
                    <details v-if="claim.currencyHistory?.length" class="overview-card">
                      <summary>Claim currency history</summary>
                      <p v-for="(change, index) in claim.currencyHistory" :key="index">{{ change.before }} → {{ change.after }} · {{ change.changedAt }} · {{ change.changedByName || change.changedBy }} · {{ change.reason }}</p>
                    </details>
                    <div class="overview-table-wrap">
                      <el-table :data="claim.payments || []" row-key="id" empty-text="No claim obligations recorded.">
                        <el-table-column prop="date" label="Obligation date" min-width="140"><template #default="{ row }">{{ row.date || '—' }}</template></el-table-column>
                        <el-table-column label="Amount" min-width="170" align="right"><template #default="{ row }">{{ claim.currency || claimsState.currency || '—' }} {{ formatMoney(row.amount, claim.currency || claimsState.currency) }}</template></el-table-column>
                        <el-table-column prop="dueDate" label="Due date (fixed)" min-width="140" /><el-table-column label="Split version" min-width="160"><template #default="{row}">{{ row.splitSource?.twRef || '—' }}</template></el-table-column><el-table-column prop="note" label="Note" min-width="200" /><el-table-column v-if="can('cases.write')" label="Action" min-width="150"><template #default="{row}"><el-button v-if="row.canCorrect" text type="primary" @click="openClaimPayment(claim,row)">Correct obligation</el-button><small v-else>Adjustment required</small></template></el-table-column>
                      </el-table>
                    </div>
                  </section>
                </div>
              </template>

              <template v-else-if="caseDetailTab === 'endorsements' && selectedCase">
                <section class="overview-card" v-skeleton="{ on: workflowLoading, rows: 4 }">
                  <div class="section-heading">
                    <div><h2>Endorsement chain</h2><p>Only the latest Announced or Confirmed case can create the next endorsement.</p></div>
                    <el-button v-if="caseWorkflow?.actions?.canCreateEndorsement && can('cases.write') && caseEntryAllowed(selectedPayload)" class="primary-button" :loading="workflowSaving" @click="createEndorsement">Create endorsement</el-button>
                  </div>
                  <div v-if="(caseWorkflow?.chain || []).length" class="overview-table-wrap">
                    <table class="overview-table workflow-table"><thead><tr><th>Reference</th><th>Kind</th><th>Status</th><th>Effective date</th><th>Updated</th></tr></thead><tbody>
                      <tr v-for="row in caseWorkflow.chain" :key="row.caseUid" @click="viewWorkflowCase(row)">
                        <td>{{ displayTwRef(row, 'Draft · not assigned') }}</td><td>{{ row.caseKind === 'endorsement' ? 'Endorsement' : 'Original' }}</td><td><span class="status-badge" :class="'status-' + row.status">{{ statusLabel(row.status) }}</span></td><td>{{ row.endoEffectiveDate || formatPolicyDateTime(row.policyFrom, row.policyFromTime) }}</td><td>{{ formatDateTime(row.updatedAt) }}</td>
                      </tr>
                    </tbody></table>
                  </div>
                  <el-empty v-else description="No endorsement chain available"></el-empty>
                  <el-alert v-if="caseWorkflow && !caseWorkflow.actions.canCreateEndorsement && caseWorkflow.latestCaseUid !== selectedCase.caseUid" class="case-readiness-alert" title="A newer endorsement exists. Open the latest row to continue the chain." type="info" :closable="false" show-icon></el-alert>
                </section>
              </template>

              <template v-else-if="caseDetailTab === 'history' && selectedCase">
                <CaseHistory :case-uid="selectedCase.caseUid" :row-version="selectedCase.rowVersion" />
              </template>

              <template v-else-if="caseDetailTab === 'reminders' && selectedCase">
                <div class="overview-stack" v-skeleton="{ on: remindersLoading, rows: 4 }">
                  <section class="overview-card">
                    <div class="section-heading">
                      <div><span class="pending-badge">Automated reminders</span><h2>Reminders — {{ displayTwRef(selectedCase, 'Draft') }}</h2><p>Signed Slip reminders run every day at 09:00 and payment reminders at 09:30 (Taiwan time) for Announced and Confirmed cases.</p></div>
                      <el-button class="secondary-button" :loading="remindersLoading" @click="loadCaseReminders">Refresh</el-button>
                    </div>
                    <el-alert v-if="caseReminders && !caseReminders.emailEnabled" type="warning" :closable="false" show-icon title="Reminder e-mail is not enabled on the VM" description="Financial reminders are requested but delivery is waiting for SMTP configuration. The stored preview shows the reminder content."></el-alert>
                  </section>
                  <section class="overview-card">
                    <div class="section-heading"><div><h2>Signed Slip reminders</h2><p v-if="propertyScope(selectedPayload) &amp;&amp; !(selectedPayload.reinsurers || []).some(r => /facility|\bpws\b/i.test(r.name || ''))">Sent to the Account Executive and Case Owner while Reinsurer Signed Slips remain missing (from day 30, then every 7 days).</p><p v-else>Sent to the Account Executive and the Account Executive's supervisor while Reinsurer Signed Slips remain missing (from day 60, then every 7 days).</p></div></div>
                    <div class="overview-table-wrap">
                      <el-table :data="caseReminders ? caseReminders.signedSlip : []" row-key="id" empty-text="No Signed Slip reminders for this case.">
                        <el-table-column prop="alertOn" label="Date" width="120"></el-table-column>
                        <el-table-column label="Status" width="170"><template #default="{ row }"><el-tag :type="reminderStatusType(row.status)" effect="plain">{{ reminderStatusLabel(row.status) }}</el-tag></template></el-table-column>
                        <el-table-column label="Missing Signed Slips" min-width="220"><template #default="{ row }">{{ (row.missingReinsurers || []).join(', ') || '—' }}</template></el-table-column>
                        <el-table-column label="Recipients" min-width="260"><template #default="{ row }">{{ (row.recipients || []).join(', ') }}</template></el-table-column>
                        <el-table-column label="" width="110" align="right"><template #default="{ row }"><el-button link type="primary" @click="openReminderPreview(row)">Preview</el-button></template></el-table-column>
                      </el-table>
                    </div>
                  </section>
                  <section class="overview-card">
                    <div class="section-heading"><div><h2>Payment reminders</h2><p>Sent to the Account Executive, the Account Executive's supervisor and Finance: on each Accounting reminder date, on the actual due date, then every 7 days while overdue.</p></div></div>
                    <div class="overview-table-wrap">
                      <el-table :data="caseReminders ? caseReminders.payment : []" row-key="id" empty-text="No payment reminders for this case.">
                        <el-table-column prop="alertDate" label="Date" width="120"></el-table-column>
                        <el-table-column prop="alertLabel" label="Reminder" width="140"></el-table-column>
                        <el-table-column label="Status" width="170"><template #default="{ row }"><el-tag :type="reminderStatusType(row.status)" effect="plain">{{ reminderStatusLabel(row.status) }}</el-tag></template></el-table-column>
                        <el-table-column label="Recipients" min-width="300"><template #default="{ row }">{{ (row.recipients || []).join(', ') }}</template></el-table-column>
                        <el-table-column label="" width="110" align="right"><template #default="{ row }"><el-button link type="primary" @click="openReminderPreview(row)">Preview</el-button></template></el-table-column>
                      </el-table>
                    </div>
                  </section>
                  <section class="overview-card">
                    <div class="section-heading"><div><h2>Configuration errors</h2><p>A reminder was due but nothing was sent because contact details are incomplete (Account Executive, supervisor or Finance e-mail). Fix them in Personnel &amp; Accounts.</p></div></div>
                    <div class="overview-table-wrap">
                      <el-table :data="caseReminders ? caseReminders.configurationErrors : []" empty-text="No configuration errors.">
                        <el-table-column prop="alertDate" label="Date" width="120"></el-table-column>
                        <el-table-column label="Reminder" width="160"><template #default="{ row }">{{ row.reminder === 'payment' ? 'Payment' + (row.alertKind ? ' · ' + paymentReminderLabel(row.alertKind) : '') : 'Signed Slip' }}</template></el-table-column>
                        <el-table-column label="Problem" min-width="360"><template #default="{ row }">{{ displayAccountExecutiveText(row.error) }}</template></el-table-column>
                      </el-table>
                    </div>
                  </section>
                  <el-dialog v-model="reminderPreviewVisible" title="Reminder preview" width="760px" class="master-dialog">
                    <template v-if="reminderPreview">
                      <dl class="overview-kv" style="margin-bottom:12px;">
                        <dt>Subject</dt><dd>{{ reminderPreview.subject || '—' }}</dd>
                        <dt>Recipients</dt><dd>{{ (reminderPreview.recipients || []).join(', ') }}</dd>
                        <dt>Status</dt><dd>{{ reminderStatusLabel(reminderPreview.status) }}<span v-if="reminderPreview.error || reminderPreview.errorMessage"> · {{ displayAccountExecutiveText(reminderPreview.error || reminderPreview.errorMessage) }}</span></dd>
                      </dl>
                      <iframe class="reminder-preview-frame" sandbox="" :srcdoc="reminderPreview.bodyHtml || ''" title="E-mail preview" style="width:100%;height:360px;border:1px solid var(--border-subtle, #ddd);border-radius:8px;background:#fff;"></iframe>
                    </template>
                  </el-dialog>
                </div>
              </template>

              <section v-else class="overview-card overview-empty">
                <h2>{{ caseDetailTabLabel }}</h2><p>This case-detail tab will be converted from the development site in a later milestone.</p>
              </section>
            </div>

            <el-dialog v-model="paymentDialogVisible" class="review-dialog" width="min(620px, 94vw)" :close-on-click-modal="false">
              <template #header><div class="review-heading"><span class="pending-badge">Claim receivable / payable</span><h2>Record claim obligation</h2><p>This creates Claim Leg 1/2 receivable and payable transactions. Record actual cash receipts and payments separately in Accounting. Unprocessed obligations can be corrected with a reason. Obligations with receipt/payment history require a separate adjustment. Due dates follow the applicable Accounting rule.</p><p>Claim deadlines follow the applicable Accounting rule. Swiss CGL claims are due 15 calendar days after system creation in Taiwan, with reminders 7 days before, on the due date, then every 7 days while a balance remains. Full receipts and payments settle automatically; partial entries keep the original deadline.</p></div></template>
              <el-form label-position="top">
                <el-form-item label="Obligation date" required><DraftDate :relaxed="relaxedDraft" v-model="paymentForm.date" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD" style="width:100%"></DraftDate></el-form-item>
                <el-form-item label="Amount" required><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="paymentForm.amount" :controls="false" style="width:100%"></DraftNumber><div class="document-help">A non-zero negative amount may be used as an offsetting correction.</div></el-form-item>
                <el-form-item label="Note"><el-input v-model="paymentForm.note" maxlength="1000"></el-input></el-form-item><el-form-item v-if="paymentForm.paymentId != null" label="Correction reason" required><el-input v-model="paymentForm.reason" type="textarea" maxlength="1000" /></el-form-item>
              </el-form>
              <template #footer><el-button @click="paymentDialogVisible = false">Cancel</el-button><el-button class="primary-button" :loading="claimsSaving" @click="recordClaimPayment">Record obligation</el-button></template>
            </el-dialog>

            <el-dialog v-model="claimCurrencyDialogVisible" class="review-dialog" width="min(520px, 94vw)" :close-on-click-modal="false">
              <template #header><h2>Change Claim currency</h2></template>
              <el-form label-position="top">
                <el-form-item label="Claim currency" required><el-select v-model="claimCurrencyForm.currency"><el-option v-for="currency in ALL_CURRENCIES" :key="currency" :label="currency" :value="currency" /></el-select></el-form-item>
                <el-form-item v-if="claimCurrencyForm.hasPayments" label="Correction reason" required><el-input v-model="claimCurrencyForm.reason" type="textarea" maxlength="1000" /></el-form-item>
                <p v-if="claimCurrencyForm.hasPayments" class="document-help">Existing amounts are not converted. Finance review batches must be cancelled before changing the currency; a Claim with receipt, payment, offset or settlement history is locked.</p>
              </el-form>
              <template #footer><el-button @click="claimCurrencyDialogVisible = false">Cancel</el-button><el-button class="primary-button" :loading="claimsSaving" @click="saveClaimCurrency">Save</el-button></template>
            </el-dialog>

            <el-dialog v-model="accountingDialogVisible" class="review-dialog" width="min(620px, 94vw)" :close-on-click-modal="false">
              <template #header><div class="review-heading"><span class="pending-badge">Non-blocking record</span><h2>Record Accounting notification</h2><p>Select the Accounting staff member who was notified. This does not change case status.</p></div></template>
              <el-form label-position="top">
                <el-form-item label="Accounting recipient" required><el-select v-model="accountingForm.accountingPersonnelId" filterable placeholder="Select staff"><el-option v-for="row in caseWorkflow?.accountingStaff || []" :key="'accounting-' + row.id" :label="row.name" :value="row.id"></el-option></el-select></el-form-item>
                <el-form-item label="Note"><el-input v-model="accountingForm.note" type="textarea" :rows="4" maxlength="2000" show-word-limit placeholder="Optional context"></el-input></el-form-item>
              </el-form>
              <template #footer><el-button class="secondary-button" :disabled="workflowSaving" @click="accountingDialogVisible = false">Cancel</el-button><el-button class="primary-button" :loading="workflowSaving" @click="saveAccountingNotification">Record notification</el-button></template>
            </el-dialog>

            <el-dialog v-model="announceDialogVisible" class="review-dialog announce-dialog" width="min(820px, 94vw)" :close-on-click-modal="false" :close-on-press-escape="!announcing" :show-close="!announcing">
              <template #header><div class="review-heading"><span class="pending-badge">Final placement review</span><h2>Review before Announce</h2><p>Announce assigns the permanent TW Reference and records this case as Announced.</p></div></template>
              <template v-if="overseaEnabled(selectedPayload)"><OverseaBusinessSummary :payload="selectedPayload" /><OverseaBrokerEvidence :endorsement="!!selectedPayload.parentTwRef" :documents="caseDocuments" :coverage="documentCoverage" :loading="documentsLoading" :saving="documentsSaving || announcing" :writable="can('documents.write')" :can-delete="selectedCase.status === 'draft'" v-model:kind="documentForm.kind" :file-list="documentFileList" @file-change="onDocumentFileChange" @file-remove="onDocumentFileRemove" @upload="uploadCaseDocument" @select="toggleDocumentSelection" @download="downloadCaseDocument" @delete="deleteCaseDocument" /><el-checkbox v-model="announceConfirmed" class="announce-attestation" :disabled="!documentCoverage.ready || documentsSaving || documentsLoading">我已確認國外 RI Broker 的 Note 對應本案，且 Brokerage 金額及實際收付款日期正確。</el-checkbox></template>
              <template v-else>
              <el-alert title="There is no second-person reviewer in Phase 1. Check the case and selected evidence carefully before continuing." type="warning" :closable="false" show-icon></el-alert>
              <el-alert v-if="selectedSumInsuredWarning" class="sum-limit-warning" type="warning" :closable="false" show-icon title="Total Sum Insured differs from Limit of Liability" :description="selectedSumInsuredWarning.message"></el-alert>
              <section class="review-section">
                <h3>Case summary</h3>
                <p v-if="requiresManualTwRef(selectedPayload)">TW Ref. (for AUW): <strong>{{ selectedPayload.manualTwRef || '—' }}</strong></p>
                <dl class="review-grid">
                  <div><dt>Original insured</dt><dd>{{ selectedPayload.originalInsured || '—' }}</dd></div>
                  <div><dt>Reinsured</dt><dd>{{ selectedPayload.reinsured || '—' }}</dd></div>
                  <div><dt>Currency</dt><dd>{{ selectedPayload.currency || '—' }}</dd></div>
                  <div><dt>Effective date</dt><dd>{{ formatPolicyDateTime(selectedPayload.policyFrom, selectedPayload.policyFromTime) }}</dd></div>
                </dl>
              </section>
              <section class="review-section">
                <div class="review-section-heading"><h3>Reinsurers</h3><span>Total order: {{ formatShare(selectedOverview.totalOrderHereon) }}%</span></div>
                <div class="review-list"><div v-for="(row,index) in selectedPayload.reinsurers || []" :key="'announce-reinsurer-' + index"><strong>{{ row.name || '—' }}</strong><span>{{ formatShare(row.sharePct) }}%</span></div></div>
              </section>
              <section class="review-section">
                <div class="review-section-heading"><h3>Premium calculation</h3><span>{{ selectedPayload.currency || '—' }}</span></div>
                <div class="calculation-list">
                  <div class="calculation-row"><span>Ceded premium</span><strong>{{ selectedMoney(selectedOverview.legs.cedantPremium, selectedPayload.currency) }}</strong></div>
                  <div v-if="!overseaEnabled(selectedPayload)" class="calculation-row"><span>{{ selectedOverview.legLabels.leg1 }}</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg1, selectedPayload.currency) }}</strong></div>
                  <div v-if="!overseaEnabled(selectedPayload)" class="calculation-row"><span>{{ selectedOverview.legLabels.leg2 }}</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg2, selectedPayload.currency) }}</strong></div>
                  <div class="calculation-row"><span>Brokerage</span><strong>{{ selectedMoney(selectedOverview.displayLegs.leg3, selectedPayload.currency) }}</strong></div>
                </div>
              </section>
              <section class="review-section">
                <div class="review-section-heading"><h3>Selected evidence</h3><span>{{ (documentCoverage.selected || []).length }} files</span></div>
                <div class="review-list"><div v-for="row in caseDocuments.filter(file => file.is_selected)" :key="'announce-file-' + row.id"><strong>{{ documentKindLabel(row.kind) }}</strong><span>{{ row.filename }}<template v-if="row.kind !== 'offer'"> · {{ (row.reinsurers || []).map(displayReinsurerName).join(', ') }}</template></span></div></div>
              </section>
              <el-checkbox v-model="announceConfirmed" class="announce-attestation">我已確認所選 {{ selectedPayload.parentTwRef ? 'Endorsement' : 'Offer Slip' }} 的委任內容，以及各再保人 Signed Slip 或 Confirmation E-mail 所載的承接、比例與條件均對應本案最新內容。</el-checkbox>
              <el-checkbox v-if="overseaEnabled(draft) && can('cases.announce')" v-model="announceConfirmed" class="announce-attestation">我已確認本案 Brokerage 金額及實際收付款日期。</el-checkbox>
              </template>
              <template #footer><div class="review-footer"><p>{{ selectedPayload.parentTwRef ? 'The endorsement references are derived automatically from Original on successful Announce.' : isPureAuwCase(selectedPayload) ? 'After Announce, the entered AUW reference becomes the only primary TW Reference; no automatic reference is generated.' : 'After Announce, the case receives an automatic TW Reference and can no longer be edited as a Draft.' }}</p><div><el-button class="secondary-button" :disabled="announcing" @click="announceDialogVisible = false">Back to review</el-button><el-button class="primary-button" :loading="announcing" :disabled="!announceConfirmed || !documentCoverage.ready || documentsLoading || documentsSaving" @click="announceSelectedCase">Announce</el-button></div></div></template>
            </el-dialog>
          </template>
          <template v-else-if="activeView === 'case-create'">
            <p v-if="leaseState.caseToken" class="document-help">In use by {{ leaseState.caseHolder }}.</p>
            <el-alert v-if="isEditing && !leaseState.caseToken" type="warning" :closable="false" show-icon title="Operation rights were lost. Your input remains on this page; copy it before reloading."><el-button @click="acquireCurrentCase">Acquire control</el-button></el-alert>
            <el-input v-if="isEditing && !leaseState.caseToken" :model-value="JSON.stringify(draft, null, 2)" type="textarea" :rows="8" readonly aria-label="Copy unsaved case input" />
            <fieldset :inert="isEditing && !leaseState.caseToken" style="border:0;padding:0;margin:0;min-width:0">
            <el-alert v-if="draft.renewalPremiumIssues?.length" title="Some renewal premiums need manual entry." :description="draft.renewalPremiumIssues.map(issue=>issue.label).join(' ')" type="warning" :closable="false" />
            <el-alert v-if="autosaveMessage && relaxedDraft" :title="autosaveMessage" type="success" :closable="false" />
            <el-alert v-if="autosaveError" :title="autosaveError" type="error" :closable="false"><el-button @click="retryAutosave">Retry saving</el-button></el-alert>
            <el-alert v-if="saveMessage" :title="saveMessage" type="success" :closable="false" show-icon></el-alert>
            <el-alert v-if="validationMessage" :title="validationMessage" :type="reviewReady ? 'success' : 'error'" :closable="false" show-icon></el-alert>
            <el-alert v-if="insuranceValidationIssues.length" :title="insuranceValidationIssues.map(issue => issue.label).join(' ')" type="error" :closable="false" show-icon></el-alert>
            <el-alert v-if="editingOriginalStatus === 'posted'" title="You are editing an Announced case. Save preserves Announced status; record the Accounting notification from the case overview when required." type="warning" :closable="false" show-icon></el-alert>
            <el-alert v-if="editingOriginalStatus === 'reversed'" title="Correct the figures and save. The case moves back to Announced; historical and reversal transactions remain, and the corrected cycle is generated only after a future Production close." type="warning" :closable="false" show-icon></el-alert>

            <el-form label-position="top" class="case-form" @pointerdown.capture="autosaveTouch" @keydown.capture="autosaveTouch" @input.capture="autosaveTouch" @change.capture="autosaveTouch" @focusout.capture="autosaveBlur" @submit.prevent>
              <section class="overview-card structure-selection" data-testid="reinsurance-structure-section">
                <div class="form-grid cols-2">
                  <el-form-item label="Reinsurance Type" required :class="{ 'is-required-error': fieldInvalid('reinsuranceStructure') }"><el-select :model-value="draft.reinsuranceStructure" @update:model-value="onStructureSelected" :disabled="isEndorsementDraft" :clearable="facilityStructureAllowed(draft,'')" placeholder="Select"><el-option label="Quota Share" value="QS"></el-option><el-option label="Excess of Loss" value="XOL"></el-option><el-option label="Oversea Business" value="OVERSEA"></el-option><el-option label="Facility" value="FACILITY"></el-option></el-select></el-form-item>
                  <el-form-item label="Insurance Type" required :class="{ 'is-required-error': fieldInvalid('classOfBusiness') }"><el-select :model-value="draft.classOfBusiness" :disabled="isEndorsementDraft" filterable clearable placeholder="Select insurance type" @update:model-value="onClassSelected"><el-option v-for="item in masterOptions('class', draft.classOfBusiness).filter(item => draft.reinsuranceStructure !== 'FACILITY' || item.name === 'Personal Accident')" :key="item.id" :label="item.historical ? item.name + ' (historical)' : (item.code ? item.name + ' · ' + item.code : item.name)" :value="item.name"></el-option></el-select></el-form-item>
                </div>
                <p class="document-help">Select a reinsurance type and insurance type to enter the case details.</p>
                <p v-if="isEndorsementDraft" class="document-help">Inherited sections are read-only. Use Edit on the section you need to change; only one section can be edited at a time.</p>
              </section>
              <FacilityPlacementForm v-if="draft.reinsuranceStructure === 'FACILITY' && draft.classOfBusiness === 'Personal Accident'" :draft="draft" :reinsured-options="masterOptions('reinsured', draft.reinsured)" :reinsurer-options="masterOptions('reinsurer', '')" :personnel="eligiblePersonnel" @owner-change="onOwnerSelected" @ae-change="onAeSelected" />
              <template v-if="draft.reinsuranceStructure && draft.reinsuranceStructure !== 'FACILITY' && draft.classOfBusiness">
              <OverseaBusinessForm v-if="overseaEnabled(draft)" :payload="draft" :brokers="masterOptions('foreign_broker',draft.reinsurers[0]?.name)" :cedants="masterOptions('reinsured',draft.reinsured)" :aes="eligiblePersonnel" @ae-change="onAeSelected" @owner-change="onOwnerSelected" @policy-from-time-change="onPolicyFromTimeChange" @premium-change="markRenewalPremium(draft,$event)" />
              <template v-else>
              <section v-if="hasManualTwRefReinsurer && !isEndorsementDraft" class="overview-card" data-testid="manual-tw-ref-section">
                <el-form-item label="TW Ref. (for AUW)" required :class="{ 'is-required-error': fieldInvalid('manualTwRef') }">
                  <el-input v-model="draft.manualTwRef" :disabled="auwRefLocked" maxlength="160" placeholder="Enter additional TW Ref." data-testid="manual-tw-ref-input"></el-input>
                  <p class="document-help">Enter TW Ref. (for AUW). Required before saving Draft and unique across cases. Pure AUW uses this as its only TW reference; mixed placements also receive an automatic reference.</p>
                </el-form-item>
              </section>
              <el-collapse v-if="isEndorsementDraft" v-model="openSections" class="endorsement-personnel"><CaseFormSection name="personnel" title="Case Owner &amp; Account Executive"><div class="form-grid cols-2">
                <el-form-item label="Case Owner" required><el-select v-model="draft.ownerPersonnelId" filterable clearable @change="onOwnerSelected"><el-option v-if="draft.ownerPersonnelId &amp;&amp; !eligiblePersonnel.some(item => item.id === draft.ownerPersonnelId)" :label="draft.ownerPersonnelName + ' (historical)'" :value="draft.ownerPersonnelId" disabled /><el-option v-for="item in eligiblePersonnel" :key="item.id" :label="item.name + ' — ' + departmentLabel(item.department)" :value="item.id" /></el-select></el-form-item>
                <el-form-item label="Account Executive" required><el-select v-model="draft.aePersonnelId" :disabled="propertyInputLocked('ae')" :placeholder="draft.ae ? draft.ae + ' (historical)' : 'Select Account Executive'" filterable clearable @change="onAeSelected"><el-option v-if="draft.aePersonnelId &amp;&amp; !eligiblePersonnel.some(item => item.id === draft.aePersonnelId)" :label="draft.ae + ' (historical)'" :value="draft.aePersonnelId" disabled /><el-option v-for="item in eligiblePersonnel" :key="item.id" :label="item.name + ' — ' + departmentLabel(item.department)" :value="item.id" /></el-select></el-form-item>
              </div></CaseFormSection></el-collapse>
              <section v-if="isEndorsementDraft" class="overview-card endorsement-editor">
                <div class="section-heading"><div><span class="pending-badge">Endorsement {{ draft.endorsementSeq || '' }}</span><h2>Endorsement details</h2><p>Parent reference: {{ draft.parentTwRef }}</p></div></div>
                <div class="form-grid cols-3">
                  <el-form-item label="Effective date" required :class="{ 'is-required-error': fieldInvalid('endoEffectiveDate') }"><DraftDate :relaxed="relaxedDraft" v-model="draft.endoEffectiveDate" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item>
                  <el-form-item label="Endorsement types" required :class="{ 'is-required-error': fieldInvalid('endoTypes') }"><el-select v-model="draft.endoTypes" multiple collapse-tags placeholder="Select"><el-option v-for="item in ['Premium','Sum Insured','Period','Terms','Reinsurer','Other']" :key="item" :label="item" :value="item"></el-option></el-select></el-form-item>
                  <el-form-item label="Endorsement wording" required :class="{ 'is-required-error': fieldInvalid('endoText') }"><el-input v-model="draft.endoText" type="textarea" :rows="4" maxlength="5000" show-word-limit></el-input></el-form-item>
                </div>
              </section>

              <el-collapse v-model="openSections">
                <CaseFormSection name="risk" title="Risk Details">
                  <div class="form-grid cols-4">
                    <el-form-item v-if="!isEndorsementDraft" label="Case Owner" required :class="{ 'is-required-error': fieldInvalid('ownerPersonnelId') }"><el-select v-model="draft.ownerPersonnelId" filterable clearable placeholder="Select active Personnel" @change="onOwnerSelected"><el-option v-if="draft.ownerPersonnelId &amp;&amp; !eligiblePersonnel.some(item => item.id === draft.ownerPersonnelId)" :label="draft.ownerPersonnelName + ' (historical)'" :value="draft.ownerPersonnelId" disabled /><el-option v-for="item in eligiblePersonnel" :key="'owner-' + item.id" :label="item.name + ' — ' + departmentLabel(item.department)" :value="item.id"></el-option></el-select></el-form-item>
                    <el-form-item v-if="!isEndorsementDraft" label="Account Executive" required :class="{ 'is-required-error': fieldInvalid('ae') }"><el-select v-model="draft.aePersonnelId" :disabled="propertyInputLocked('ae')" filterable clearable :placeholder="draft.ae ? draft.ae + ' (historical)' : 'Select Account Executive'" @change="onAeSelected"><el-option v-if="draft.aePersonnelId &amp;&amp; !eligiblePersonnel.some(item => item.id === draft.aePersonnelId)" :label="draft.ae + ' (historical)'" :value="draft.aePersonnelId" disabled /><el-option v-for="item in eligiblePersonnel" :key="item.id" :label="item.name + ' — ' + departmentLabel(item.department)" :value="item.id"></el-option></el-select></el-form-item>
                    <el-form-item label="Currency" required :class="{ 'is-required-error': fieldInvalid('currency') }"><el-select :model-value="draft.currency" @update:model-value="onCurrencySelected" :disabled="(cglXolScope(draft) &amp;&amp; (isEndorsementDraft || (isEditing &amp;&amp; editingOriginalStatus !== 'draft'))) || propertyInputLocked('currency')" :clearable="!cglXolScope(draft)" placeholder="Select"><el-option label="TWD" value="TWD"></el-option><el-option label="USD" value="USD"></el-option><el-option v-if="propertyQsCurrencyScope(draft) &amp;&amp; draft.currency &amp;&amp; !['TWD', 'USD'].includes(draft.currency)" :label="draft.currency + ' (change required)'" :value="draft.currency" disabled></el-option><template v-if="!cglQsScope(draft) &amp;&amp; !cglXolScope(draft) &amp;&amp; !recallScope(draft) &amp;&amp; !propertyQsCurrencyScope(draft)"><el-option v-for="currency in FX_CURRENCIES.filter(c => c !== 'USD')" :key="currency" :label="currency" :value="currency"></el-option></template></el-select></el-form-item>
                    <el-form-item label="New / Renew" required :class="{ 'is-required-error': fieldInvalid('newOrRenew') }"><el-select v-model="draft.newOrRenew" clearable placeholder="Select"><el-option label="New" value="New"></el-option><el-option label="Renew" value="Renew"></el-option></el-select></el-form-item>
                    <el-form-item label="Type" class="risk-type-field" required :class="{ 'is-required-error': isCglInformation ? (reviewAttempted && cglTypeIssues(draft).length > 0) : fieldInvalid('type') }"><div class="risk-type-controls"><span v-if="isCglInformation &amp;&amp; draft.reinsuranceStructure === 'XOL'" class="risk-type-suffix">Excess of Loss</span><el-select v-if="isCglInformation" v-model="draft.typePrefix" class="risk-type-prefix" clearable placeholder="Select Type" @change="recomputeType"><el-option v-for="name in CGL_TYPE_PREFIXES" :key="name" :label="name" :value="name" /></el-select><el-input v-else v-model="draft.typePrefix" :disabled="recallScope(draft) || draft.classOfBusiness === 'Electronic Equipment'" class="risk-type-prefix" type="textarea" :autosize="{ minRows: 1 }" maxlength="120" :placeholder="draft.classOfBusiness === 'Stock Throughput' ? 'e.g. Stock Throughput' : 'e.g. Fire / Lightning'" @input="recomputeType"></el-input><span class="risk-type-suffix" style="display:flex;align-items:center;padding:6px 9px;border:1px solid var(--border);border-radius:8px;background:var(--surface-card);color:var(--muted);font-size:12px;line-height:1.25;">{{ isCglInformation ? cglTypeSuffix(draft) : (({ QS: 'Facultative Reinsurance', XOL: 'Excess of Loss Facultative Reinsurance', OVERSEA: 'Oversea Business' })[draft.reinsuranceStructure] || 'Select type') }}</span></div><div style="margin-top:6px;color:var(--muted);font-size:12px;line-height:1.4;">The suffix is locked. Change it using Reinsurance Type.</div></el-form-item>
                    <el-form-item label="Reinsured" required :class="{ 'is-required-error': fieldInvalid('reinsured') }"><el-select v-model="draft.reinsured" :disabled="isEndorsementDraft" filterable clearable placeholder="Select reinsured"><el-option v-for="item in masterOptions('reinsured', draft.reinsured)" :key="item.id" :label="item.historical ? item.name + ' (historical)' : item.name" :value="item.name"></el-option></el-select></el-form-item>
                    <el-form-item label="Original Insured (EN)" required :class="{ 'is-required-error': fieldInvalid('originalInsured') }"><el-input v-model="draft.originalInsured" maxlength="5000"></el-input></el-form-item>
                    <el-form-item label="Original Insured (CN)" required :class="{ 'is-required-error': fieldInvalid('originalInsuredCn') }"><el-input v-model="draft.originalInsuredCn" :disabled="!isEndorsementDraft && (selectedCase?.status === 'closed' || !!draft.confirmedProductionKeys?.length)" maxlength="240"></el-input></el-form-item>
                    <el-form-item class="risk-effective-date" label="Effective Date" required :class="{ 'is-required-error': fieldInvalid('policyFrom') }"><div class="policy-date-time"><DraftDate :relaxed="relaxedDraft" v-model="draft.policyFrom" :disabled="propertyInputLocked('policyFrom')" @change="onPolicyFromChange" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate><el-select v-model="draft.policyFromTime" @change="onPolicyFromTimeChange" :disabled="propertyInputLocked('policyFrom')" aria-label="Effective time"><el-option label="12:00" value="12:00"></el-option><el-option label="00:00" value="00:00"></el-option></el-select></div></el-form-item>
                    <el-form-item class="risk-expiration-date" label="Expiration Date" required :class="{ 'is-required-error': fieldInvalid('policyTo') }"><div class="policy-date-time"><DraftDate :relaxed="relaxedDraft" v-model="draft.policyTo" :disabled="propertyInputLocked('policyTo')" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate><el-select v-model="draft.policyToTime" :disabled="propertyInputLocked('policyTo')" aria-label="Expiration time"><el-option label="12:00" value="12:00"></el-option><el-option label="00:00" value="00:00"></el-option></el-select></div></el-form-item>
                  </div>
                  <div class="repeat-block">
                    <div class="repeat-heading"><div><h3>{{ draft.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address' : (isCglInformation || recallScope(draft)) ? 'Principal Address' : 'Situation' }} <span v-if="!newCgl(draft) &amp;&amp; !recallScope(draft)" class="required-star">*</span></h3><p>{{ draft.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address' : (isCglInformation || recallScope(draft)) ? 'Principal Address' : 'Risk Address' }} and {{ (cglQsScope(draft) || recallScope(draft)) ? 'optional Postcode (3–6 digits when entered)' : (propertyScope(draft) || draft.classOfBusiness === 'Stock Throughput') ? 'Postcode (letters, numbers, spaces or hyphens)' : '3–6 digit Postcode' }} form one address record.</p></div><el-button class="secondary-button" @click="addSituation">{{ draft.classOfBusiness === 'Stock Throughput' ? '+ Add address' : (isCglInformation || recallScope(draft)) ? '+ Add principal address' : '+ Add situation' }}</el-button></div>
                    <div v-for="(row,index) in draft.situations" :key="row.clientKey" class="repeat-row situation-row">
                      <span class="row-number">{{ index + 1 }}.</span><el-input v-model="row.address" class="required-control" :class="{ 'required-invalid': rowInvalid('situations', index, 'address') }" maxlength="500" :placeholder="draft.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address' : (isCglInformation || recallScope(draft)) ? 'Principal Address' : 'Risk Address'"></el-input>
                      <el-input v-model="row.postcode" class="required-control" :class="{ 'required-invalid': rowInvalid('situations', index, 'postcode', 'postcode') }" :maxlength="relaxedDraft ? 240 : (propertyScope(draft) ? 240 : 6)" :inputmode="propertyScope(draft) ? 'text' : 'numeric'" placeholder="Postcode"></el-input>
                      <el-button text type="danger" :disabled="draft.situations.length === 1" @click="removeSituation(index)">Remove</el-button>
                    </div>
                  </div>
                  <el-form-item v-if="!fixedFacilityInterest(draft)" label="Interest" :required="!newCgl(draft)" :class="{ 'is-required-error': fieldInvalid('interest') }"><el-input v-model="draft.interest" :disabled="recallScope(draft)" type="textarea" :rows="3" maxlength="3000" show-word-limit></el-input></el-form-item>
                  <CglCoverages v-if="isCglInformation" :payload="draft" :review-attempted="reviewAttempted" />
                  <ProductRecallRisk v-if="recallScope(draft)" :payload="draft" :relaxed="relaxedDraft" />
                </CaseFormSection>

                <CaseFormSection name="security" title="Schedule of Security" direct>
                  <div v-if="facilityRules.groups.length" class="security-tools"><el-button size="small" @click="facilityRulesVisible = true" data-testid="facility-rules-button">查看 Facility 規則</el-button></div>
                  <p v-if="isEndorsementDraft" class="document-help" data-testid="endorsement-premium-hint">Enter this endorsement's premium change: positive for additional premium, negative for return premium.</p>
                  <div v-for="(row,index) in draft.reinsurers" :key="row.clientKey" class="repeat-card reinsurer-card" data-testid="reinsurer-card">
                    <div class="repeat-heading"><h3>Reinsurer</h3><el-button text type="danger" :disabled="isEndorsementDraft || draft.reinsurers.length === 1" @click="removeReinsurer(index)">Remove</el-button></div>
                    <div class="form-grid cols-4">
                      <el-form-item label="Reinsurer" required :class="{ 'is-required-error': rowInvalid('reinsurers', index, 'name') }"><el-select v-model="row.name" :disabled="isEndorsementDraft" filterable clearable placeholder="Select reinsurer" @change="onReinsurerSelected(row)"><el-option v-for="item in masterOptions('reinsurer', row.name)" :key="item.id" :label="item.historical ? item.name + ' (historical)' : item.name" :value="item.name"></el-option></el-select></el-form-item>
                      <el-form-item :label="overseaEnabled(draft) ? 'Share (%)' : 'Order Hereon (%)'" required :class="{ 'is-required-error': rowInvalid('reinsurers', index, 'sharePct') }"><DraftNumber :relaxed="relaxedDraft" v-model="row.sharePct" :disabled="isEndorsementDraft" :min="0" :max="100" :precision="8" :controls="false" placeholder="Empty by default"></DraftNumber></el-form-item>
                      <el-form-item label="Foreign RI Broker"><el-select v-model="row.foreignBroker" :disabled="isEndorsementDraft || isAuwReinsurer(row.name)" filterable clearable placeholder="Select foreign RI broker"><el-option v-for="item in masterOptions('foreign_broker', row.foreignBroker)" :key="item.id" :label="item.historical ? item.name + ' (historical)' : item.name" :value="item.name"></el-option></el-select></el-form-item>
                      <el-form-item label="Reinsurer Ref."><el-input v-model="row.settlementRef" maxlength="160" placeholder="Settlement reference"></el-input></el-form-item>

                    </div>
                    <div v-if="!overseaEnabled(draft)" class="form-grid cols-4"><el-form-item :label="`Premium (${draft.currency || '—'})`" required :class="{ 'is-required-error': rowInvalid('reinsurers', index, 'premium') }"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="row.premium" @update:model-value="markRenewalPremium(draft,'reinsurers.'+index+'.premium')" :disabled="propertyInputLocked('riMoney',index)" :min="isEndorsementDraft ? undefined : 0" :controls="false"></DraftNumber></el-form-item><el-form-item label="Deductions (%)" :required="!cglXolScope(draft)" :class="{ 'is-required-error': rowInvalid('reinsurers', index, 'riCommPct') }"><DraftNumber :relaxed="relaxedDraft" v-model="row.riCommPct" :disabled="isEndorsementDraft || propertyInputLocked('riMoney',index)" :min="0" :max="100" :precision="4" :controls="false"></DraftNumber></el-form-item><el-form-item label="Tax (%)" required :class="{ 'is-required-error': rowInvalid('reinsurers', index, 'taxPct') }"><DraftNumber :relaxed="relaxedDraft" v-model="row.taxPct" :disabled="isEndorsementDraft || isAuwReinsurer(row.name) || isGreatAmericanTarget(draft,row.name) || propertyInputLocked('riMoney',index)" :min="0" :max="100" :precision="4" :controls="false"></DraftNumber></el-form-item>
                      <el-form-item :label="isAuwReinsurer(row.name) ? 'AUW payment terms (days)' : 'Payment Terms (Days)'" :required="keyInScope(draft)" :class="{ 'is-required-error': keyInScope(draft) && rowInvalid('reinsurers',index,'paymentTermsDays') }"><DraftNumber :relaxed="relaxedDraft" v-model="row.paymentTermsDays" :disabled="propertyInputLocked('riDays',index) || isAuwReinsurer(row.name) || isAllianzTarget(draft,row.name) || isGreatAmericanTarget(draft,row.name) || isQbeTarget(draft,row.name) || (isSwissProperty && isSwissFacility(row.name))" :min="15" :precision="0" :controls="false" placeholder="Required for this period"></DraftNumber></el-form-item>
                    </div>
                  </div>
                  <el-button class="secondary-button" :disabled="isEndorsementDraft" @click="addReinsurer">+ Add reinsurer</el-button>
                  <el-alert v-if="draft.propertyXolRules === 'property-xol-v1' &amp;&amp; draft.reinsurers.reduce((sum, row) => sum + (Number(row.sharePct) || 0), 0) &lt; 100" type="warning" :closable="false" show-icon title="Total Order Hereon is below 100%. You may continue." />
                </CaseFormSection>

                <CaseFormSection name="terms" title="Terms & Conditions">
                  <div class="form-grid cols-2">
                    <el-form-item :label="liabilityLimitLabel(draft)" required :class="{ 'is-required-error': fieldInvalid('limitOfLiability') }"><div v-if="draft.propertyXolRules === 'property-xol-v1' &amp;&amp; draft.reinsuranceStructure === 'XOL'" style="display:flex;align-items:center;gap:8px;width:100%"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="draft.limitOfLiability" :min="0" :controls="false" aria-label="Limit of Liability" /><span>xs</span><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="draft.propertyXolExcess" :min="0" :controls="false" aria-label="Excess of" /></div><el-input v-else-if="draft.classOfBusiness === 'Stock Throughput'" v-model="draft.limitOfLiability" type="textarea" :rows="3" maxlength="5000" /><DraftNumber v-else :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="draft.limitOfLiability" :min="0" :controls="false"></DraftNumber><span v-if="newCgl(draft)">each occurrence</span></el-form-item>
                    <el-form-item v-if="!cglXolScope(draft) &amp;&amp; !recallScope(draft) &amp;&amp; draft.classOfBusiness !== 'Stock Throughput' &amp;&amp; (!cglQsScope(draft) || isCglInformation || placingRulesEnabled(draft))" :label="isCglInformation ? 'Aggregate Limit' : 'Aggregate Limit (Policy Limit)'" :required="isCglInformation" :class="{ 'is-required-error': isCglInformation && fieldInvalid('aggregateLimit') }">
                      <DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" :model-value="draft.aggregateLimit" @update:model-value="value => isCglInformation ? onAggregateInput(value) : draft.aggregateLimit = value" :min="0" :controls="false" />
                      <el-button v-if="isCglInformation" size="small" :disabled="draft.cglAggregateMode === 'auto'" @click="followCglAggregate">Follow Limit of Indemnity</el-button>
                    </el-form-item>
                    <el-form-item v-if="draft.classOfBusiness === 'Stock Throughput'" label="Basis of Valuation"><el-input v-model="draft.basisOfValuation" type="textarea" :rows="2" maxlength="3000" /></el-form-item><el-form-item v-if="!isCglInformation &amp;&amp; !recallScope(draft) &amp;&amp; draft.classOfBusiness !== 'Stock Throughput'" label="Basis of Valuation" :required="placingRulesEnabled(draft)" :class="{ 'is-required-error': placingRulesEnabled(draft) &amp;&amp; fieldInvalid('basisOfValuation') }"><el-select v-model="draft.basisOfValuation" clearable placeholder="Select"><el-option label="Actual Cash Value" value="Actual Cash Value"></el-option><el-option label="Replacement Value" value="Replacement Value"></el-option><el-option label="Other" value="Other"></el-option></el-select></el-form-item>
                  </div>
                  <el-form-item v-if="!isCglInformation && !recallScope(draft) && draft.classOfBusiness !== 'Stock Throughput' && draft.basisOfValuation === 'Other'" label="Basis of Valuation — Other" required :class="{ 'is-required-error': fieldInvalid('basisOfValuationOther') }"><el-input v-model="draft.basisOfValuationOther" maxlength="1000"></el-input></el-form-item>
                  <el-form-item v-if="draft.propertyXolRules !== 'property-xol-v1' &amp;&amp; !cglXolScope(draft) &amp;&amp; (isCglInformation ? draft.reinsuranceStructure === 'XOL' : draft.reinsuranceStructure !== 'QS')" :label="isCglInformation ? 'Underlying Limits' : 'Underlying Limits (Primary Layer)'" :required="isCglInformation && draft.reinsuranceStructure === 'XOL'" :class="{ 'is-required-error': isCglInformation && draft.reinsuranceStructure === 'XOL' && fieldInvalid('underlyingLimits') }"><el-input v-model="draft.underlyingLimits" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item v-if="draft.propertyXolRules === 'property-xol-v1' &amp;&amp; draft.reinsuranceStructure === 'XOL' &amp;&amp; Number(draft.propertyXolExcess) > 0" label="Underlying Limits"><span>{{ draft.currency }} {{ formatCurrency(draft.propertyXolExcess, draft.currency) }}</span></el-form-item>
                  <CglXolTerms v-if="cglXolScope(draft)" :payload="draft" :relaxed="relaxedDraft"/>
                  <el-form-item v-if="!cglXolScope(draft) &amp;&amp; !recallScope(draft)" label="Sub-Limits"><el-input v-model="draft.subLimits" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item v-if="!cglXolScope(draft)" label="Deductibles" required :class="{ 'is-required-error': fieldInvalid('deductibles') }"><DraftNumber v-if="recallScope(draft)" :relaxed="relaxedDraft" v-model="draft.deductibles" :formatter="formatMoneyInput" :parser="parseMoneyInput" :min="0" :controls="false" /><el-input v-else v-model="draft.deductibles" type="textarea" :rows="3" maxlength="3000"></el-input><small v-if="newCgl(draft) || recallScope(draft)" class="either-note">Enter at least one of the two: Deductibles or Self-Insured Retention.</small></el-form-item>
                  <el-form-item v-if="!cglXolScope(draft) &amp;&amp; (isCglInformation || recallScope(draft) || propertyExtraFields(draft))" label="Self-Insured Retention" :required="newCgl(draft) || recallScope(draft)"><el-input v-model="draft.selfInsuredRetention" type="textarea" :autosize="{ minRows: 2 }" maxlength="3000" show-word-limit></el-input></el-form-item>
                  <el-form-item v-if="draft.classOfBusiness !== 'Stock Throughput'" label="Original Exclusions" :required="recallScope(draft) || cglQsScope(draft) || cglXolScope(draft)" :class="{ 'is-required-error': fieldInvalid('originalExclusions') }"><el-input v-model="draft.originalExclusions" type="textarea" :rows="3" maxlength="5000"></el-input></el-form-item>
                  <el-form-item label="Original Conditions" :required="!allFacilityReinsurers || cglQsScope(draft) || cglXolScope(draft)" :class="{ 'is-required-error': fieldInvalid('originalConditions') }"><el-input v-model="draft.originalConditions" type="textarea" :rows="3" maxlength="5000"></el-input></el-form-item>
                  <el-form-item v-if="!allFacilityReinsurers" label="Reinsured's Retention" :required="keyInScope(draft) && !placingRulesEnabled(draft) || recallScope(draft) || draft.classOfBusiness === 'Stock Throughput'" :class="{ 'is-required-error': keyInScope(draft) && !placingRulesEnabled(draft) && fieldInvalid('reinsuredRetention') }"><el-input v-model="draft.reinsuredRetention" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item v-if="!allFacilityReinsurers &amp;&amp; !cglXolScope(draft)" label="Reinstatement Provisions"><el-input v-model="draft.reinstatementProvisions" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item v-if="propertyExtraFields(draft)" label="Loss Payee"><el-input v-model="draft.lossPayee" type="textarea" :rows="2" maxlength="3000" /></el-form-item>
                  <el-form-item v-if="(cglXolScope(draft) &amp;&amp; !allFacilityReinsurers) || newCgl(draft) || recallScope(draft) || propertyExtraFields(draft) || draft.classOfBusiness === 'Stock Throughput'" label="Co-Reinsurance Warranty"><el-input v-model="draft.coReinsuranceWarranty" type="textarea" :rows="2" maxlength="3000" /></el-form-item>
                  <el-form-item v-if="isCglInformation || recallScope(draft) || placingRulesEnabled(draft) || draft.classOfBusiness === 'Stock Throughput'" label="Notices"><el-input v-model="draft.notices" type="textarea" :autosize="{ minRows: 2 }" maxlength="5000" show-word-limit></el-input></el-form-item>
                  <el-form-item v-if="!isCglInformation && !recallScope(draft)" label="Indemnity Period"><el-input v-model="draft.indemnityPeriod" :type="draft.classOfBusiness === 'Stock Throughput' ? 'textarea' : 'text'" :rows="2" maxlength="1000"></el-input></el-form-item>
                  <el-form-item v-if="!allFacilityReinsurers" label="Express Warranties" :required="recallScope(draft) || draft.classOfBusiness === 'Stock Throughput'"><el-input v-model="draft.expressWarranties" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item v-if="!allFacilityReinsurers" label="Conditions Precedent" :required="recallScope(draft) || draft.classOfBusiness === 'Stock Throughput'"><el-input v-model="draft.conditionsPrecedent" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                  <el-form-item label="Subjectivities" :required="recallScope(draft) || draft.classOfBusiness === 'Stock Throughput'"><el-input v-model="draft.subjectivities" type="textarea" :rows="2" maxlength="3000"></el-input></el-form-item>
                </CaseFormSection>

                <CaseFormSection v-if="isCglInformation || recallScope(draft)" name="information" title="Information">
                  <CglInformation :relaxed="relaxedDraft" :payload="draft" :review-attempted="reviewAttempted"><template #loss>
                  <div class="form-grid cols-2"><el-form-item label="Loss record advised by broker on" required :class="{ 'is-required-error': fieldInvalid('lossAdvisedDate') }"><DraftDate :relaxed="relaxedDraft" v-model="draft.lossAdvisedDate" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item><el-form-item label="Past Year(s)" required :class="{ 'is-required-error': fieldInvalid('lossRecordYears', 'lossRecordYears') }"><DraftNumber :relaxed="relaxedDraft" v-model="draft.lossRecordYears" :min="lossRecordYearsMin" :precision="0" :controls="false"></DraftNumber><small>{{ lossRecordYearsMin === 0 ? 'New cases may use 0 only when no losses are recorded.' : 'Renewal cases require at least 1 year.' }}</small></el-form-item></div>
                  <el-alert class="case-readiness-alert" :title="lossRecordSummary" type="info" :closable="false" show-icon></el-alert>
                  <p v-if="draft.lossRecord.length === 0" class="document-help">Clean — No losses recorded.</p>
                  <div v-for="(row,index) in draft.lossRecord" :key="row.clientKey" class="repeat-card">
                    <div class="repeat-heading"><h3>Loss {{ index + 1 }}</h3><el-button text type="danger" @click="removeLossRecord(index)">Remove</el-button></div>
                    <div class="form-grid cols-3">
                      <el-form-item label="Date of Loss" required :class="{ 'is-required-error': lossRowInvalid(index, 'date') }"><DraftDate :relaxed="relaxedDraft" v-model="row.date" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item>
                      <el-form-item label="Cause" required :class="{ 'is-required-error': lossRowInvalid(index, 'cause') }"><el-input v-model="row.cause" maxlength="1000" placeholder="Cause of loss"></el-input></el-form-item>
                      <el-form-item v-if="recallScope(draft)" label="Currency" required><el-select v-model="row.currency"><el-option v-for="currency in ALL_CURRENCIES" :key="currency" :label="currency" :value="currency" /></el-select></el-form-item>
                      <el-form-item label="Loss Amount" required :class="{ 'is-required-error': lossRowInvalid(index, 'lossPaid') }"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="row.lossPaid" :min="0" :controls="false"></DraftNumber></el-form-item>
                    </div>
                  </div>
                  <el-button class="secondary-button" @click="addLossRecord">+ Add loss</el-button>
                  </template></CglInformation>
                </CaseFormSection>

                <CaseFormSection v-if="draft.classOfBusiness === 'Stock Throughput'" name="information" title="Information"><StpInformation :payload="draft" :relaxed="relaxedDraft" /><el-form-item label="Occupation"><el-input v-model="draft.occupation" type="textarea" :rows="3" /></el-form-item><el-form-item label="Special Agreement"><el-input v-model="draft.specialAgreement" type="textarea" :rows="3" /></el-form-item></CaseFormSection>
                <CaseInformationSections v-if="!isCglInformation && !recallScope(draft)" :stp="draft.classOfBusiness === 'Stock Throughput'" :combined="['Property', 'Electronic Equipment'].includes(draft.classOfBusiness)" :equipment="draft.classOfBusiness === 'Electronic Equipment'" :hide-special-agreement="propertyQsFacility(draft)">
                <template #occupation>
                  <div v-if="draft.classOfBusiness !== 'Stock Throughput'" class="form-grid cols-2"><el-form-item :label="draft.classOfBusiness === 'Electronic Equipment' ? 'Subject Matter Insured' : 'Occupation'" required :class="{ 'is-required-error': fieldInvalid('occupation') }"><el-input v-model="draft.occupation" type="textarea" :rows="propertyQsFacility(draft) ? 2 : 3" maxlength="3000"></el-input></el-form-item><PropertyConstruction v-if="draft.classOfBusiness !== 'Electronic Equipment'" :payload="draft" :invalid="fieldInvalid('construction')" /></div>
                </template>

                <template #sumInsured>
                  <template v-if="draft.classOfBusiness === 'Electronic Equipment'">
                    <div v-for="(row, index) in draft.equipmentCoverage.slice(0, 4)" :key="index" class="repeat-row sum-row">
                      <span>{{ index === 0 ? (draft.occupation || 'Subject Matter Insured') : row.name }}</span>
                      <DraftNumber v-model="row.amount" class="required-control" :class="{ 'required-invalid': reviewAttempted &amp;&amp; !row.notCovered &amp;&amp; !(Number(row.amount) > 0) }" :disabled="row.notCovered" :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" :min="0" :controls="false" placeholder="Amount > 0 *" />
                      <el-checkbox v-if="index > 0" :model-value="!row.notCovered" @update:model-value="row.notCovered = !$event">Covered</el-checkbox>
                    </div>
                    <p v-if="draft.equipmentCoverage[0]?.legacyName || draft.equipmentCoverage[0]?.legacyNotCovered" class="document-help">Previous coverage: {{ draft.equipmentCoverage[0].legacyName || 'Subject Matter Insured' }}<template v-if="draft.equipmentCoverage[0].legacyNotCovered"> · Not Covered</template></p>
                    <div v-if="draft.equipmentCoverage.length > 4" class="document-help">
                      <p>Previously entered additional coverages</p>
                      <div v-for="(row, index) in draft.equipmentCoverage.slice(4)" :key="index">{{ row.name }} — {{ row.notCovered ? 'Not Covered' : row.amount == null ? '—' : draft.currency + ' ' + formatAmount(row.amount) }}</div>
                    </div>
                  </template>
                  <template v-else-if="draft.classOfBusiness !== 'Stock Throughput'">
                  <section v-if="unassignedSumInsured.length" class="sum-insured-group pending-sum-items">
                    <el-alert type="warning" :closable="false" show-icon title="Unassigned items" description="Assign every item to a Location. Split the amount between Locations when needed."></el-alert>
                    <div v-for="item in unassignedSumInsured" :key="item.row.clientKey" class="repeat-row sum-row">
                      <span class="row-number">{{ item.index + 1 }}.</span>
                      <el-input v-model="item.row.category" class="required-control" :class="{ 'required-invalid': rowInvalid('sumInsured', item.index, 'category') }" maxlength="240" placeholder="Interest insured *"></el-input>
                      <DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="item.row.amount" class="required-control" :class="{ 'required-invalid': rowInvalid('sumInsured', item.index, 'amount', 'sumInsuredAmount') }" :min="0" :controls="false" placeholder="Amount > 0 *"></DraftNumber>
                      <el-select v-model="item.row.locationIndex" class="required-control" :class="{ 'required-invalid': rowInvalid('sumInsured', item.index, 'locationIndex', 'sumInsuredLocation') }" placeholder="Assign Location"><el-option v-for="(situation,index) in draft.situations" :key="situation.clientKey" :label="'Location ' + (index + 1) + (situation.address ? ' · ' + situation.address : '') + (situation.postcode ? ' · ' + situation.postcode : '')" :value="index"></el-option></el-select>
                      <el-button text type="danger" :disabled="draft.sumInsured.length === 1" @click="removeSumInsured(item.index)">Remove</el-button>
                    </div>
                  </section>
                  <section v-for="group in sumInsuredGroups" :key="group.key" class="sum-insured-group" :class="{ 'required-invalid': !allFacilityReinsurers &amp;&amp; sumGroupInvalid(group.locationIndex) }">
                    <div class="sum-location-heading"><strong>{{ group.label }}</strong><span v-if="!allFacilityReinsurers">{{ [group.address, group.postcode].filter(Boolean).join(' · ') }}</span></div>
                    <div v-for="(item,itemIndex) in group.rows" :key="item.row.clientKey" class="repeat-row sum-row">
                      <span class="row-number">{{ itemIndex + 1 }}.</span>
                      <el-input v-model="item.row.category" class="required-control" :class="{ 'required-invalid': rowInvalid('sumInsured', item.index, 'category') }" maxlength="240" placeholder="Interest insured *"></el-input>
                      <DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="item.row.amount" class="required-control" :class="{ 'required-invalid': rowInvalid('sumInsured', item.index, 'amount', 'sumInsuredAmount') }" :min="0" :controls="false" placeholder="Amount > 0 *"></DraftNumber>
                      <el-button text type="danger" :disabled="draft.sumInsured.length === 1" @click="removeSumInsured(item.index)">Remove</el-button>
                    </div>
                    <p v-if="!allFacilityReinsurers &amp;&amp; sumGroupInvalid(group.locationIndex)" class="sum-location-error">Enter at least one item for this Location.</p>
                    <el-button class="secondary-button" @click="addSumInsured(group.locationIndex)">+ Add item</el-button>
                  </section>
                  <div class="sum-insured-total"><strong>Total</strong><span>{{ draft.currency }} {{ formatAmount(totalSumInsured) }}</span></div>
                  <el-alert v-if="draftSumInsuredWarning" class="sum-limit-warning" type="warning" :closable="false" show-icon title="Total Sum Insured differs from Limit of Liability" :description="draftSumInsuredWarning.message"></el-alert>
                  </template>
                </template>

                <template #loss>
                  <div class="form-grid cols-2"><el-form-item label="Loss record advised by broker on" required :class="{ 'is-required-error': fieldInvalid('lossAdvisedDate') }"><DraftDate :relaxed="relaxedDraft" v-model="draft.lossAdvisedDate" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item><el-form-item label="Past Year(s)" required :class="{ 'is-required-error': fieldInvalid('lossRecordYears', 'lossRecordYears') }"><DraftNumber :relaxed="relaxedDraft" v-model="draft.lossRecordYears" :min="lossRecordYearsMin" :precision="0" :controls="false"></DraftNumber><small>{{ lossRecordYearsMin === 0 ? 'New cases may use 0 only when no losses are recorded.' : 'Renewal cases require at least 1 year.' }}</small></el-form-item></div>
                  <el-alert class="case-readiness-alert" :title="lossRecordSummary" type="info" :closable="false" show-icon></el-alert>
                  <p v-if="draft.lossRecord.length === 0" class="document-help">Clean — No losses recorded.</p>
                  <div v-for="(row,index) in draft.lossRecord" :key="row.clientKey" class="repeat-card">
                    <div class="repeat-heading"><h3>Loss {{ index + 1 }}</h3><el-button text type="danger" @click="removeLossRecord(index)">Remove</el-button></div>
                    <div class="form-grid cols-3">
                      <el-form-item label="Date of Loss" required :class="{ 'is-required-error': lossRowInvalid(index, 'date') }"><DraftDate :relaxed="relaxedDraft" v-model="row.date" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item>
                      <el-form-item label="Cause" required :class="{ 'is-required-error': lossRowInvalid(index, 'cause') }"><el-input v-model="row.cause" maxlength="1000" placeholder="Cause of loss"></el-input></el-form-item>
                      <el-form-item label="Loss Amount" required :class="{ 'is-required-error': lossRowInvalid(index, 'lossPaid') }"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="row.lossPaid" :min="0" :controls="false"></DraftNumber></el-form-item>
                    </div>
                  </div>
                  <el-button class="secondary-button" @click="addLossRecord">+ Add loss</el-button>
                </template>

                <template #specialAgreement>
                  <el-form-item label="Special Agreement"><el-input v-model="draft.specialAgreement" type="textarea" :rows="5" maxlength="5000" placeholder="Optional special agreement"></el-input></el-form-item>
                </template>
                </CaseInformationSections>
                <ClaimLossSnapshots :rows="draft.claimLossSnapshots || []" :editable="Boolean(draft.renewedFromTwRef)" :can-retry="true" :busy="claimSnapshotSaving" @save="saveClaimSnapshot" @retry="retryClaimSnapshot" />

              </el-collapse>

              <el-collapse v-model="openSections">
                <CaseFormSection name="cedantPremium" :title="overseaEnabled(draft) ? 'Premium' : 'Cedant Premium'" direct>
                  <p v-if="isEndorsementDraft" class="document-help">Enter this endorsement's premium change: positive for additional premium, negative for return premium. The original policy premium remains unchanged.</p>
                  <div class="form-grid cols-4"><el-form-item label="100% Premium" required :class="{ 'is-required-error': fieldInvalid('originalPremium') }"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="draft.originalPremium" @update:model-value="markRenewalPremium(draft,'originalPremium')" :disabled="propertyInputLocked('cedantMoney')" :min="isEndorsementDraft ? undefined : 0" :controls="false"></DraftNumber><el-checkbox v-if="isCglInformation || recallScope(draft)" :model-value="cglAnnual(draft)" @update:model-value="draft.cglAnnual = $event" style="display:flex;margin-top:6px;">Annual</el-checkbox></el-form-item><el-form-item v-if="!overseaEnabled(draft)" label="Cedant Collection Days" :required="cglXolScope(draft) || !draft.installmentEnabled" :class="{ 'is-required-error': fieldInvalid('paymentTermsDays') }"><DraftNumber :relaxed="relaxedDraft" v-model="draft.paymentTermsDays" :disabled="fixedCedant(draft) || propertyInputLocked('cedantDays')" :min="15" :precision="0" :controls="false"></DraftNumber><small v-if="!isSwissCgl && !isSwissProperty && !fixedCedant(draft)">Calendar days. Cedant accounting date is 15 days before collection.</small></el-form-item><el-form-item v-if="!overseaEnabled(draft)" label="Ceding Commission (%)" :required="keyInScope(draft) &amp;&amp; !cglXolScope(draft)" :class="{ 'is-required-error': keyInScope(draft) && fieldInvalid('riCommPct') }"><DraftNumber :relaxed="relaxedDraft" v-model="draft.riCommPct" :disabled="isEndorsementDraft || propertyInputLocked('cedantMoney')" :min="0" :max="100" :precision="4" :controls="false"></DraftNumber></el-form-item><el-form-item v-if="!overseaEnabled(draft)" label="Tax (%)" :required="keyInScope(draft)" :class="{ 'is-required-error': keyInScope(draft) && fieldInvalid('taxPct') }"><DraftNumber :relaxed="relaxedDraft" v-model="draft.taxPct" :disabled="isEndorsementDraft || propertyInputLocked('cedantMoney')" :min="0" :max="100" :precision="4" :controls="false"></DraftNumber></el-form-item></div>
                  <el-form-item label="Statement No."><el-input v-model="draft.statementNo" maxlength="160" placeholder="Cedant reconciliation reference"></el-input></el-form-item>
                  <p v-if="isEndorsementDraft" class="document-help">Payment terms follow the source policy. Installment dates start from the selected Payment Base Date.</p>
                  <div class="repeat-card optional-switch-card" :class="{ 'is-on': draft.installmentEnabled }" data-testid="premium-installments-card">
                    <div class="repeat-heading"><div><h3>Premium Installments</h3></div><el-switch v-model="draft.installmentEnabled" data-testid="premium-installments-toggle" inline-prompt active-text="On" inactive-text="Off" @change="onInstallmentToggle"></el-switch></div>
                    
                    <template v-if="draft.installmentEnabled">
                      <el-alert class="case-readiness-alert" :title="installmentStatus.message" :type="installmentStatus.valid ? 'success' : (reviewAttempted ? 'error' : 'warning')" :closable="false" show-icon></el-alert>
                      <div v-for="(row,index) in draft.performanceInstallments" :key="row.clientKey" class="repeat-card">
                        <div class="repeat-heading"><h3>Installment {{ index + 1 }}</h3><el-button text type="danger" @click="removeInstallment(index)">Remove</el-button></div>
                        <div class="form-grid cols-3">
                          <el-form-item label="Performance Month" required :class="{ 'is-required-error': installmentRowInvalid(index, 'performanceMonth') }"><DraftDate :relaxed="relaxedDraft" v-model="row.performanceMonth" :disabled="propertyInputLocked('performanceMonth',null,row)" @change="onInstallmentMonthChange(row)" type="month" value-format="YYYY-MM" format="MMM YYYY" placeholder="YYYY-MM"></DraftDate></el-form-item>
                          <el-form-item label="Payment Base Date" required :class="{ 'is-required-error': installmentRowInvalid(index, 'paymentBaseDate') }"><DraftDate :relaxed="relaxedDraft" v-model="row.paymentBaseDate" :disabled="propertyInputLocked('paymentBaseDate',null,row)" @change="onInstallmentDateChange(row)" type="date" value-format="YYYY-MM-DD" placeholder="YYYY-MM-DD"></DraftDate></el-form-item>
                          <el-form-item v-if="!overseaEnabled(draft)" label="Cedant Collection Days"><DraftNumber :relaxed="relaxedDraft" v-model="row.paymentTermsDays" :disabled="isEndorsementDraft || cglXolScope(draft) || fixedCedant(draft) || propertyInputLocked('cedantDays',null,row)" :min="15" :precision="0" :controls="false" placeholder="Required for this period"></DraftNumber></el-form-item>
                          <el-form-item v-if="isEndorsementDraft || Number(draft.originalPremium || 0) === 0" label="Ratio (%)" required :class="{ 'is-required-error': installmentRowInvalid(index, 'ratio') }"><DraftNumber :relaxed="relaxedDraft" v-model="row.ratio" :min="0" :max="100" :precision="8" :controls="false"></DraftNumber></el-form-item>
                          <el-form-item v-else label="Premium" required :class="{ 'is-required-error': installmentRowInvalid(index, 'premium') }"><DraftNumber :relaxed="relaxedDraft" :formatter="formatMoneyInput" :parser="parseMoneyInput" v-model="row.premium" :disabled="propertyInputLocked('cedantMoney')" :min="isEndorsementDraft ? undefined : 0" :controls="false"></DraftNumber></el-form-item>
                          <el-form-item label="Income (calculated)"><strong>{{ draft.currency || '—' }} {{ formatMoney((installmentAllocations[index] || {}).income, draft.currency) }}</strong></el-form-item>
                        </div>
                        <div class="form-grid cols-3">
                          <el-form-item v-for="(reinsurer,reinsurerIndex) in draft.reinsurers" :key="'terms-' + row.clientKey + '-' + reinsurerIndex" :label="(reinsurer.name || ('Reinsurer ' + (reinsurerIndex + 1))) + ' Payment Days'"><DraftNumber :relaxed="relaxedDraft" v-if="isAuwReinsurer(reinsurer.name)" :model-value="120" disabled :controls="false"></DraftNumber><DraftNumber :relaxed="relaxedDraft" v-else-if="isAllianzTarget(draft,reinsurer.name)" :model-value="90" disabled :controls="false"></DraftNumber><DraftNumber :relaxed="relaxedDraft" v-else-if="isGreatAmericanTarget(draft,reinsurer.name) || isQbeTarget(draft,reinsurer.name)" :model-value="90" disabled :controls="false"></DraftNumber><DraftNumber :relaxed="relaxedDraft" v-else-if="isSwissProperty && isSwissFacility(reinsurer.name)" :model-value="90" disabled :controls="false"></DraftNumber><DraftNumber :relaxed="relaxedDraft" v-else v-model="row.reinsurerPaymentTerms['r' + (reinsurerIndex + 1)]" :disabled="isEndorsementDraft || cglXolScope(draft) || propertyInputLocked('riDays',reinsurerIndex,row)" :min="15" :precision="0" :controls="false" placeholder="Required for this reinsurer / period"></DraftNumber></el-form-item>
                        </div>
                      </div>
                      <el-button class="secondary-button" @click="addInstallment">+ Add installment</el-button>
                    </template>
                  </div>
                </CaseFormSection>

                <CaseFormSection name="split" title="Performance Split (Internal Only)" fixed>
                  <div class="repeat-card optional-switch-card" :class="{ 'is-on': draft.splitEnabled }" data-testid="production-credit-card">
                    <div class="repeat-heading"><div><h3>Production Credit</h3><p>Split this case between Reinsurance Dept. &amp; Other Dept.</p></div><el-switch v-model="draft.splitEnabled" :disabled="propertyInputLocked('split')" inline-prompt active-text="On" inactive-text="Off" @change="onSplitToggle"></el-switch></div>
                    <template v-if="draft.splitEnabled">
                      <el-alert class="case-readiness-alert" :title="splitStatus.message" :type="splitStatus.valid ? 'success' : (reviewAttempted ? 'error' : 'warning')" :closable="false" show-icon></el-alert>
                      <p class="document-help">Select active, split-eligible Personnel records. Each saved split keeps the Personnel ID and a name snapshot; historical names remain visible when an older Draft is opened.</p>
                      <div class="form-grid cols-2">
                        <div v-for="(row,index) in draft.splitParties" :key="row.clientKey" class="repeat-card">
                          <h3>{{ keyInScope(draft) ? (index === 0 ? 'Reinsurance Staff' : 'Other Staff') : ('Party ' + (index === 0 ? 'A' : 'B')) }}</h3>
                          <el-form-item label="Person" required :class="{ 'is-required-error': splitPartyInvalid(index, 'name') }"><el-select v-model="row.name" :disabled="propertyInputLocked('split')" filterable clearable placeholder="Select person" @change="onSplitPersonSelected(row)"><el-option v-for="item in splitPersonOptions(row)" :key="item.id" :label="item.historical ? item.name + ' (historical)' : item.name + ' · ' + departmentLabel(item.department)" :value="item.name"></el-option></el-select></el-form-item>
                          <el-form-item label="Split (%)" required :class="{ 'is-required-error': splitPartyInvalid(index, 'pct') }"><el-select v-if="keyInScope(draft)" v-model="row.pct" :disabled="propertyInputLocked('split')" @change="onSplitPctChange(index,$event)"><el-option v-for="value in index === 0 ? [40,70] : [60,30]" :key="value" :label="value + '%'" :value="value" /></el-select><DraftNumber :relaxed="relaxedDraft" v-else v-model="row.pct" :disabled="propertyInputLocked('split')" :min="0" :max="100" :precision="4" :controls="false"></DraftNumber></el-form-item>
                        </div>
                      </div>
                    </template>
                  </div>
                </CaseFormSection>

              </el-collapse>

              <el-collapse v-model="openSections">
                <CaseFormSection name="conditions" title="Reinsurance Conditions">
                  <div class="repeat-heading"><div><h3>Clauses</h3><p v-if="recallScope(draft)">LMA3333 and the Intermediary Clause are included.</p><p v-else>Universal clauses are always included. Fixed clauses come from the selected Class and applicable reinsurers. Selected clauses keep their latest MDM titles.</p></div></div>
                  <ClauseList :clauses="draftClauseDetails" :source-label="clauseSourceLabel" :removable="isManualClause" @remove="removeCaseClause" />
                  <div v-if="hasNonFacilityReinsurer &amp;&amp; !recallScope(draft)" class="repeat-card" style="margin-top:16px;">
                    <div class="repeat-heading"><div><h3>Add case-specific clause</h3><p>Manual clauses apply only to this case snapshot.</p></div></div>
                    <el-form-item v-if="isCglInformation" label="CGL template clauses">
                      <div style="display:grid;gap:8px;min-width:0;">
                        <el-checkbox v-for="clause in CGL_CLAUSE_PRESETS" :key="clause.code" :model-value="draft.clauses.includes(clause.code)" :disabled="draft.clauses.includes(clause.code) && !isManualClause(clause.code)" @update:model-value="toggleCglTemplateClause(clause.code, $event)" style="height:auto;white-space:normal;align-items:flex-start;">
                          <span style="white-space:normal;overflow-wrap:anywhere;">{{ clause.title }}</span>
                        </el-checkbox>
                      </div>
                    </el-form-item>
                    <div class="form-grid cols-3">
                      <el-form-item label="Clause code" required><el-input v-model="caseClauseDraft.code" maxlength="80" placeholder="e.g. LPO1234"></el-input></el-form-item>
                      <el-form-item label="Clause name" required><el-input v-model="caseClauseDraft.title" maxlength="300" placeholder="Full clause name"></el-input></el-form-item>
                      <el-form-item label=" "><el-button class="secondary-button" @click="addCaseClause">+ Add clause</el-button></el-form-item>
                    </div>
                  </div>
                </CaseFormSection>
              </el-collapse>


              </template>
              <div class="form-actions"><div><strong>Draft Rules</strong><p v-if="overseaEnabled(draft)">Save incomplete work as Draft. Upload the foreign RI Broker note and confirm Brokerage and the actual receipt / payment date before Announce.</p><p v-else>Save incomplete work as Draft. Review checks required fields, then lets you upload evidence and Announce.</p></div><div class="action-buttons"><el-button class="secondary-button" :loading="reviewPreparing" :disabled="saving || announcing" @click="reviewAndConfirm">Review & confirm</el-button><el-button class="primary-button" :loading="saving" @click="saveDraft">{{ isEditing ? 'Save changes' : 'Save draft' }}</el-button></div></div>
              </template>
            </el-form>

            <el-dialog v-model="reviewDialogVisible" class="review-dialog" width="min(920px, 94vw)" :close-on-click-modal="false" :close-on-press-escape="!announcing &amp;&amp; !documentsSaving" :show-close="!announcing &amp;&amp; !documentsSaving">
              <template #header>
                <div class="review-heading"><span class="pending-badge">Case review</span><h2>Review case details</h2><p>Check the terms below. Draft changes are saved before evidence upload; Announce requires the selected evidence and your confirmation.</p></div>
              </template>

              <div class="review-status"><span>Status after saving</span><strong>Draft</strong></div>
              <OverseaBusinessSummary v-if="overseaEnabled(draft)" :payload="draft" />
              <template v-else>
              <section class="review-section">
                <h3>Risk details</h3>
                <dl class="review-grid">
                  <div><dt>Reinsurance Type</dt><dd>{{ structureLabel(draft.reinsuranceStructure) }}</dd></div><div><dt>Class</dt><dd>{{ draft.classOfBusiness }}</dd></div>
                  <div><dt>Account Executive</dt><dd>{{ draft.ae }}</dd></div><div><dt>Currency</dt><dd>{{ draft.currency }}</dd></div>
                  <div><dt>New / Renew</dt><dd>{{ draft.newOrRenew }}</dd></div><div><dt>Type</dt><dd>{{ draft.type }}</dd></div>
                  <div><dt>Reinsured</dt><dd>{{ draft.reinsured }}</dd></div><div><dt>Original insured</dt><dd>{{ draft.originalInsured }}</dd></div>
                  <div><dt>{{ isCglInformation ? 'Period' : 'Policy period' }}</dt><dd>{{ formatPolicyDateTime(draft.policyFrom, draft.policyFromTime) }} ~ {{ formatPolicyDateTime(draft.policyTo, draft.policyToTime) }}</dd></div><div><dt>{{ liabilityLimitLabel(draft) }}</dt><dd v-if="draft.classOfBusiness === 'Stock Throughput'" style="white-space:pre-wrap">{{ draft.limitOfLiability }}</dd><dd v-else>{{ draft.currency }} {{ formatAmount(draft.limitOfLiability) }}<span v-if="draft.propertyXolRules === 'property-xol-v1'"> xs {{ draft.currency }} {{ formatAmount(draft.propertyXolExcess) }}</span><span v-if="newCgl(draft)"> each occurrence</span></dd></div>
                  <div v-if="!cglXolScope(draft) && (!cglQsScope(draft) || isCglInformation || placingRulesEnabled(draft)) && (placingRulesEnabled(draft) ? Number(draft.aggregateLimit) > 0 : (isCglInformation ? filled(draft.aggregateLimit) : draft.aggregateLimit !== null))"><dt>Aggregate Limit</dt><dd>{{ draft.currency }} {{ formatAmount(draft.aggregateLimit) }}</dd></div><div v-if="draft.propertyXolRules === 'property-xol-v1' &amp;&amp; Number(draft.propertyXolExcess) > 0"><dt>Underlying Limits</dt><dd>{{ draft.currency }} {{ formatAmount(draft.propertyXolExcess) }}</dd></div><div v-else-if="draft.propertyXolRules !== 'property-xol-v1' &amp;&amp; !cglXolScope(draft) &amp;&amp; (isCglInformation ? draft.reinsuranceStructure === 'XOL' : draft.reinsuranceStructure !== 'QS') &amp;&amp; draft.underlyingLimits"><dt>Underlying Limits</dt><dd>{{ draft.underlyingLimits }}</dd></div>
                </dl>
              </section>

              <section class="review-section">
                <h3>{{ draft.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address & coverage' : isCglInformation ? 'Principal Address & coverage' : 'Situation & coverage' }}</h3>
                <div class="review-list"><div v-for="(row,index) in draft.situations" :key="'review-situation-' + row.clientKey"><strong>{{ draft.classOfBusiness === 'Stock Throughput' ? 'Original Insured Address' : isCglInformation ? 'Principal Address' : 'Situation' }} {{ index + 1 }}</strong><span>{{ row.address }} · {{ row.postcode }}</span></div></div>
                <dl v-if="recallScope(draft)" class="review-grid review-grid-single"><div v-for="group in ['events','losses']" :key="group"><dt>{{ group === 'events' ? 'Covered Events' : 'Covered Loss' }}</dt><dd><div v-for="row in orderedRecallRows(draft.productRecall?.[group], group).filter(r => r.selected)" :key="row.id">{{ row.name }}<template v-if="group === 'losses'"> — {{ row.currency || draft.currency }} {{ formatCurrency(row.amount, row.currency || draft.currency) }}</template></div></dd></div></dl>
                <CglXolSummary v-if="cglXolScope(draft)" :payload="draft"/><dl class="review-grid review-grid-single"><div><dt>Interest</dt><dd>{{ draft.interest }}</dd></div><div v-if="!recallScope(draft) && (isCglInformation ? filled(draft.subLimits) : draft.subLimits)"><dt>Sub-Limits</dt><dd>{{ draft.subLimits }}</dd></div><div v-if="isCglInformation"><dt>Coverages</dt><dd style="white-space: pre-wrap">{{ cglCoveragesText(draft) }}</dd></div><div v-if="!cglXolScope(draft)"><dt>Deductibles</dt><dd>{{ recallScope(draft) ? (filled(draft.deductibles) ? formatMoneyInput(draft.deductibles) : '—') : draft.deductibles }}</dd></div><div v-if="(isCglInformation || propertyExtraFields(draft)) && String(draft.selfInsuredRetention || '').trim()"><dt>Self-Insured Retention</dt><dd>{{ draft.selfInsuredRetention }}</dd></div><div v-if="!cglXolScope(draft) &amp;&amp; draft.reinstatementProvisions"><dt>Reinstatement Provisions</dt><dd>{{ draft.reinstatementProvisions }}</dd></div><div v-if="(newCgl(draft) || cglXolScope(draft) || propertyExtraFields(draft)) && draft.coReinsuranceWarranty"><dt>Co-Reinsurance Warranty</dt><dd>{{ draft.coReinsuranceWarranty }}</dd></div><div v-if="propertyExtraFields(draft) && draft.lossPayee"><dt>Loss Payee</dt><dd>{{ draft.lossPayee }}</dd></div><div v-if="(isCglInformation || placingRulesEnabled(draft)) && filled(draft.notices)"><dt>Notices</dt><dd>{{ draft.notices }}</dd></div><div v-if="!isCglInformation && draft.indemnityPeriod"><dt>Indemnity Period</dt><dd>{{ draft.indemnityPeriod }}</dd></div><template v-if="!isCglInformation &amp;&amp; !recallScope(draft) &amp;&amp; draft.classOfBusiness !== 'Stock Throughput'"><div><dt>{{ draft.classOfBusiness === 'Electronic Equipment' ? 'Subject Matter Insured' : 'Occupation' }}</dt><dd>{{ draft.occupation }}</dd></div><div v-if="draft.classOfBusiness !== 'Electronic Equipment'"><dt>Construction</dt><dd style="white-space:pre-wrap">{{ draft.construction }}</dd></div></template></dl>
              </section>

              <section v-if="draft.classOfBusiness === 'Stock Throughput'" class="review-section">
                <h3>Information</h3>
                <dl class="review-grid review-grid-single">
                  <div v-for="[label, value] in [['Attachment and Termination', draft.attachmentTermination], ['Conveyance', draft.conveyance], ['Voyage', draft.voyage], ['Storage', draft.storage], ['Geographical Scope', draft.geographicalScope], ['Basis of Valuation', draft.basisOfValuation], ['Premium Rate', draft.stpPremiumRate], ['Occupation', draft.occupation], ['Insured’s Website', draft.stpWebsite], ['Co-Reinsurance Warranty', draft.coReinsuranceWarranty], ['Notices', draft.notices], ['Special Agreement', draft.specialAgreement]]" :key="label" v-show="filled(value)"><dt>{{ label }}</dt><dd style="white-space:pre-wrap">{{ value }}</dd></div>
                </dl>
                <h4>Estimated Turnover</h4>
                <div class="review-list"><div v-for="(row,index) in draft.stpTurnover" :key="'turnover-'+index"><strong>{{ draft.stpTurnoverMode === 'companies' ? row.company : 'Combined' }}</strong><span>{{ row.currency }} {{ formatStpAmount(row.amount) }}</span></div></div>
                <h4>HUB List</h4>
                <div class="review-list"><div v-for="(row,index) in draft.stpHubs" :key="'hub-'+index"><strong>{{ row.name }}</strong><span>{{ row.address }} · {{ row.currency }} {{ formatStpAmount(row.amount) }}</span></div></div>
              </section>
              <el-alert v-if="(draft.claimLossSnapshots || []).some(row => ['date','cause'].some(field => ['pending','conflict'].includes(row.sync?.[field]?.state)))" type="warning" :closable="false" show-icon title="Some Claim loss details have not synchronized with the source Claim." />
              <ClaimLossSnapshots :rows="draft.claimLossSnapshots || []" :busy="claimSnapshotSaving" />
              <section v-if="isCglInformation" class="review-section"><h3>Information</h3><CglInformationSummary :payload="draft" /></section>

              <section class="review-section">
                <div class="review-section-heading"><h3>Schedule of security</h3><span v-if="hasManualTwRefReinsurer">TW Ref. (for AUW): {{ draft.manualTwRef }}</span><span>Total order: {{ formatShare(totalOrderHereon) }}%</span></div>
                <div class="review-list"><div v-for="(row,index) in draft.reinsurers" :key="'review-reinsurer-' + row.clientKey"><strong>{{ row.name }}</strong><span v-if="overseaEnabled(draft)">Share {{ formatShare(row.sharePct) }}% · Brokerage {{ formatAmount(row.brokerageAmount) }}% · T3 {{ formatMoney(RICaseCalculations.forReinsurer(draft,row).brokerage,draft.currency) }}</span><span v-else>{{ formatShare(row.sharePct) }}% · Premium {{ draft.currency }} {{ formatAmount(row.premium) }} · Deductions {{ formatAmount(row.riCommPct) }}% · Tax {{ formatAmount(row.taxPct) }}%</span></div></div>
              </section>

              <section class="review-section">
                <div class="review-section-heading"><h3>{{ draft.classOfBusiness === 'Electronic Equipment' ? 'Coverage & Sum Insured & Premium' : isCglInformation || draft.classOfBusiness === 'Stock Throughput' ? 'Premium' : 'Sum insured & premium' }}</h3><span v-if="!isCglInformation &amp;&amp; !recallScope(draft) &amp;&amp; draft.classOfBusiness !== 'Stock Throughput' &amp;&amp; draft.classOfBusiness !== 'Electronic Equipment'">Total sum insured: {{ draft.currency }} {{ formatAmount(totalSumInsured) }}</span></div>
                <el-alert v-if="draftSumInsuredWarning" class="sum-limit-warning" type="warning" :closable="false" show-icon title="Total Sum Insured differs from Limit of Liability" :description="draftSumInsuredWarning.message"></el-alert>
                <div v-if="draft.classOfBusiness === 'Electronic Equipment'" class="review-list"><div v-for="(row, index) in draft.equipmentCoverage" :key="index"><strong>{{ row.name }}</strong><span>{{ row.notCovered ? 'Not Covered' : draft.currency + ' ' + formatAmount(row.amount) }}</span></div></div><div v-if="!isCglInformation &amp;&amp; !recallScope(draft) &amp;&amp; !['Stock Throughput', 'Electronic Equipment'].includes(draft.classOfBusiness)" class="review-list"><section v-for="group in sumInsuredGroups" :key="'review-sum-' + group.key" class="sum-review-group"><div class="sum-location-heading"><strong>{{ group.label }}</strong><span v-if="!allFacilityReinsurers">{{ [group.address, group.postcode].filter(Boolean).join(' · ') }}</span></div><div v-for="item in group.rows" :key="item.row.clientKey"><strong>{{ item.row.category }}</strong><span>{{ draft.currency }} {{ formatAmount(item.row.amount) }}</span></div></section></div>
                <dl class="review-grid"><div><dt>100% Premium<template v-if="isCglInformation && cglAnnual(draft)"> (Annual)</template></dt><dd>{{ draft.currency }} {{ formatAmount(draft.originalPremium) }}</dd></div><div><dt>Payment terms</dt><dd>{{ formatAmount(draft.paymentTermsDays) }} days</dd></div><div v-if="!overseaEnabled(draft)"><dt>Ceding commission</dt><dd>{{ formatAmount(draft.riCommPct) }}%</dd></div><div v-if="!overseaEnabled(draft)"><dt>Cedant tax</dt><dd>{{ formatAmount(draft.taxPct) }}%</dd></div></dl>
                <div v-if="draft.installmentEnabled" class="review-list"><div v-for="(row,index) in installmentAllocations" :key="'review-installment-' + row.id"><strong>Installment {{ index + 1 }} · {{ row.performanceMonth }}</strong><span>{{ isEndorsementDraft || Number(draft.originalPremium || 0) === 0 ? formatAmount(row.ratio * 100) + '%' : draft.currency + ' ' + formatAmount(row.premium) }} · Income {{ draft.currency }} {{ formatMoney(row.income, draft.currency) }}</span></div></div>
              </section>

              <section v-if="draft.splitEnabled" class="review-section"><div class="review-section-heading"><h3>Performance Split</h3><span>Internal only</span></div><div class="review-list"><div v-for="(row,index) in draft.splitParties" :key="'review-split-' + row.clientKey"><strong>{{ index === 0 ? 'Reinsurance Staff' : 'Other Staff' }} · {{ row.name }}</strong><span>{{ formatAmount(row.pct) }}%</span></div></div></section>

              <section v-if="!isCglInformation" class="review-section"><h3>Loss record</h3><dl class="review-grid"><div><dt>Advised by broker on</dt><dd>{{ draft.lossAdvisedDate }}</dd></div><div><dt>Summary</dt><dd>{{ lossRecordSummary }}</dd></div><div v-if="draft.lossRecordText" class="review-wide"><dt>Additional notes</dt><dd>{{ draft.lossRecordText }}</dd></div></dl><div v-if="draft.lossRecord.length" class="review-list"><div v-for="(row,index) in draft.lossRecord" :key="'review-loss-' + row.clientKey"><strong>Loss {{ index + 1 }} · {{ row.date }}</strong><span>{{ row.cause }} · {{ draft.currency || '—' }} {{ formatAmount(row.lossPaid) }}</span></div></div><p v-else class="document-help">Clean — no losses recorded.</p></section>

              <section class="review-section"><h3>Reinsurance conditions</h3><ClauseList :clauses="draftClauseDetails" /></section>

              </template>
              <section v-if="overseaEnabled(draft) && reviewDraftCase && can('documents.read')" class="review-section"><OverseaBrokerEvidence :endorsement="!!selectedPayload.parentTwRef" :documents="caseDocuments" :coverage="documentCoverage" :loading="documentsLoading" :saving="documentsSaving || announcing" :writable="can('documents.write')" :can-delete="selectedCase.status === 'draft'" v-model:kind="documentForm.kind" :file-list="documentFileList" @file-change="onDocumentFileChange" @file-remove="onDocumentFileRemove" @upload="uploadCaseDocument" @select="toggleDocumentSelection" @download="downloadCaseDocument" @delete="deleteCaseDocument" /><el-checkbox v-if="can('cases.announce')" v-model="announceConfirmed" class="announce-attestation" :disabled="!documentCoverage.ready || documentsSaving || documentsLoading">我已確認國外 RI Broker 的 Note 對應本案，且 Brokerage 金額及實際收付款日期正確。</el-checkbox></section>
              <section v-if="!overseaEnabled(draft) &amp;&amp; reviewDraftCase &amp;&amp; can('documents.read')" class="review-section" data-testid="review-placement-evidence" v-skeleton="{ on: documentsLoading, rows: 3 }">
                <h3>Placement evidence</h3>
                <p class="document-help">Upload {{ draft.parentTwRef ? 'Endorsement' : 'Offer Slip' }} and Signed Slip or Confirmation E-mail covering every reinsurer. Uploaded files are automatically selected.</p>
                <el-form v-if="can('documents.write')" label-position="top" :disabled="documentsSaving || announcing" data-testid="review-evidence-uploader">
                  <el-form-item label="Document type"><el-select v-model="documentForm.kind" @change="onDocumentKindChange">
                    <el-option :label="draft.parentTwRef ? 'Endorsement' : 'Offer Slip'" value="offer" />
                    <el-option label="Reinsurer Signed Slip" value="signed" />
                    <el-option label="Reinsurer Confirmation E-mail" value="confirmation" />
                  </el-select></el-form-item>
                  <el-form-item v-if="documentForm.kind !== 'offer'" :label="documentForm.kind === 'signed' ? 'Signed by reinsurer(s)' : 'Confirmed by reinsurer(s)'" required>
                    <el-select v-model="documentForm.reinsurers" multiple collapse-tags collapse-tags-tooltip placeholder="Select reinsurer(s)"><el-option v-for="row in selectedReinsurers" :key="row.key" :label="row.label" :value="row.key" /></el-select>
                  </el-form-item>
                  <el-form-item label="File" required><el-upload drag action="#" :auto-upload="false" :limit="1" accept=".pdf,.docx,.png,.jpg,.jpeg,.eml,.msg,.xlsx,.xls" :file-list="documentFileList" :on-change="onDocumentFileChange" :on-remove="onDocumentFileRemove"><div class="el-upload__text">Drop a file here or <em>select file</em></div><template #tip><div class="el-upload__tip">PDF, DOCX, PNG, JPG, EML, MSG, XLSX and XLS. Maximum 30 MB per file.</div></template></el-upload></el-form-item>
                  <el-button class="primary-button" :loading="documentsSaving" :disabled="announcing" @click="uploadCaseDocument">Upload Evidence</el-button>
                </el-form>
                <el-alert :title="documentReadinessText" :type="documentCoverage.ready ? 'success' : 'warning'" :closable="false" show-icon />
                <el-alert v-if="selectedAnnounceIssues.length" :title="`Complete ${selectedAnnounceIssues.length} required case fields before Announce.`" :description="selectedAnnounceIssues.join(', ')" type="warning" :closable="false" />
                <div class="review-list"><div v-for="file in caseDocuments" :key="'review-evidence-' + file.id"><el-checkbox v-if="can('documents.write')" :model-value="file.is_selected" :disabled="documentsSaving || announcing" @change="selected => { file.is_selected = selected; toggleDocumentSelection(file, selected) }" :aria-label="'Select ' + file.filename" /><strong>{{ documentKindLabel(file.kind) }}</strong><span>{{ file.filename }}<template v-if="file.kind !== 'offer'"> · {{ (file.reinsurers || []).map(displayReinsurerName).join(', ') }}</template></span></div></div>
                <el-checkbox v-if="can('cases.announce')" v-model="announceConfirmed" class="announce-attestation" :disabled="!documentCoverage.ready || documentsSaving || announcing">我已確認所選 {{ draft.parentTwRef ? 'Endorsement' : 'Offer Slip' }} 的委任內容，以及各再保人 Signed Slip 或 Confirmation E-mail 所載的承接、比例與條件均對應本案最新內容。</el-checkbox>
              </section>
              <template #footer><div class="review-footer"><p v-if="overseaEnabled(draft)">Announce requires the selected RI Broker note, assigns the reference and creates the T3 brokerage account(s).</p><p v-else>Saving keeps this case as Draft. Announce assigns the reference after the required evidence is selected and confirmed.</p><div><el-button class="secondary-button" :disabled="saving || announcing || documentsSaving" @click="reviewDialogVisible = false">Back to edit</el-button><el-button :loading="saving" :disabled="announcing || documentsSaving" @click="saveReviewedDraft">{{ isEditing ? 'Save changes' : 'Save draft' }}</el-button><el-button v-if="reviewDraftCase &amp;&amp; can('cases.announce')" class="primary-button" :loading="announcing" :disabled="!announceConfirmed || !documentCoverage.ready || selectedAnnounceIssues.length > 0 || documentsLoading || documentsSaving || saving" @click="announceSelectedCase">Announce</el-button></div></div></template>
            </el-dialog>
            </fieldset>
          </template>
<FacilityRulesDialog v-if="activeView === 'case-create'" v-model="facilityRulesVisible" :groups="facilityRules.groups" :common="facilityRules.common" :clause-hint="facilityRules.clauseHint" />
<ReconciliationReferences ref="referenceEditor" :read-only="!leaseState.caseToken" @saved="refreshReferences" @refresh="refreshReferences" />
</template>

<style scoped>
.optional-switch-card { box-sizing: border-box; min-height: 60px; padding: 10px 14px; }
.optional-switch-card > .repeat-heading { min-height: 38px; margin-bottom: 0; flex-direction: row; align-items: center; }
.optional-switch-card > .repeat-heading > div:not(.el-switch) { min-width: 0; }
.optional-switch-card > .repeat-heading h3 { line-height: 20px; }
.optional-switch-card > .repeat-heading p { line-height: 18px; }
.optional-switch-card > .repeat-heading :deep(.el-switch) { flex: 0 0 auto; width: auto; }
.optional-switch-card.is-on > .repeat-heading { margin-bottom: 12px; }
.optional-switch-card > .document-help { margin: 12px 0 0; }
@media (max-width: 620px) {
  .optional-switch-card > .repeat-heading { flex-wrap: wrap; column-gap: 12px; row-gap: 6px; }
  .optional-switch-card > .repeat-heading > div:not(.el-switch) { flex: 1 1 180px; }
}

.security-tools { display: flex; justify-content: flex-end; margin-bottom: 12px; }
.reinsurer-card .repeat-heading h3 { min-width: 0; overflow-wrap: anywhere; }
.case-placement-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin-bottom: 18px;
}
.case-placement-actions > * { min-width: 0; }
@media (max-width: 980px) {
  .case-placement-actions { grid-template-columns: 1fr; }
}
.risk-type-field {
  grid-column: span 2;
  min-width: 0;
}
.risk-effective-date { grid-column: 1 / span 2; min-width: 0; }
.risk-expiration-date { grid-column: 3 / span 2; min-width: 0; }
@media (max-width: 1120px) {
  .risk-effective-date { grid-column: 1; }
  .risk-expiration-date { grid-column: 2; }
}
.risk-type-controls {
  display: flex;
  width: 100%;
  gap: 6px;
  align-items: stretch;
}
.risk-type-prefix {
  flex: 1;
  min-width: 0;
}
.risk-type-suffix {
  flex: 0 0 160px;
  min-width: 0;
  overflow-wrap: anywhere;
}
@media (max-width: 760px) {
  .risk-type-field { grid-column: span 1; }
  .risk-expiration-date { grid-column: 1; }
  .risk-type-controls { flex-direction: column; }
  .risk-type-suffix { flex: 0 0 auto; }
}
.sum-insured-group { border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 12px; }
.sum-location-heading { display: flex; gap: 12px; align-items: baseline; flex-wrap: wrap; margin-bottom: 10px; }
.sum-location-heading span { color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.sum-insured-group .sum-row { display: grid; grid-template-columns: 28px minmax(0, 1fr) minmax(150px, 240px) auto; gap: 8px; align-items: start; }
.pending-sum-items .sum-row { grid-template-columns: 28px minmax(0, 1fr) minmax(130px, 200px) minmax(180px, 1fr) auto; }
.pending-sum-items .el-alert { margin-bottom: 12px; }
.sum-location-error { color: var(--el-color-danger); }
.sum-insured-total { display: flex; justify-content: space-between; gap: 12px; padding: 8px 12px; }
.sum-review-group { width: 100%; }
.sum-review-group > div { display: flex; justify-content: space-between; gap: 12px; padding: 4px 0; }
@media (max-width: 780px) { .sum-insured-group .sum-row { grid-template-columns: 28px minmax(0, 1fr) auto; } .sum-insured-group .sum-row > .el-input-number, .pending-sum-items .sum-row > .el-select { grid-column: 2; width: 100%; } }
.sum-limit-warning { margin-top: 10px; margin-bottom: 10px; }

.structure-selection { margin-bottom: 18px; }
.structure-selection .form-grid { max-width: 854px; row-gap: 16px; }
.structure-selection .el-switch { margin-top: 12px; }
.structure-selection .el-form-item { max-width: 420px; margin-bottom: 0; }
.structure-selection .document-help { margin: 10px 0 0; }
/* Custom select wrappers must respect the inherited-risk fieldset lock. */
.case-fieldset[disabled] :deep(.el-select),
.case-fieldset[disabled] :deep(.el-select *),
.case-fieldset[disabled] :deep(.el-date-editor),
.case-fieldset[disabled] :deep(.el-date-editor *) { pointer-events: none !important; }
</style>

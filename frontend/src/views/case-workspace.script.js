import { isStp, stpIssues } from '../alpha/stp'
import { applyEquipmentType, equipmentCoverageIssues, equipmentCoverageRows } from '../alpha/equipmentCoverage'
import { overseaEnabled, overseaClasses, overseaIssues } from '../alpha/oversea.js'
import { initializeConstruction, constructionText, constructionIssues, constructionScope } from '../alpha/construction'
import { placingRulesEnabled, newCgl, adjustClientIssues, shareClientIssues } from '../alpha/placingRules'
import { fixedFacilityInterest, propertyQsFacility } from '../alpha/facilityRules'
import { usesStoredQsWord } from '../alpha/documents/qsWordWorkflow'
import { facilitySelectionAllowed, facilitySelectionIssues, facilityStructureAllowed } from '../alpha/facilitySelection'
import { propertyScope, propertyEnabled, propertyPostcode, propertyIssues, fixedCedant, propertyPeriodAllocate } from '../alpha/propertyOriginal'
import { propertyQsCurrencyScope, propertyQsCurrencyIssues } from '../alpha/propertyQsCurrency'
import { premiumInputErrors, premiumPeriodAmounts } from '../alpha/lib/accounting.js'
import { recallScope, initialRecall, productRecallIssues, productRecallDraftIssues } from '../alpha/productRecall'
import { claimLossSnapshotIssues } from '../alpha/claimLossSnapshots'
// 案件工作區邏輯直接在此維護；現行規則以 VM-RULES.md 為準。
// 模板直接維護於 CaseWorkspace.vue。
//
// 與 Alpha 不同的地方（都記在 VM-RULES.md）：
//   - fetch() → apiFetch()（補上 CSRF 與同源 cookie；回傳一樣的 Response）
//   - 金額合計用統一的逐步進位算法（src/alpha/caseCalculations.js）
//   - startEditCase 允許 Reversed（Alpha 漏了，「Correct reversed case」按了沒反應）
//   - 文件單檔上限 10 MB（Alpha 5 MB）
//   - 從 Accounting 點 TW Ref 會帶 ?case=…&tab=soa 過來（Alpha 是同一頁切換）：載入後直接開該案件的 SOA 分頁
//   - 理賠：出險日與付款日期必填（後端檢查，錯誤訊息照常顯示）
//   - 產生 Word／PDF 文件的程式尚未移植：產生文件的按鈕停用
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch, watchEffect } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { rememberFilters, rememberValue, saveValue } from '../feedback/remember'
import { apiFetch } from '../api'
import { saveWithInsuredMerge } from '../alpha/insuredMaster'
import { generateDocx } from '../alpha/documents'
import { useCaseDocuments } from './useCaseDocuments'
import { useCaseClaims } from './useCaseClaims'
import { resolveClauseTitles } from '../alpha/clauseTitles'
import { auth, can as roleCan } from '../auth'
import { newPageToken, useWorkspaceLeases } from '../alpha/workspaceLeases'
import { RICaseCalculations } from '../alpha/caseCalculations'
import { financialIssues, displayPayload, pendingTotals } from '../alpha/dataIntegrity'
import {
  FIXED_TEXT, STRUCTURE_SUFFIX, UNIVERSAL_CLAUSES, clientKey, compareClauses, emptyDraft, normalizeClauseCode, normalizeClauseList
} from '../alpha/constants'
import {
  departmentLabel, filled, formatAmount, formatCurrency, formatDateTime, formatFileSize, formatMoney, formatMoneyInput, parseMoneyInput,
  formatPolicyDateTime, formatPolicyPeriod, jsonOrThrow, reportWriteError, statusLabel, structureLabel
} from '../alpha/format'
import { setHeader, shell } from '../alpha/shell'
import { AUW_FOREIGN_BROKER, displayTwRef, isAuwReinsurer, isPureAuwCase, requiresManualTwRef } from '../alpha/manualTwRef'
import { isAllianzReinsurer, isAllianzTarget, hasAllianz } from '../alpha/allianzFacility'
import { isGreatAmericanTarget, hasGreatAmerican } from '../alpha/greatAmericanFacility'
import { isQbeTarget, hasQbe } from '../alpha/qbeFacility'
import { allSumInsuredFacility, sumLocationIndex, sumInsuredPlacementIssues, mergeFacilitySumItems, sumInsuredLimitWarning, validSumInsuredAmount } from '../alpha/sumInsured'
import { transactionNumber } from '../alpha/transactionNumber'
import { swissCglScope } from '../alpha/swissCgl'
import { isSwissFacility, isSwissPropertyCase } from '../alpha/swissFacility'
import { transactionParty, transactionRecipient, paymentDirection } from '../alpha/transactionParty'
import { isStandardCgl, emptyCglInformation, cglInformationIssues, initializeCglAggregate, cglAggregateIssues } from '../alpha/cglInformation'
import { cglQsScope, cglQsIssues, draftFormatIssues } from '../alpha/cglQs'
import { useDraftAutosave } from '../alpha/draftAutosave'
import { insuranceIssues, recomputeRenewal, markRenewalPremium } from '../alpha/endorsementRules'
import { CGL_INTEREST, cglTypePrefix, cglType, cglTypeIssues, cglUnderlyingIssues, liabilityLimitLabel, cglRiskDetailsIssues, cglOtherDraftIssues, CGL_CLAUSE_PRESETS, cglAnnual } from '../alpha/cglRiskDetails'
import { cglXolScope, cglXolIssues, emptyCglXol } from '../alpha/cglXol'

const OPEN_SECTIONS = ['risk', 'security', 'terms', 'information', 'occupation', 'sumInsured', 'loss', 'specialAgreement', 'cedantPremium', 'split', 'conditions']
const headers = {
  cases: { kicker: 'Placement', title: 'Account List', subtitle: 'All outward cases' },
  'case-create': { kicker: 'Placement · Draft', title: 'Account', subtitle: 'Draft — not yet saved' },
  'case-detail': { kicker: 'Placement · Case', title: 'Case overview', subtitle: 'Saved case snapshot and computed amounts' }
}

export function useCaseWorkspace() {
  const workspaceLeases = useWorkspaceLeases(roleCan)
  const leaseState = workspaceLeases.state
  const can = permission => roleCan(permission) && !(
    ['cases.write', 'cases.announce', 'documents.write'].includes(permission) &&
    leaseState.caseUid && !leaseState.caseToken && ['case-create', 'case-detail'].includes(activeView.value))
  const activeView = ref('cases')
  const loading = ref(true)
  const saving = ref(false)
  const saveMessage = ref('')
  const reviewAttempted = ref(false)
  const lossSaveAttempted = ref(false)
  const manualRefSaveAttempted = ref(false)
  const auwBoundRows = new WeakSet()
  const reviewDialogVisible = ref(false)
  const reviewPreparing = ref(false)
  const editingInsuredMaster = ref(null)
  const editingCaseUid = ref('')
  const editingRowVersion = ref(null)
  const editingOriginalStatus = ref('draft')
  const editingAccountingBaseline = ref({})
  const editingEndorsementSection = ref('')
  const sectionEditTransition = ref(false)
  let sectionEditEpoch = 0
  let sectionEditBaseline = ''
  const endorsementFieldsUnlocked = computed(() => Boolean(draft.parentTwRef) && editingEndorsementSection.value === 'risk')
  const mdmRecords = ref([])
  const caseClauseDraft = reactive({ code: '', title: '' })
  const selectedCase = ref(null)
  const casePreviewVisible = ref(false)
  const casePreview = ref(null)
  const caseDetailLoading = ref(false)
  const caseDetailTab = ref('overview')
  const {
    claimsLoading, claimsSaving, claimsState, claimForm, paymentDialogVisible, paymentForm,
    createClaim, updateClaimReserve, updateClaimLossDate, updateClaimCause, openClaimPayment, recordClaimPayment,
    claimTotalPaid, claimCurrencyTotals, loadClaims, resetClaims, claimCurrencyDialogVisible, claimCurrencyForm,
    openClaimCurrency, saveClaimCurrency,
  } = useCaseClaims({ selectedCase, refreshSelectedCase })
  const claimSnapshotSaving = ref(false)
  const documentGenerating = ref('')
  const generatedWordIssues = ref([])
  const caseWorkflow = ref(null)
  const workflowLoading = ref(false)
  const workflowSaving = ref(false)
  const accountingDialogVisible = ref(false)
  const accountingForm = reactive({ accountingPersonnelId: null, note: '' })
  const announceDialogVisible = ref(false)
  const announceConfirmed = ref(false)
  const announcing = ref(false)
  const personnelRecords = ref([])
  const cases = ref([])
  const recycleSaving = ref(false)
  const summary = ref({ total: 0, draft: 0, posted: 0, closed: 0, reversed: 0 })
  const filters = reactive({ search: '', status: 'all', year: 'all', className: 'all', reinsurer: 'all', reinsured: 'all', aeName: 'all' })
  // 記住本人的狀態篩選與表格排序（只存在這個瀏覽器、依登入者區分；搜尋文字不記）
  const filterMemory = rememberFilters('case-list-filters', filters, ['status'])
  const savedSort = rememberValue('case-list-sort', null) || undefined
  function onSortChange({ prop, order }) { saveValue('case-list-sort', prop && order ? { prop, order } : null) }
  const draft = reactive(emptyDraft())
  let replacingDraft = false
  function replaceDraft(fresh) {
    initializeConstruction(fresh)
    initializeCglAggregate(fresh)
    replacingDraft = true
    try {
      // Required array fields remain present throughout synchronous Vue watchers.
      Object.assign(draft, fresh)
      Object.keys(draft).filter(key=>!Object.hasOwn(fresh,key)).forEach(key=>delete draft[key])
    } finally { replacingDraft = false }
    if (!draft.parentTwRef && fixedCedant(draft)) {
      draft.paymentTermsDays=90
      draft.performanceInstallments.forEach(period=>{period.paymentTermsDays=90})
    }
  }
  const keyInScope = p => propertyScope(p) || (cglQsScope(p) || cglXolScope(p) || recallScope(p)) && !p.parentTwRef || isStp(p) && !p.parentTwRef
  const ordinaryDraftScope = p => p.classOfBusiness === 'Property' && p.reinsuranceStructure === 'XOL' && p.propertyXolRules === 'property-xol-v1' || isStandardCgl(p) && p.reinsuranceStructure === 'XOL' || Boolean(p.parentTwRef && ['QS','XOL'].includes(p.reinsuranceStructure)) || p.reinsuranceStructure === 'QS' && ['Property','Electronic Equipment','Commercial General Liability','Stock Throughput','Product Recall'].includes(p.classOfBusiness) && !p.parentTwRef && (swissCglScope(p) || !(p.reinsurers || []).some(r=>/facility|swiss re asia/i.test(r.name || '')))
  const draftFamily = ref('')
  const relaxedDraft = computed(() => activeView.value === 'case-create' && editingOriginalStatus.value === 'draft' && ordinaryDraftScope({...draft,
    classOfBusiness:draft.classOfBusiness || (editingCaseUid.value ? draftFamily.value : ''),
    reinsuranceStructure:draft.reinsuranceStructure || (editingCaseUid.value && draftFamily.value ? 'QS' : '')}))
  watch(() => draft.originalPremium, value => {
    if (draft.propertyXolRules !== 'property-xol-v1' || draft.reinsuranceStructure !== 'XOL' || draft.parentTwRef || value == null || value === '') return
    for (const row of draft.reinsurers || []) {
      if (row.premium == null || row.premium === '') row.premium = value
    }
  })
  let currencyEdited = false
  let draftCreationKey = clientKey()+clientKey()
  let draftWorkspaceToken = newPageToken()
  let draftBaseline = ''
  const draftSignature = () => JSON.stringify(plainDraft())
  const draftAutosave = useDraftAutosave({
    externalRouteGuard: true,
    enabled: relaxedDraft,
    snapshot: () => ({...plainDraft(), pendingClause:{...caseClauseDraft}}),
    identity: () => ({caseUid:editingCaseUid.value,rowVersion:editingRowVersion.value}),
    save: async (data,id) => {
      const issue = [...productRecallDraftIssues(data), ...cglOtherDraftIssues(data)][0]
      if (issue) throw new Error(issue.label)
      const send = async identity => saveWithInsuredMerge('/api/cases', {...identity,case:data,incompleteDraft:true,endorsementUnlocked:endorsementFieldsUnlocked.value,draftKey:draftCreationKey,workspaceToken:draftWorkspaceToken,insuredMasterVersion:editingInsuredMaster.value?.rowVersion}, identity.caseUid ? 'PUT' : 'POST')
      let body=await send(id)
      if(body.workspaceLease)await workspaceLeases.enterCase(body.case.caseUid, body.workspaceLease)
      if(body.recoveredDraft)body=await send({caseUid:body.case.caseUid,rowVersion:body.case.rowVersion})
      return body
    },
    applied: body => {
      if (!editingCaseUid.value) draft.swissCglNamePolicy = 'effective-date-2027-v1'
      editingInsuredMaster.value=body.case.insuredMaster || null
      draftFamily.value=draft.classOfBusiness || draftFamily.value
      editingCaseUid.value=body.case.caseUid
      editingRowVersion.value=Number(body.case.rowVersion)
      editingOriginalStatus.value=body.case.status || 'draft'
      if(route.query.draft!==body.case.caseUid)void router.replace({path:'/cases',query:{draft:body.case.caseUid}})
    }
  })
  const autosaveMessage = draftAutosave.message, autosaveError = draftAutosave.error
  const autosaveTouch = event => {if(activeView.value==='case-create' && editingOriginalStatus.value==='draft')draftAutosave.touch(event)}
  const autosaveBlur = () => draftAutosave.blur()
  const retryAutosave = () => draftAutosave.flush(true)
  async function onCurrencySelected(value) {
    const old = draft.currency
    if (value === old) return
    if (cglXolScope(draft) && old && value) {
      const entries = []
      const add = (label, amount) => { if (amount !== null && amount !== undefined && String(amount).trim() !== '') entries.push(`${label}: ${old} ${formatMoneyInput(amount)}`) }
      add('Limit of Indemnity', draft.limitOfLiability); add('Underlying Limits', draft.cglXol?.underlyingAmount)
      ;(draft.cglXol?.sublimits || []).forEach((r,i)=>add(`Sub-Limit ${i+1}`,r.amount))
      for(const kind of ['Deductible','Self-Insured Retention']) add(kind,draft.cglXol?.retentions?.[kind]?.amount)
      add('100% Premium',draft.originalPremium)
      ;(draft.reinsurers || []).forEach((r,i)=>add(`Reinsurer ${i+1} Premium`,r.premium))
      ;(draft.performanceInstallments || []).forEach((r,i)=>add(`Instalment ${i+1} Premium`,r.premium))
      if (entries.length) {
        try { await ElMessageBox.confirm(`Changing currency will clear these amounts:\n\n${entries.join('\n')}`, 'Change currency', {confirmButtonText:'Change and clear',cancelButtonText:'Cancel',type:'warning',customClass:'currency-change-confirm'}) }
        catch { return }
        draft.limitOfLiability=null; draft.originalPremium=null
        if(draft.cglXol) { draft.cglXol.underlyingAmount=null; (draft.cglXol.sublimits||[]).forEach(r=>r.amount=null); for(const kind of ['Deductible','Self-Insured Retention']) if(draft.cglXol.retentions?.[kind]) draft.cglXol.retentions[kind].amount=null }
        ;(draft.reinsurers||[]).forEach(r=>r.premium=null)
        ;(draft.performanceInstallments||[]).forEach(r=>r.premium=null)
      }
    }
    currencyEdited=true
    draft.currency=value || ''
  }
  watch(() => cglXolScope(draft) ? 'XOL' : cglQsScope(draft) ? 'QS' : '', enabled => {
    if (!enabled || draft.parentTwRef || draft.renewedFromTwRef) return
    if (enabled === 'QS' && isEditing.value) return
    if (enabled === 'XOL' && draft.cglXol) return
    if (!currencyEdited && (!isEditing.value || !draft.currency)) draft.currency='USD'
    draft.newOrRenew ||= 'New'
    draft.typePrefix ||= 'Commercial General Liability'
    if (cglXolScope(draft)) {
      draft.cglXol ||= emptyCglXol()
      draft.paymentTermsDays ??= 90
      draft.taxPct ??= 1
      draft.reinsuredRetention ||= 'Advice of Reinsured’s retention waived'
      draft.expressWarranties ||= FIXED_TEXT.standardNone
      draft.conditionsPrecedent ||= FIXED_TEXT.standardNone
      draft.subjectivities ||= FIXED_TEXT.standardNone
    }
    recomputeType()
    draft.reinsurers.forEach(r=>{r.paymentTermsDays ??=90;r.taxPct ??=1})
  })

  const isCglInformation = computed(() => isStandardCgl(draft))
  watch(() => [isStandardCgl(draft), draft.limitOfLiability], () => {
    if (!replacingDraft && isStandardCgl(draft)) initializeCglAggregate(draft)
  }, { flush:'sync' })
  function onAggregateInput(value) {
    const same = value === draft.aggregateLimit || filled(value) && filled(draft.aggregateLimit) && Number.isFinite(Number(value)) && Number(value) === Number(draft.aggregateLimit)
    if (!same) draft.cglAggregateMode = 'manual'
    draft.aggregateLimit = value
  }
  function followCglAggregate() { draft.cglAggregateMode = 'auto'; initializeCglAggregate(draft) }

  const gaBoundRows = new WeakMap()
  watchEffect(() => {
    if (draft.parentTwRef) return
    draft.reinsurers.forEach((row,index) => {
      const bound = gaBoundRows.get(row)
      if ((isGreatAmericanTarget(draft,row.name) || isQbeTarget(draft,row.name))) {
        const prior = bound || {days:row.paymentTermsDays,periods:new WeakMap()}
        gaBoundRows.set(row,prior)
        row.paymentTermsDays = 90
        draft.performanceInstallments.forEach(period => {
          if (!period.reinsurerPaymentTerms || typeof period.reinsurerPaymentTerms !== 'object') period.reinsurerPaymentTerms = {}
          if (!prior.periods.has(period)) prior.periods.set(period,period.reinsurerPaymentTerms['r'+(index+1)])
          period.reinsurerPaymentTerms['r'+(index+1)] = 90
        })
      } else if (bound) {
        if (!isAuwReinsurer(row.name) && !isAllianzTarget(draft,row.name) && !(isSwissPropertyCase(draft)&&isSwissFacility(row.name))) {
          row.paymentTermsDays = bound.days ?? null
          draft.performanceInstallments.forEach(period => {
            const key='r'+(index+1),prior=bound.periods.get(period)
            if (period.reinsurerPaymentTerms) { if(prior==null) delete period.reinsurerPaymentTerms[key]; else period.reinsurerPaymentTerms[key]=prior }
          })
        }
        gaBoundRows.delete(row)
      }
    })
  })
  const allianzBoundRows = new WeakSet()
  watchEffect(() => {
    if (draft.parentTwRef) return
    draft.reinsurers.forEach((row,index) => {
      if (!isAllianzTarget(draft,row.name)) return
      row.paymentTermsDays = 90
      allianzBoundRows.add(row)
      draft.performanceInstallments.forEach(period => {
        if (!period.reinsurerPaymentTerms || typeof period.reinsurerPaymentTerms !== "object") period.reinsurerPaymentTerms = {}
        period.reinsurerPaymentTerms["r" + (index+1)] = 90
      })
    })
  })
  const isSwissCgl = computed(() => swissCglScope(draft))
  const isSwissProperty = computed(() => isSwissPropertyCase(draft))
  watchEffect(() => {
    if (draft.parentTwRef || !isSwissProperty.value) return
    draft.paymentTermsDays = 90
    draft.reinsurers.forEach(row => { if (isSwissFacility(row.name)) row.paymentTermsDays = 90 })
    draft.performanceInstallments.forEach(row => {
      row.paymentTermsDays = 90
      draft.reinsurers.forEach((r,index) => { if (isSwissFacility(r.name)) row.reinsurerPaymentTerms["r" + (index+1)] = 90 })
    })
  })
  watchEffect(() => {
    if (!isCglInformation.value) return
    const info = draft.cglInformation
    if (!info.estimatedTurnover.length) info.estimatedTurnover.push({ clientKey: clientKey(), region: '', currency: draft.currency || '', amount: null })
    info.estimatedTurnover.forEach(row => { if (!row.currency && draft.currency) row.currency = draft.currency })
  })
  let autoPolicyTo = ''
  let sumInsuredFacilityMode = null
  const openSections = ref([...OPEN_SECTIONS])
  const reviewReady = computed(() => reviewAttempted.value && collectRequiredIssues().length === 0)
  const insuranceValidationIssues = computed(() => reviewAttempted.value ? insuranceIssues(draft) : [])
  const validationMessage = computed(() => {
    if (!reviewAttempted.value) return ''
    const count = collectRequiredIssues().length
    return count === 0
      ? 'All required fields are complete. This draft is ready for the confirmation workflow milestone.'
      : `Please complete ${count} required field${count === 1 ? '' : 's'} before Review & confirm.`
  })
  const hasManualTwRefReinsurer = computed(() => requiresManualTwRef(draft))
  const totalOrderHereon = computed(() => RICaseCalculations.totalOrderHereon(draft))
  const isFacilityName = (name) => /\(Facility\)\s*$/i.test(String(name || '').trim())
  const selectedDraftReinsurers = computed(() => draft.reinsurers.filter((row) => String(row.name || '').trim()))
  const allFacilityReinsurers = computed(() => selectedDraftReinsurers.value.length > 0 && selectedDraftReinsurers.value.every((row) => isFacilityName(row.name)))
  let previousMixedInterest = null
  watch(() => [allFacilityReinsurers.value, draft.classOfBusiness, draft.reinsuranceStructure], ([pure], prior = []) => {
    if (replacingDraft || activeView.value !== 'case-create' || draft.reinsuranceStructure === 'FACILITY') return
    const fixed = fixedFacilityInterest(draft)
    if (fixed) {
      if (!prior[0] && ![FIXED_TEXT.interest, CGL_INTEREST].includes(draft.interest)) previousMixedInterest = draft.interest
      draft.interest = fixed
      if (propertyQsFacility(draft) && editingOriginalStatus.value === 'draft' && !draft.parentTwRef && !draft.twRef && !filled(draft.basisOfValuation)) {
        draft.basisOfValuation = 'Actual Cash Value'
      }
    } else if (prior[0] && !pure && previousMixedInterest !== null) {
      draft.interest = previousMixedInterest
      previousMixedInterest = null
    }
  }, { flush: 'post' })
  const previousGaTax = new WeakMap()
  watchEffect(() => {
    if (activeView.value !== 'case-create' || editingOriginalStatus.value !== 'draft' || draft.reinsuranceStructure === 'FACILITY' || draft.parentTwRef || draft.twRef) return
    draft.reinsurers.forEach(row => {
      if (isGreatAmericanTarget(draft, row.name)) {
        if (!previousGaTax.has(row)) previousGaTax.set(row, row.taxPct)
        row.taxPct = 0
      } else if (previousGaTax.has(row)) {
        row.taxPct = previousGaTax.get(row)
        previousGaTax.delete(row)
      }
    })
  })
  const sumInsuredGroups = computed(() => {
    const indexed = draft.sumInsured.map((row, index) => ({ row, index }))
    if (allFacilityReinsurers.value) return [{ key: 'facility', label: 'Items', locationIndex: null, address: '', postcode: '', rows: indexed }]
    return draft.situations.map((situation, index) => ({ key: situation.clientKey, label: `Location ${index + 1}`, locationIndex: index, address: situation.address, postcode: situation.postcode, rows: indexed.filter(item => sumLocationIndex(item.row, draft.situations.length) === index) }))
  })
  const unassignedSumInsured = computed(() => allFacilityReinsurers.value ? [] : draft.sumInsured.map((row, index) => ({ row, index })).filter(item => sumLocationIndex(item.row, draft.situations.length) === null))
  function sumGroupInvalid(index) { return reviewAttempted.value && !draft.sumInsured.some(row => sumLocationIndex(row, draft.situations.length) === index) }
  function syncSumInsuredMode() {
    if (!draft.reinsurers.some(row => String(row.name || '').trim())) return
    const facility = allSumInsuredFacility(draft)
    if (sumInsuredFacilityMode !== null && facility !== sumInsuredFacilityMode) {
      // 2026-10-14：改成混合時保留已指到有效 Location 的項目，只清空沒有有效 Location 的（與後端 prepare_transition 一致）
      draft.sumInsured = facility ? mergeFacilitySumItems(draft.sumInsured) : draft.sumInsured.map(row => sumLocationIndex(row, draft.situations.length) === null ? { ...row, locationIndex: null } : row)
      ElMessage.info(facility ? 'Matching Sum Insured items have been combined into Facility totals.' : 'Allocate the existing Sum Insured items to Locations before Review & Announce.')
    }
    sumInsuredFacilityMode = facility
  }
  const hasNonFacilityReinsurer = computed(() => swissCglScope(draft) || selectedDraftReinsurers.value.some((row) => !isFacilityName(row.name)))
  const totalSumInsured = computed(() => RICaseCalculations.totalSumInsured(draft))
  const draftSumInsuredWarning = computed(() => isStandardCgl(draft) || isStp(draft) || draft.classOfBusiness === 'Electronic Equipment' ? null : sumInsuredLimitWarning(draft))
  const lossRecordSummary = computed(() => lossRecordSummaryFor(draft))
  const lossRecordYearsMin = computed(() => validLossRecordYears(0, draft) ? 0 : 1)
  const installmentAllocations = computed(() => installmentAllocationsFor(draft))
  const installmentStatus = computed(() => installmentValidationFor(draft))
  const splitStatus = computed(() => splitValidationFor(draft))

  const isEditing = computed(() => Boolean(editingCaseUid.value))
  const entryClasses = ['Property', 'Commercial General Liability', 'Stock Throughput', 'Product Recall', 'Electronic Equipment']
  const classDisplayOrder = ["Property", "Personal Accident", "Commercial General Liability", "Product Recall", "Products Recall", "Marine Cargo", "Stock Throughput", "Electronic Equipment", "Jewelers Block", "Fine Art", "Terrorism"]

  const caseEntryAllowed = value => overseaEnabled(value) ? overseaClasses.includes(value?.classOfBusiness) : cglXolScope(value) || value?.classOfBusiness === 'Property' && value?.reinsuranceStructure === 'XOL' || ['QS', 'FACULTATIVE'].includes(String(value?.reinsuranceStructure || '').trim().toUpperCase()) && entryClasses.includes(value?.classOfBusiness)

  const isEndorsementDraft = computed(() => Boolean(draft.parentTwRef))
  watch(isCglInformation, (standardCgl) => {
    if (activeView.value !== 'case-create') return
    if (!isEditing.value && !draft.parentTwRef && !draft.renewedFromTwRef
      && [FIXED_TEXT.interest, CGL_INTEREST].includes(draft.interest)) {
      draft.interest = standardCgl ? CGL_INTEREST : FIXED_TEXT.interest
    }
    recomputeType()
  })
  const auwRefLocked = computed(() => Boolean(draft.parentTwRef) || isEditing.value && editingOriginalStatus.value !== 'draft' && draft.twRefSource === 'auw_manual')
  const selectedDataIssues = computed(() => financialIssues(selectedCase.value?.payload))
  const selectedPayload = computed(() => {
    const payload = displayPayload(selectedCase.value?.payload)
    const fixed = fixedFacilityInterest(payload)
    return fixed ? { ...payload, interest: fixed } : payload
  })
  const {
    documentsLoading, documentsSaving, caseDocuments, generatedWordFiles, generatedWordHistory,
    documentCoverage, signedSlipReminder, documentForm, documentFileList, documentKindLabel,
    resetCaseDocuments, onDocumentKindChange, onDocumentFileChange, onDocumentFileRemove,
    loadCaseDocuments, uploadCaseDocument, toggleDocumentSelection, downloadCaseDocument, deleteCaseDocument,
  } = useCaseDocuments({
    selectedCase, selectedPayload, draft, can,
    onEvidenceChanged: () => { announceConfirmed.value = false },
  })
  const selectedMoney = (value,currency) => selectedDataIssues.value.length ? 'Pending confirmation' : formatMoney(value,currency)
  const draftClauseDetails = computed(() => recallScope(draft) ? UNIVERSAL_CLAUSES.map(row => ({...row})) : resolveClauseTitles(draft.clauseDetails, mdmRecords.value, draft))
  const selectedSumInsuredIssues = computed(() => isStp(selectedPayload.value) || selectedPayload.value.classOfBusiness === 'Electronic Equipment' ? [] : sumInsuredPlacementIssues(selectedPayload.value))
  const selectedSumInsuredWarning = computed(() => isStandardCgl(selectedPayload.value) || isStp(selectedPayload.value) || selectedPayload.value.classOfBusiness === 'Electronic Equipment' ? null : sumInsuredLimitWarning(selectedPayload.value))
  const selectedOverview = computed(() => {
    const payload = selectedPayload.value
    const legs = selectedDataIssues.value.length ? pendingTotals() : RICaseCalculations.totals(payload)
    const flipped = legs.leg1 < 0
    return {
      totalOrderHereon: RICaseCalculations.totalOrderHereon(payload),
      totalSumInsured: RICaseCalculations.totalSumInsured(payload),
      avgRate: (newCgl(payload) || recallScope(payload)) ? (selectedCase.value?.adjRate || 'N/A') : RICaseCalculations.avgRateText(payload),
      legs,
      legLabels: flipped
        ? { leg1: 'Net Premium to Cedant', leg2: 'Net Premium from Reinsurer' }
        : { leg1: 'Net Premium from Cedant', leg2: 'Net Premium to Reinsurer' },
      displayLegs: {
        leg1: flipped ? Math.abs(legs.leg1) : legs.leg1,
        leg2: flipped ? Math.abs(legs.leg2) : legs.leg2,
        leg3: flipped ? Math.abs(legs.leg3) : legs.leg3
      },
      installments: installmentAllocationsFor(payload),
      lossRecordSummary: lossRecordSummaryFor(payload),
      clauseDetails: recallScope(payload) ? UNIVERSAL_CLAUSES.map(row => ({...row})) : resolveClauseTitles(payload.clauseDetails?.length ? payload.clauseDetails : UNIVERSAL_CLAUSES, mdmRecords.value, payload).sort(compareClauses)
    }
  })
  const isQsWordCase = computed(() => usesStoredQsWord('cover', selectedPayload.value))
  watch(() => selectedCase.value?.caseUid, () => { generatedWordFiles.value = []; generatedWordHistory.value = []; generatedWordIssues.value = [] })
  const generatedDocumentCase = computed(() => {
    const payload = selectedPayload.value || {}
    const normalizedReinsured = String(payload.reinsured || '').trim().toLowerCase()
    const reinsuredMaster = mdmRecords.value.find((row) =>
      row.entityType === 'reinsured' && String(row.name || '').trim().toLowerCase() === normalizedReinsured
    )
    const aeName = String(payload.ae || '').trim()
    const aePerson = personnelRecords.value.find((row) => Number(row.id) === Number(payload.aePersonnelId))
    return {
      ...payload,
      caseUid: selectedCase.value?.caseUid || '',
      caseRowVersion: selectedCase.value?.rowVersion,
      twRef: selectedCase.value?.twRef || payload.twRef || '',
      status: selectedCase.value?.status || payload.status || 'draft',
      reinsuredAddress: payload.reinsuredAddress || reinsuredMaster?.payload?.address || '',
      aeName,
      aeEmail: payload.aePersonnelId ? String(aePerson ? aePerson.email || '' : payload.aeResolvedEmail || '').trim() : String(payload.aeEmail || '').trim(),
      clauseDetails: selectedOverview.value.clauseDetails
    }
  })
  // 2026-10-29：批單加費出 Debit Note、退費出 Credit Note（Credit Note 只開放 TWD）；保費為 0 不出。
  const endorsementNoteKind = computed(() => {
    const payload = selectedPayload.value || {}
    if (!String(payload.parentTwRef || '').trim()) return ''
    const premium = Number(payload.originalPremium)
    return !Number.isFinite(premium) || premium === 0 ? '' : premium > 0 ? 'debit' : 'credit'
  })
  const endorsementNoteIssue = computed(() => {
    const kind = endorsementNoteKind.value, payload = selectedPayload.value || {}
    if (!kind) return ''
    if (propertyEnabled(payload) && Number(RICaseCalculations.totals(payload).leg1) === 0) return 'The net amount for this Note is 0, so no document is generated.'
    if (!selectedCase.value?.twRef || !['posted', 'closed'].includes(selectedCase.value?.status)) return `${kind === 'credit' ? 'Credit' : 'Debit'} Note is available after the endorsement is Announced.`
    const currency = String(payload.currency ?? '').trim().toUpperCase()
    if (kind === 'credit' && !['TWD', 'USD'].includes(currency)) return 'Credit Note generation is available only for TWD and USD.'
    if (kind === 'debit' && !['USD', 'TWD'].includes(currency)) return 'Debit Note generation is available only for USD and TWD. The receiving bank account for other currencies is pending confirmation.'
    if (payload.installmentEnabled !== true && !/^\d{4}-\d{2}-\d{2}$/.test(String(payload.endoEffectiveDate || ''))) return 'Complete the endorsement Effective Date before generating this document.'
    if (payload.installmentEnabled !== true && !(Number.isInteger(Number(payload.paymentTermsDays)) && Number(payload.paymentTermsDays) >= 15)) return 'Complete valid Cedant Collection Days (an integer of at least 15) before generating this document.'
    return ''
  })
  function unsupportedDebitBankCurrency(caseData) {
    return ['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())
      && !['USD', 'TWD'].includes(String(caseData?.currency ?? '').trim().toUpperCase())
  }
  function missingDebitPaymentTerms(caseData) {
    if (caseData?.installmentEnabled === true || !['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())) return false
    const valid = (value) => Number.isInteger(Number(value)) && Number(value) >= 15
    const defaultValid = valid(caseData?.paymentTermsDays)
    const reinsurers = Array.isArray(caseData?.reinsurers) ? caseData.reinsurers : []
    return reinsurers.some(row => !isAuwReinsurer(row?.name) && !isAllianzTarget(caseData,row?.name) && !(isGreatAmericanTarget(caseData,row?.name) || isQbeTarget(caseData,row?.name)) && !(isSwissPropertyCase(caseData) && isSwissFacility(row?.name)) && !valid(row?.paymentTermsDays))
  }
  function missingDebitInstallmentBaseDates(caseData) {
    if (caseData?.installmentEnabled !== true || !['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())) return false
    const valid = (value) => {
      if (typeof value !== 'string' || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) || value.startsWith('0000-')) return false
      const date = new Date(`${value}T00:00:00Z`)
      return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value
    }
    const installments = caseData?.performanceInstallments
    return !Array.isArray(installments) || !installments.length || installments.some(row => !valid(row?.paymentBaseDate))
  }
  function missingDebitInstallmentPaymentTerms(caseData) {
    if (caseData?.installmentEnabled !== true || !['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())) return false
    const valid = (value) => Number.isInteger(Number(value)) && Number(value) >= 15
    const installments = Array.isArray(caseData?.performanceInstallments) ? caseData.performanceInstallments : []
    const reinsurers = Array.isArray(caseData?.reinsurers) ? caseData.reinsurers : []
    return installments.some(installment => !valid(installment.paymentTermsDays) || reinsurers.some((reinsurer, index) => !isAuwReinsurer(reinsurer?.name) && !isAllianzTarget(caseData,reinsurer?.name) && !(isGreatAmericanTarget(caseData,reinsurer?.name) || isQbeTarget(caseData,reinsurer?.name)) && !(isSwissPropertyCase(caseData) && isSwissFacility(reinsurer?.name)) && !valid(installment?.reinsurerPaymentTerms?.[`r${index + 1}`])))
  }
  function missingDebitInstallmentAllocation(caseData) {
    if (caseData?.installmentEnabled !== true || !['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())) return false
    const installments = Array.isArray(caseData?.performanceInstallments) ? caseData.performanceInstallments : []
    const filled = (value) => Boolean(String(value ?? '').trim())
    return installments.length > 0 && installments.some(row => !filled(row?.premium) && !filled(row?.ratio))
  }
  function invalidDebitInstallmentAllocation(caseData) {
    if (caseData?.installmentEnabled !== true || !['QS', 'XOL'].includes(String(caseData?.reinsuranceStructure || '').trim())) return false
    const installments = Array.isArray(caseData?.performanceInstallments) ? caseData.performanceInstallments : []
    return installments.some(row => {
      const premium = Number(row?.premium)
      const value = Number.isFinite(premium) && row?.premium !== '' && row?.premium != null ? premium : Number(row?.ratio)
      return !Number.isFinite(value) || value <= 0
    })
  }
  const selectedReinsurers = computed(() => {
    const seen = new Set()
    return (Array.isArray(selectedPayload.value.reinsurers) ? selectedPayload.value.reinsurers : [])
      .map((row) => ({ key: reinsurerKey(row?.name), label: String(row?.name || '').trim() }))
      .filter((row) => row.key && !seen.has(row.key) && seen.add(row.key))
  })
  const documentReadinessText = computed(() => {
    if (overseaEnabled(selectedPayload.value)) return documentCoverage.value.ready
      ? 'RI Broker note selected. Confirm the note, Brokerage amount and actual receipt / payment date before Announce.'
      : `Not ready to Announce. Upload and select the foreign RI Broker ${selectedPayload.value.parentTwRef ? 'Debit Note or Credit Note' : 'Credit Note'} for this case.`
    const coverage = documentCoverage.value
    if (coverage.ready) return 'Documents complete. This case is ready for the Review & Announce confirmation step.'
    const needs = []
    if (!coverage.offer) needs.push(selectedPayload.value.parentTwRef ? 'Endorsement' : 'Offer Slip')
    if ((coverage.missing || []).length) needs.push(`Signed Slip or Confirmation E-mail for ${coverage.missing.map(displayReinsurerName).join(', ')}`)
    if (!coverage.required?.length) needs.push('at least one named reinsurer in Schedule of Security')
    return `Not ready to Announce. Missing ${needs.join('; ')}.`
  })
  const selectedAnnounceIssues = computed(() => {
    if (selectedDataIssues.value.length) return selectedDataIssues.value.map(i => i.label)
    const issues = collectPayloadAnnounceIssues(selectedPayload.value)
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(generatedDocumentCase.value.aeEmail || '')) issues.push('Account Executive must have a valid Email.')
    return issues
  })
  const caseDetailTabLabel = computed(() => ({ documents: 'Documentation', soa: 'SOA / Transactions', claims: 'Claim', endorsements: 'Endorsements', reminders: 'Reminders', history: 'History' }[caseDetailTab.value] || 'Case detail'))
  function reconciliationRefFor(caseData, transaction) {
    const leg = String(transaction?.legType || '')
    if (transaction?.facilityNet) {
      if (leg.startsWith('Leg 1')) return String(transaction.facilityStatementNo || '')
      if (leg.startsWith('Leg 2')) return String(caseData?.reinsurers?.[transaction.reinsurerIdx]?.facilityReference || '')
      return ''
    }
    const isClaim = leg.startsWith('Claim')
    const cedantFacing = isClaim ? leg.startsWith('Claim Leg 2') : leg.startsWith('Leg 1')
    const reinsurerFacing = isClaim ? leg.startsWith('Claim Leg 1') : leg.startsWith('Leg 2')
    if (cedantFacing) return String(caseData?.statementNo || '')
    if (reinsurerFacing) {
      const index = Number.isInteger(transaction?.reinsurerIdx) ? transaction.reinsurerIdx : -1
      return index >= 0 ? String(caseData?.reinsurers?.[index]?.settlementRef || '') : ''
    }
    return ''
  }
  const selectedCaseTransactions = computed(() => (Array.isArray(selectedPayload.value.transactions) ? selectedPayload.value.transactions : []).map((transaction, index) => ({
    ...transaction,
    displayTxNo: transactionNumber(transaction.txNo),
    displayLabel: transactionRecipient(transaction, selectedPayload.value),
    displayParty: transactionParty(transaction, selectedPayload.value),
    key: `${transaction.txNo || 'transaction'}:${index}`,
    sourceLabel: transaction.source === 'claim' ? 'Claim' : (selectedPayload.value.parentTwRef && Number(selectedPayload.value.originalPremium) < 0 ? 'Return premium' : 'Premium'),
    paymentDirection: paymentDirection(transaction),
    reconciliationRef: reconciliationRefFor(selectedPayload.value, transaction),
    settlement: transaction.paymentScheduleSettlement || (transaction.source === 'claim' ? (transaction.settlement === 'settled' ? 'settled' : 'open') : 'not_tracked')
  })))
  const currentHeader = computed(() => {
    if (activeView.value === 'case-create' && isEditing.value) {
      return { ...headers['case-create'], kicker: 'Placement · Draft', title: draft.parentTwRef ? 'New endorsement' : 'Account', subtitle: draft.parentTwRef ? ('Endorsement to ' + draft.parentTwRef) : 'Draft — versioned update' }
    }
    if (activeView.value === 'case-detail' && selectedCase.value) {
      const payload = selectedPayload.value
      return {
        ...headers['case-detail'],
        title: selectedCase.value.twRef ? displayTwRef(selectedCase.value) : 'Draft · not assigned',
        subtitle: `${payload.facilityName || payload.originalInsured || (overseaEnabled(payload) ? 'Oversea Business' : 'Unnamed case')} · ${statusLabel(selectedCase.value.status)}`
      }
    }
    return headers[activeView.value] || headers.cases
  })
  watchEffect(() => setHeader(currentHeader.value))

  const filteredCases = computed(() => {
    const needle = filters.search.trim().toLowerCase()
    return cases.value.filter((row) => {
      if (filters.status !== 'all' && row.status !== filters.status) return false
      if (filters.year !== 'all' && String((row.effectiveDate || (overseaEnabled(row) ? row.receiptPaymentDate : '')) || row.updatedAt || '').slice(0, 4) !== filters.year) return false
      if (filters.className !== 'all' && row.className !== filters.className) return false
      if (filters.reinsured !== 'all' && row.reinsured !== filters.reinsured) return false
      if (filters.aeName !== 'all' && row.aeName !== filters.aeName) return false
      if (filters.reinsurer !== 'all' && !(Array.isArray(row.reinsurers) ? row.reinsurers : []).includes(filters.reinsurer)) return false
      if (!needle) return true
      return [displayTwRef(row), row.twRef, row.manualTwRef, ...(row.previousTwRefs || []), row.originalInsured, row.originalInsuredCn, row.reinsured, row.className, row.aeName, ...(Array.isArray(row.reinsurers) ? row.reinsurers : [])]
        .some((value) => String(value || '').toLowerCase().includes(needle))
    })
  })

  function round2(value) {
    const number = Number(value)
    return Math.round(((Number.isFinite(number) ? number : 0) + Number.EPSILON) * 100) / 100
  }

  function installmentAllocationsFor(caseData) {
    if (!caseData?.installmentEnabled) return []
    const rows = Array.isArray(caseData.performanceInstallments) ? caseData.performanceInstallments : []
    const totalPremium = Number(caseData.originalPremium || 0)
    const periodAmounts = premiumPeriodAmounts(caseData)
    const allocations = rows.map((row, i) => ({
      ...row,
      premium: totalPremium === 0 ? 0 : Number(row?.premium || 0),
      ratio: totalPremium === 0 || caseData.parentTwRef ? Number(row?.ratio || 0) / 100 : Number(row?.premium || 0) / totalPremium,
      income: periodAmounts[i]?.leg3 || 0
    }))
    return allocations
  }

  function installmentCountErrorFor(caseData) {
    if (caseData?.installmentEnabled !== true) return ''
    const rows = Array.isArray(caseData.performanceInstallments) ? caseData.performanceInstallments : []
    return rows.length < 2 ? 'Premium Installments requires at least two installments. Turn it off for a single payment.' : ''
  }

  function installmentValidationFor(caseData) {
    if (!caseData?.installmentEnabled) return { valid: true, message: '' }
    const rows = Array.isArray(caseData.performanceInstallments) ? caseData.performanceInstallments : []
    const countError = installmentCountErrorFor(caseData)
    if (countError) return { valid: false, message: countError }
    if (caseData.parentTwRef && !overseaEnabled(caseData)) {
      const ratios=rows.map(r=>Number(r.ratio)), scaled=ratios.map(r=>Math.round(r*1e8))
      if (ratios.some((r,i)=>!Number.isFinite(r)||r<=0||r>100||Math.abs(r*1e8-scaled[i])>1e-5) || scaled.reduce((a,b)=>a+b,0)!==10000000000) return {valid:false,message:'Installment ratios must be greater than 0, total 100%, and have at most 8 decimal places.'}
      const values=[caseData.originalPremium,...(caseData.reinsurers||[]).map(r=>r.premium)]
      if (values.some(v=>!filled(v)||!Number.isFinite(Number(v))||Number(v)===0||propertyPeriodAllocate(Number(v),ratios,caseData).some(amount=>amount===0))) return {valid:false,message:'100% Premium and every Reinsurer Premium must have a nonzero amount in every installment.'}
      if (rows.some((r,i)=>!/^\d{4}-\d{2}-\d{2}$/.test(r.paymentBaseDate||'') || r.paymentBaseDate<(caseData.endoEffectiveDate||'') || r.paymentBaseDate>(caseData.policyTo||'') || i>0 && r.paymentBaseDate<=rows[i-1].paymentBaseDate)) return {valid:false,message:'Payment Base Dates must be strictly increasing, from the endorsement effective date through expiry.'}
      const now=new Date(), thisMonth=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}`
      if (rows.some(r=>String(r.performanceMonth||'')<String(r.paymentBaseDate||'').slice(0,7) || String(r.performanceMonth||'')<thisMonth)) return {valid:false,message:'Performance Month cannot be earlier than the Payment Base Date or Announce month.'}
    }
    if (rows.some((row) => !/^\d{4}-\d{2}$/.test(String(row?.performanceMonth || '')))) return { valid: false, message: 'Every installment needs a performance month.' }
    if (rows.some((row) => !/^\d{4}-\d{2}-\d{2}$/.test(String(row?.paymentBaseDate || '')))) return { valid: false, message: 'Every installment needs a payment base date.' }
    const totalPremium = Number(caseData.originalPremium || 0)
    if (totalPremium === 0 || caseData.parentTwRef) {
      const sum = rows.reduce((total, row) => total + Number(row?.ratio || 0), 0)
      if (rows.some((row) => Number(row?.ratio || 0) <= 0) || Math.abs(sum - 100) > 0.0001) return { valid: false, message: 'Installment ratios must be greater than 0 and total 100%.' }
    } else {
      const invalid = rows.some((row) => row?.premium === '' || row?.premium === null || row?.premium === undefined || !Number.isFinite(Number(row.premium)))
      if (invalid) return { valid: false, message: 'Enter the Premium for every installment.' }
      if (rows.some((row) => Number(row.premium) * totalPremium < 0)) return { valid: false, message: 'Installment Premium must have the same sign as 100% Premium.' }
      const sum = rows.reduce((total, row) => total + Number(row.premium), 0)
      if (Math.abs(sum - totalPremium) > 0.01) return { valid: false, message: 'Installment Premium total must equal 100% Premium.' }
    }
    return { valid: true, message: 'Installment allocation is complete.' }
  }

  function addInstallment() {
    if(fixedCedant(draft))draft.paymentTermsDays=90
    const first=!draft.performanceInstallments.length, base=draft.parentTwRef ? draft.endoEffectiveDate : draft.policyFrom, initial=first ? base || '' : ''
    const month=initial ? (draft.parentTwRef ? [initial.slice(0,7),new Date().toLocaleDateString('en-CA').slice(0,7)].sort().at(-1) : initial.slice(0,7)) : ''
    draft.performanceInstallments.push({ clientKey: clientKey(), id: `I${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, performanceMonth:month, paymentBaseDate:initial, paymentBaseDateManual:false, performanceMonthManual:false, paymentTermsDays:draft.paymentTermsDays, reinsurerPaymentTerms:Object.fromEntries(draft.reinsurers.map((r,i)=>['r'+(i+1),r.paymentTermsDays])), premium:null, ratio:null })
  }
  function periodProductionConfirmed(row) {
    return (draft.confirmedProductionKeys || []).some(key => String(key).split(':').slice(1,-1).join(':') === row.id)
  }
  function propertyInputLocked(field, index = null, period = null) {
    if (draft.parentTwRef && (['currency','split','cedantDays','riDays'].includes(field) || ['policyFrom','policyTo'].includes(field) && (!endorsementFieldsUnlocked.value || !(draft.endoTypes || []).includes('Period')))) return true
    if (!propertyEnabled(draft) || !isEditing.value || ['draft','reversed'].includes(editingOriginalStatus.value)) return false
    const txs=(draft.transactions || []).filter(t=>t && t.source!=='claim' && !t.reversed && !t.isReversalEntry)
    const settled=(leg,ri=null,pid=null)=>txs.some(t=>t.settlement==='settled' && (!leg || t.legType===leg) && (ri===null || Number(t.reinsurerIdx)===ri) && (pid===null || t.installmentId===pid))
    const confirmed=(draft.confirmedProductionKeys || [])
    const riConfirmed=index!==null && confirmed.some(k=>String(k).endsWith(':R'+index))
    if (['ae','split'].includes(field)) return confirmed.length>0 || settled('Leg 3')
    if (field==='performanceMonth') return periodProductionConfirmed(period)
    if (field==='paymentBaseDate') return settled('Leg 1',null,period.id) || settled('Leg 2',null,period.id)
    if (field==='cedantDays') return settled('Leg 1',null,period?.id || null)
    if (field==='riDays') return settled('Leg 2',index,period?.id || null)
    if (['policyFrom','policyTo','currency'].includes(field)) return confirmed.length>0 || settled(null) || (draft.paymentEntries || []).length>0
    if (field==='cedantMoney') return settled('Leg 1')
    if (field==='riMoney') return settled('Leg 2',index) || settled('Leg 3',index)
    return false
  }
  function onInstallmentDateChange(row) {
    if (!keyInScope(draft) && !draft.parentTwRef) return
    row.paymentBaseDateManual = true
    if (!row.performanceMonthManual && !periodProductionConfirmed(row)) {
      const base=(row.paymentBaseDate || '').slice(0,7), now=new Date(), month=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}`
      row.performanceMonth = draft.parentTwRef && base ? [base,month].sort().at(-1) : base
    }
  }
  function onInstallmentMonthChange(row) { if (keyInScope(draft) || draft.parentTwRef) row.performanceMonthManual = true }
  watchEffect(() => {
    if (!cglXolScope(draft) && !draft.parentTwRef) return
    const cedant=draft.paymentTermsDays, terms=draft.reinsurers.map(r=>r.paymentTermsDays)
    for(const row of draft.performanceInstallments) {
      row.paymentTermsDays=cedant
      row.reinsurerPaymentTerms ||= {}
      terms.forEach((days,i)=>{row.reinsurerPaymentTerms['r'+(i+1)]=days})
    }
  })
  function onSplitPctChange(index, value) {
    if (!keyInScope(draft)) return
    const first = index === 0 ? Number(value) : 100-Number(value)
    draft.splitParties[0].pct=first; draft.splitParties[1].pct=100-first
  }
  watch(() => draft.policyFrom, value => {
    if (!keyInScope(draft)) return
    const first = draft.performanceInstallments[0]
    if (first && !first.paymentBaseDateManual) {
      first.paymentBaseDate=value || ''
      if (!first.performanceMonthManual) first.performanceMonth=(value || '').slice(0,7)
    }
  })
  watch(() => draft.endoEffectiveDate, value => {
    if (!draft.parentTwRef) return
    const first=draft.performanceInstallments[0]
    if(first && !first.paymentBaseDateManual) { first.paymentBaseDate=value || ''; if(!first.performanceMonthManual) { const now=new Date(), month=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}`; first.performanceMonth=value ? [value.slice(0,7),month].sort().at(-1) : '' } }
  })
  function removeInstallment(index) { draft.performanceInstallments.splice(index, 1) }
  function onInstallmentToggle(enabled) {
    if (enabled) while(draft.performanceInstallments.length<2) addInstallment()
  }
  function installmentRowInvalid(index, key) {
    if (!reviewAttempted.value || !draft.installmentEnabled) return false
    const row = draft.performanceInstallments[index] || {}
    if (key === 'performanceMonth') return !/^\d{4}-\d{2}$/.test(String(row.performanceMonth || ''))
    if (key === 'paymentBaseDate') return !/^\d{4}-\d{2}-\d{2}$/.test(String(row.paymentBaseDate || ''))
    if (key === 'ratio') return Number(row.ratio || 0) <= 0
    return row.premium === '' || row.premium === null || row.premium === undefined || !Number.isFinite(Number(row.premium))
  }

  function splitValidationFor(caseData) {
    if (!caseData?.splitEnabled) return { valid: true, message: '' }
    const parties = Array.isArray(caseData.splitParties) ? caseData.splitParties : []
    if (parties.length !== 2) return { valid: false, message: 'Performance Split requires exactly two people.' }
    const names = parties.map((row) => String(row?.name || '').trim().toLowerCase())
    if (names.some((name) => !name) || new Set(names).size !== 2) return { valid: false, message: 'Select two different people.' }
    const personnelIds = parties.map((row) => Number(row?.personnelId))
    if (personnelIds.some((id) => !Number.isInteger(id) || id < 1) || new Set(personnelIds).size !== 2) {
      return { valid: false, message: 'Select two different active Personnel records.' }
    }
    if (keyInScope(caseData)) {
      const issue=[...propertyIssues(caseData),...cglQsIssues(caseData),...cglXolIssues(caseData)].find(i=>i.field==='splitParties');if(issue)return {valid:false,message:issue.label}
      for (let i=0;i<parties.length;i++) {const person=personnelRecords.value.find(p=>Number(p.id)===Number(parties[i].personnelId));if(person && ((i===0)!==(person.roleCode==='sales'))) return {valid:false,message:'Select Reinsurance Staff first and non-Reinsurance Staff for Other Staff.'}}
    }
    const percentages = parties.map((row) => Number(row?.pct))
    if (percentages.some((value) => !Number.isFinite(value) || value <= 0)) return { valid: false, message: 'Each split percentage must be greater than 0.' }
    const total = percentages.reduce((sum, value) => sum + value, 0)
    if (Math.abs(total - 100) > 0.0001) return { valid: false, message: `Split percentages must total 100% (currently ${formatAmount(total)}%).` }
    return { valid: true, message: 'Performance Split is complete.' }
  }

  function onSplitToggle(enabled) {
    if(enabled && keyInScope(draft)){draft.splitParties[0].pct ??=40;draft.splitParties[1].pct ??=60}
    if (enabled && keyInScope(draft)) {
      draft.splitParties = [{ clientKey: clientKey(), personnelId: null, name: '', pct: 40 },{ clientKey: clientKey(), personnelId: null, name: '', pct: 60 }]
      return
    }
    if (!enabled || draft.splitParties.length === 2) return
    draft.splitParties = [
      { clientKey: clientKey(), personnelId: null, name: '', pct: null },
      { clientKey: clientKey(), personnelId: null, name: '', pct: null }
    ]
  }
  function splitPartyInvalid(index, key) {
    if (!reviewAttempted.value || !draft.splitEnabled) return false
    const row = draft.splitParties[index] || {}
    if (key === 'name') {
      const name = String(row.name || '').trim().toLowerCase()
      const personnelId = Number(row.personnelId)
      return !name || !Number.isInteger(personnelId) || personnelId < 1
        || draft.splitParties.some((item, itemIndex) => itemIndex !== index
          && (Number(item?.personnelId) === personnelId || String(item?.name || '').trim().toLowerCase() === name))
    }
    const pct = Number(row.pct)
    return !Number.isFinite(pct) || pct <= 0
  }

  function lossRecordSummaryFor(caseData) {
    const rows = Array.isArray(caseData?.lossRecord) ? caseData.lossRecord : []
    const years = Number(caseData?.lossRecordYears || 0)
    const subject = rows.length === 0 ? 'Loss Clean' : `${rows.length} ${rows.length === 1 ? 'loss' : 'losses'}`
    if (filled(caseData?.lossRecordYears) && years === 0 && rows.length === 0
      && caseData?.newOrRenew === 'New' && !filled(caseData?.renewedFromTwRef)) return 'Loss Clean since operation.'
    if (!Number.isInteger(years) || years <= 0) return `${subject} — history period not specified`
    return `${subject} in the past ${years} ${years === 1 ? 'year' : 'years'}`
  }
  function addLossRecord() {
    if (Number(draft.lossRecordYears) === 0 && filled(draft.lossRecordYears)) return
    draft.lossRecord.push({ clientKey: clientKey(), date: '', cause: '', lossPaid: null, ...(recallScope(draft) ? { currency: draft.currency || '' } : {}) })
  }
  function removeLossRecord(index) { draft.lossRecord.splice(index, 1) }
  function lossRowInvalid(index, key) {
    if (!reviewAttempted.value) return false
    const row = draft.lossRecord[index] || {}
    return !filled(row[key])
  }

  function resetDraft() {
    previousMixedInterest = null
    sectionEditEpoch++
    editingEndorsementSection.value = ''
    sectionEditTransition.value = false
    sectionEditBaseline = ''
    editingInsuredMaster.value=null
    autoPolicyTo = ''
    const fresh = emptyDraft()
    replaceDraft(fresh)
    sumInsuredFacilityMode = null
    openSections.value = [...OPEN_SECTIONS]
    saveMessage.value = ''
    reviewAttempted.value = false
    lossSaveAttempted.value = false
    manualRefSaveAttempted.value = false
    reviewDialogVisible.value = false
    editingCaseUid.value = ''
    editingRowVersion.value = null
    editingAccountingBaseline.value = {}
    editingOriginalStatus.value = 'draft'
    Object.assign(caseClauseDraft, { code: '', title: '' })
    currencyEdited=false
    draftCreationKey=clientKey()+clientKey()
    draftWorkspaceToken=newPageToken()
    draftFamily.value=''
    draftAutosave.reset()
    draftBaseline = draftSignature()
  }

  function startNewCase() {
    resetDraft()
    draft.currency = 'TWD'
    draft.paymentTermsDays = 90
    draft.cedantTermsBasis = 'case'
    draft.taxPct = 1
    draft.ae = auth.principal?.name || ''
    draft.aePersonnelId = auth.principal?.personnelId || auth.principal?.id || null
    draft.reinsurers.forEach((row) => { row.taxPct = 1 })
    activeView.value = 'case-create'
    if (!mdmRecords.value.length) loadMasterData()
    loadPersonnelOptions()
    window.scrollTo({ top: 0 })
    draftAutosave.reset()
    draftBaseline = draftSignature()
  }
  function onPolicyFromChange(value) {
    if (isEndorsementDraft.value || (isEditing.value && editingOriginalStatus.value !== 'draft')
      || (draft.policyTo && draft.policyTo !== autoPolicyTo)) return
    if (value && !/^\d{4}-\d{2}-\d{2}$/.test(value)) return
    if (!value) {
      draft.policyTo = ''
      autoPolicyTo = ''
      return
    }
    const [year, month, day] = value.split('-').map(Number)
    const nextYear = year + 1
    const lastDay = new Date(Date.UTC(nextYear, month, 0)).getUTCDate()
    autoPolicyTo = `${nextYear}-${String(month).padStart(2, '0')}-${String(Math.min(day, lastDay)).padStart(2, '0')}`
    draft.policyTo = autoPolicyTo
  }
  watch(() => draft.policyFrom, (value) => {
    if (activeView.value === 'case-create') onPolicyFromChange(value)
  })
  // New CGL drafts and renewals use the policy inception date; existing drafts and endorsements keep their names.
  watch(() => [draft.policyFrom, draft.classOfBusiness, draft.parentTwRef, draft.swissCglNamePolicy, ...(draft.reinsurers || []).map(r => r?.name)].join('|'), () => {
    if (activeView.value !== 'case-create' || draft.parentTwRef || (isEditing.value && draft.swissCglNamePolicy !== 'effective-date-2027-v1')) return
    if (String(draft.classOfBusiness || '').trim().toLowerCase() !== 'commercial general liability' || !/^\d{4}-\d{2}-\d{2}$/.test(draft.policyFrom || '')) return
    const names = ['Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)', 'Swiss Re Asia Pte. Ltd. (Facility)']
    const selected = draft.policyFrom >= '2027-01-01' ? names[1] : names[0]
    for (const row of draft.reinsurers || []) {
      if (names.some(name => name.toLowerCase() === String(row?.name || '').trim().replace(/\s+/g, ' ').toLowerCase())) row.name = selected
    }
  }, { flush: 'post' })
  function onPolicyFromTimeChange(value) {
    if (['00:00', '12:00'].includes(value) && !propertyInputLocked('policyTo')) draft.policyToTime = value
  }
  const sectionEditorBusy = computed(() => sectionEditTransition.value || saving.value || reviewPreparing.value || announcing.value)
  const sectionSnapshot = () => JSON.stringify({ case: plainDraft(), pendingClause: { ...caseClauseDraft } })
  async function editEndorsementSection(next = '') {
    if (!draft.parentTwRef || sectionEditorBusy.value || ['security', 'split', 'cedantPremium'].includes(next)) return
    const previous = editingEndorsementSection.value
    if (previous === next) return
    const epoch = sectionEditEpoch
    sectionEditTransition.value = true
    try {
      if (previous) {
        const saved = relaxedDraft.value ? await draftAutosave.flush(true)
          : sectionEditBaseline === sectionSnapshot() || Boolean(await saveDraft({ stayInForm: true }))
        if (epoch !== sectionEditEpoch) return
        if (!saved) {
          openSections.value = [...new Set([...openSections.value, previous])]
          ElMessage.error(autosaveError.value || 'Save this section successfully before closing or editing another section.')
          return
        }
      }
      editingEndorsementSection.value = next
      sectionEditBaseline = next ? sectionSnapshot() : ''
      openSections.value = [...new Set(openSections.value.filter(name => name !== previous).concat(next ? [next] : []))]
    } finally { if (epoch === sectionEditEpoch) sectionEditTransition.value = false }
  }
  const finishEndorsementSection = () => editEndorsementSection('')
  watch(openSections, sections => {
    if (loading.value || sectionEditTransition.value || !draft.parentTwRef || !editingEndorsementSection.value) return
    if (!sections.includes(editingEndorsementSection.value)) void finishEndorsementSection()
  })
  async function mayLeaveDraft() {
    if (activeView.value !== 'case-create') return true
    if (relaxedDraft.value && (!editingCaseUid.value || leaseState.caseToken)) {
      if (await draftAutosave.flush(true)) return true
    }
    const dirty = relaxedDraft.value ? draftAutosave.isDirty() : draftSignature() !== draftBaseline
    if (!dirty) return true
    try { await ElMessageBox.confirm('There are unsaved changes. Save them first or discard them to leave.', 'Unsaved changes', { confirmButtonText: 'Discard and leave', cancelButtonText: 'Stay and save', type: 'warning' }); return true }
    catch { return false }
  }
  async function cancelNewCase() { if(!await mayLeaveDraft())return; resetDraft();await workspaceLeases.releaseCase();activeView.value='cases';await loadData();window.scrollTo({top:0}) }
  async function backToCases() { await workspaceLeases.releaseCase(); selectedCase.value = null; caseDetailTab.value = 'overview'; activeView.value = 'cases'; window.scrollTo({ top: 0 }) }

  function reinsurerKey(value) { return String(value || '').trim().toLowerCase().replace(/\s+/g, ' ') }
  function displayReinsurerName(value) {
    return selectedReinsurers.value.find((row) => row.key === reinsurerKey(value))?.label || value || '—'
  }
  // 同 Alpha downloadGeneratedDocument；產生程式與 VM 的 API 串接在 ../alpha/documents
  async function downloadGeneratedDocument(kind, format) {
    if(selectedDataIssues.value.length)return ElMessage.error('Case data is invalid. Amounts are pending confirmation. Correct the saved data before continuing.')
    if (!selectedCase.value || !can('documents.read')) return
    if (kind === 'endorsement' && (!selectedCase.value.twRef || !['posted','closed'].includes(selectedCase.value.status))) return ElMessage.warning('The formal Endorsement is available after successful Announce.')
    if (selectedPayload.value.parentTwRef && ['debit', 'credit'].includes(kind)) {
      if (kind !== endorsementNoteKind.value) return ElMessage.warning('Refresh the case and try again.')
      if (endorsementNoteIssue.value) return ElMessage.warning(endorsementNoteIssue.value)
    }
    if (format !== 'docx') return ElMessage.warning('Download Word (.docx) and export it to PDF in Word.')
    if (placingRulesEnabled(selectedPayload.value) && kind === 'cover') {
      documentGenerating.value = "cover-docx"
      try { await generateDocx(kind, generatedDocumentCase.value); await loadCaseDocuments() }
      catch (e) { generatedWordIssues.value = e.issues || []; ElMessage.error(e.message) }
      finally { documentGenerating.value = "" }
      return
    }
    if (usesStoredQsWord(kind, selectedPayload.value)) {
      if (kind === 'debit' && selectedCase.value.status === 'draft') return ElMessage.warning('Debit Note is available after the case is Announced.')
      documentGenerating.value = kind + '-docx'
      generatedWordIssues.value = []
      try {
        await loadMasterData({ required: true })
        await generateDocx(kind, generatedDocumentCase.value)
        await loadCaseDocuments()
        ElMessage.success((kind === 'cover' ? 'Cover Note' : 'Debit Note') + ' Word saved to Case Documents and downloaded.')
      } catch (err) {
        generatedWordIssues.value = Array.isArray(err?.issues) && err.issues.length ? err.issues : [{ field: 'document', message: err instanceof Error ? err.message : String(err) }]
        ElMessage.error(Array.isArray(err?.issues) && err.issues.length ? 'Complete the document data listed below.' : err instanceof Error ? err.message : String(err))
        requestAnimationFrame(() => document.querySelector('[data-testid="document-generation-issues"]')?.scrollIntoView({ block: 'center' }))
      } finally { documentGenerating.value = '' }
      return
    }
    if (kind === 'cover' && !selectedCase.value.twRef) {
      return ElMessage.warning('Cover Note is available after Announce assigns a TW Reference.')
    }
    if (kind === 'debit' && selectedCase.value.status === 'draft') {
      return ElMessage.warning('Debit Note is available after the case is Announced.')
    }
    if (selectedPayload.value.draftInput) return ElMessage.warning('Review and Announce the revised Draft before generating documents.')
    if ((kind === 'cover' || kind === 'debit') && !String(selectedPayload.value.reinsured || '').trim()) {
      return ElMessage.warning('Complete Reinsured in the case before generating a Cover Note or Debit Note.')
    }
    if ((kind === 'cover' || kind === 'debit') && !String(selectedPayload.value.originalInsured || '').trim()) {
      return ElMessage.warning('Complete Original Insured in the case before generating a Cover Note or Debit Note.')
    }
    if ((kind === 'cover' || kind === 'debit') && !String(selectedPayload.value.type || '').trim()) {
      return ElMessage.warning('Complete Type in the case before generating a Cover Note or Debit Note.')
    }
    if ((kind === 'cover' || kind === 'debit') && (!String(selectedPayload.value.policyFrom || '').trim() || !String(selectedPayload.value.policyTo || '').trim())) {
      return ElMessage.warning('Complete the policy start and end dates in the case before generating a Cover Note or Debit Note.')
    }
    if (!String(selectedPayload.value.ae || '').trim()) {
      return ElMessage.warning('Select an Account Executive in the case before generating a document.')
    }
    if (!String(generatedDocumentCase.value.aeEmail || '').trim()) {
      return ElMessage.warning('Complete the Account Executive Email in the case or Personnel before generating a document.')
    }
    if (kind === 'cover' && cglTypeIssues(selectedPayload.value).length) return ElMessage.warning(cglTypeIssues(selectedPayload.value)[0].label)
    if (kind === 'cover' && cglRiskDetailsIssues(selectedPayload.value).length) return ElMessage.warning('Complete Coverages: ' + cglRiskDetailsIssues(selectedPayload.value).map(issue => issue.label).join('; '))
    if (kind === 'cover' && cglInformationIssues(selectedPayload.value).length) return ElMessage.warning('Complete Information: ' + cglInformationIssues(selectedPayload.value).map(issue => issue.label).join('; '))
    if (kind === 'cover' && !String(selectedPayload.value.interest || '').trim()) {
      return ElMessage.warning('Complete Interest in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && !String(selectedPayload.value.limitOfLiability ?? '').trim()) {
      return ElMessage.warning(`Complete ${liabilityLimitLabel(selectedPayload.value)} in the case before generating a Cover Note.`)
    }
    if (kind === 'cover' && selectedPayload.value.propertyXolRules !== 'property-xol-v1' && String(selectedPayload.value.reinsuranceStructure || '').trim() === 'XOL' && !String(selectedPayload.value.underlyingLimits || '').trim()) {
      return ElMessage.warning('Complete Underlying Limits in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && !String(selectedPayload.value.deductibles || '').trim()) {
      return ElMessage.warning('Complete Deductibles in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && !allSumInsuredFacility(selectedPayload.value) && !String(selectedPayload.value.reinsuredRetention || '').trim()) {
      return ElMessage.warning('Complete Reinsured’s Retention in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && (!Array.isArray(selectedPayload.value.situations) || !selectedPayload.value.situations.length || selectedPayload.value.situations.some(row => !String(row?.address || '').trim()))) {
      return ElMessage.warning(isStandardCgl(selectedPayload.value) ? 'Complete Principal Address in the case before generating a Cover Note.' : 'Complete Risk Address for every Situation in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && (!Array.isArray(selectedPayload.value.situations) || !selectedPayload.value.situations.length || selectedPayload.value.situations.some(row => !validPostcode(row?.postcode, selectedPayload.value)))) {
      return ElMessage.warning(isStandardCgl(selectedPayload.value) ? 'Complete a 3–6 digit Postcode for every Principal Address in the case before generating a Cover Note.' : 'Complete a 3–6 digit Postcode for every Situation in the case before generating a Cover Note.')
    }
    if (['cover', 'debit'].includes(kind) && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && !String(selectedPayload.value.originalPremium ?? '').trim()) {
      return ElMessage.warning('Complete 100% Premium in the case before generating a Cover Note or Debit Note.')
    }
    if (['cover', 'debit'].includes(kind) && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && (!Array.isArray(selectedPayload.value.reinsurers) || !selectedPayload.value.reinsurers.length || selectedPayload.value.reinsurers.some(row => !String(row?.sharePct ?? '').trim()))) {
      return ElMessage.warning('Add at least one Reinsurer and complete Order hereon for every Reinsurer in the case before generating a Cover Note or Debit Note.')
    }
    if (kind === 'cover' && !isStandardCgl(selectedPayload.value) && !isStp(selectedPayload.value) && selectedPayload.value.classOfBusiness !== 'Electronic Equipment' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && (!Array.isArray(selectedPayload.value.sumInsured) || !selectedPayload.value.sumInsured.length || selectedPayload.value.sumInsured.some(row => !String(row?.category ?? '').trim()))) {
      return ElMessage.warning('Add at least one Sum Insured entry and complete Interest insured for every entry before generating a Cover Note.')
    }
    if (kind === 'cover' && !isStandardCgl(selectedPayload.value) && !isStp(selectedPayload.value) && selectedPayload.value.classOfBusiness !== 'Electronic Equipment' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && (!Array.isArray(selectedPayload.value.sumInsured) || !selectedPayload.value.sumInsured.length || selectedPayload.value.sumInsured.some(row => !Number.isFinite(Number(row?.amount)) || Number(row?.amount) <= 0))) {
      return ElMessage.warning('Enter an Amount greater than 0 for every Sum Insured entry before generating a Cover Note.')
    }
    if (kind === 'cover' && !isStandardCgl(selectedPayload.value) && !isStp(selectedPayload.value) && selectedPayload.value.classOfBusiness !== 'Electronic Equipment' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim())) {
      const issues = sumInsuredPlacementIssues(selectedPayload.value)
      if (issues.some(issue => issue.kind === 'location')) return ElMessage.warning('Assign every Sum Insured entry to a valid Location and add at least one entry for every Location before generating a Cover Note.')
      if (issues.some(issue => issue.kind === 'duplicate')) return ElMessage.warning('Use unique Interest insured names within each Location or the Facility items before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && !String(selectedPayload.value.lossAdvisedDate ?? '').trim()) {
      return ElMessage.warning('Complete the Loss Record advised date in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && !String(selectedPayload.value.lossRecordYears ?? '').trim()) {
      return ElMessage.warning('Complete Past year(s) in the Loss Record section of the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && Array.isArray(selectedPayload.value.lossRecord) && selectedPayload.value.lossRecord.some(row => !String(row?.date ?? '').trim())) {
      return ElMessage.warning('Complete Date of Loss for every Loss Record entry in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && Array.isArray(selectedPayload.value.lossRecord) && selectedPayload.value.lossRecord.some(row => !String(row?.cause ?? '').trim())) {
      return ElMessage.warning('Complete Cause for every Loss Record entry in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && Array.isArray(selectedPayload.value.lossRecord) && selectedPayload.value.lossRecord.some(row => !String(row?.lossPaid ?? '').trim())) {
      return ElMessage.warning('Complete Loss Amount for every Loss Record entry in the case before generating a Cover Note.')
    }
    if (kind === 'cover' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim()) && Array.isArray(selectedPayload.value.reinsurers) && selectedPayload.value.reinsurers.some(row => !String(row?.name ?? '').trim())) {
      return ElMessage.warning('Complete the Reinsurer name for every Schedule of Security entry in the case before generating a Cover Note.')
    }
    if (kind === 'debit' && missingDebitPaymentTerms(selectedPayload.value)) {
      return ElMessage.warning('Complete valid Payment Terms Days (an integer of at least 15) for every Reinsurer, using the Case default when needed, before generating a Debit Note.')
    }
    if (kind === 'debit' && missingDebitInstallmentBaseDates(selectedPayload.value)) {
      return ElMessage.warning('Add at least one installment and complete a valid Payment Base Date for every installment before generating a Debit Note.')
    }
    if (kind === 'debit' && missingDebitInstallmentPaymentTerms(selectedPayload.value)) {
      return ElMessage.warning('Complete valid Payment Terms Days (an integer of at least 15) for every Reinsurer in every installment before generating a Debit Note.')
    }
    if (kind === 'debit' && missingDebitInstallmentAllocation(selectedPayload.value)) {
      return ElMessage.warning('Complete Premium or Ratio for every installment before generating a Debit Note.')
    }
    if (kind === 'debit' && invalidDebitInstallmentAllocation(selectedPayload.value)) {
      return ElMessage.warning('Use a Premium or Ratio greater than 0 for every installment before generating a Debit Note.')
    }
    if (kind === 'debit' && unsupportedDebitBankCurrency(selectedPayload.value)) {
      return ElMessage.warning('Debit Note generation is available only for USD and TWD. The receiving bank account for other currencies is pending confirmation.')
    }
    if (kind === 'cover' && selectedPayload.value.classOfBusiness !== 'Electronic Equipment' && ['QS', 'XOL'].includes(String(selectedPayload.value.reinsuranceStructure || '').trim())) {
      const warning = sumInsuredLimitWarning(selectedPayload.value)
      if (warning) ElMessage.warning(warning.message)
    }
    const key = `${kind}-${format}`
    documentGenerating.value = key
    try {
      await loadMasterData({ required: true })
      const documentCase = generatedDocumentCase.value
      await generateDocx(kind, documentCase)
      ElMessage.success(`${kind === 'cover' ? 'Cover Note' : kind === 'endorsement' ? 'Endorsement' : kind === 'credit' ? 'Credit Note' : 'Debit Note'} ${format.toUpperCase()} saved.`)
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally {
      documentGenerating.value = ''
    }
  }

  // VM：案件的提醒紀錄（Reminders 分頁；Alpha 沒有這個畫面）
  const caseReminders = ref(null)
  const remindersLoading = ref(false)
  const reminderPreview = ref(null)
  const reminderPreviewVisible = ref(false)
  const REMINDER_STATUS = { sent: ['Sent', 'success'], simulated: ['Simulated (test address)', 'info'], suppressed: ['Suppressed (not sent)', 'warning'], failed: ['Failed', 'danger'], pending: ['Pending', 'info'] }
  const reminderStatusLabel = (status) => (REMINDER_STATUS[status] || [status || '—'])[0]
  const reminderStatusType = (status) => (REMINDER_STATUS[status] || [null, 'info'])[1]
  const paymentReminderLabel = (kind) => ({ seven_days_before: '會計收付款提醒', due_today: '今日到期', weekly_overdue: '逾期每週提醒' }[kind] || kind)
  function openReminderPreview(row) {
    reminderPreview.value = row
    reminderPreviewVisible.value = true
  }
  async function loadCaseReminders() {
    const caseUid = selectedCase.value?.caseUid
    if (!caseUid) return
    if (caseReminders.value?.caseUid !== caseUid) caseReminders.value = null   // 換了案件就不顯示上一件的紀錄
    remindersLoading.value = true
    try {
      const response = await apiFetch(`/api/case-reminders?caseUid=${encodeURIComponent(caseUid)}`, { headers: { Accept: 'application/json' } })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(body.message || body.error || `Reminder request failed (HTTP ${response.status}).`)
      if (selectedCase.value?.caseUid === caseUid) caseReminders.value = body
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally {
      remindersLoading.value = false
    }
  }

  async function loadCaseWorkflow() {
    // VM：流程狀態需要 cases.read.all（Case Viewer 沒有）；Alpha 會直接呼叫而跳出權限錯誤，VM 不呼叫
    if (!selectedCase.value?.caseUid || !can('cases.read.all')) return
    workflowLoading.value = true
    try {
      const response = await apiFetch('/api/case-workflow?caseUid=' + encodeURIComponent(selectedCase.value.caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      caseWorkflow.value = body.workflow
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally { workflowLoading.value = false }
  }

  async function runWorkflowAction(action) {
    if (!selectedCase.value?.caseUid || workflowSaving.value) return
    const label = action === 'create_endorsement' ? 'create a new endorsement Draft' : 'create a renewal Draft'
    let manualTwRef = ''
    try {
      if (action === 'create_renewal' && requiresManualTwRef(selectedPayload.value)) {
        const input = await ElMessageBox.prompt(
          `Enter the new AUW TW Ref. to ${label}.`, 'TW Ref. (for AUW)',
          { confirmButtonText: 'Create draft', cancelButtonText: 'Cancel', inputPlaceholder: 'New AUW TW Ref.',
            inputValidator: (value) => {
              const reference = String(value || '').trim()
              if (!reference) return 'TW Ref. (for AUW) is required.'
              if (reference.length > 160) return 'TW Ref. (for AUW) must not exceed 160 characters.'
              if (/[\x00-\x1f\x7f]/.test(reference)) return 'Enter a single-line TW Ref.'
              return true
            } }
        )
        manualTwRef = input.value.trim()
      } else {
        await ElMessageBox.confirm(`This will ${label} from the current case.`, 'Continue workflow', { confirmButtonText: 'Create draft', cancelButtonText: 'Cancel', type: 'warning' })
      }
    } catch { return }
    workflowSaving.value = true
    try {
      const nextWorkspaceToken = newPageToken()
      const response = await apiFetch('/api/case-workflow', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ action, caseUid: selectedCase.value.caseUid, rowVersion: selectedCase.value.rowVersion, nextWorkspaceToken, ...(manualTwRef ? { manualTwRef } : {}) })
      })
      const body = await response.json()
      if (!response.ok) {
        if (body.latestCaseUid) await startViewCase({ caseUid: body.latestCaseUid })
        const requestErr = new Error((body.message || body.error || ('HTTP ' + response.status)) + (body.holder ? ` (${body.holder})` : ''))
        requestErr.status = response.status
        throw requestErr
      }
      await workspaceLeases.enterCase(body.case.caseUid, body.workspaceLease)
      await loadData()
      await startEditCase(body.case)
      if (body.missingReferenceFiles?.length) ElMessage.warning(`${body.missingReferenceFiles.length} reference file(s) are missing. See Documentation.`)
      ElMessage.success(action === 'create_endorsement' ? 'Endorsement Draft created' : 'Renewal Draft created')
    } catch (err) {
      reportWriteError(err, () => loadCaseWorkflow())
    } finally { workflowSaving.value = false }
  }

  function createEndorsement() { return runWorkflowAction('create_endorsement') }
  function createRenewal() { return runWorkflowAction('create_renewal') }
  function viewWorkflowCase(row) { if (row?.caseUid) startViewCase(row) }

  function openAccountingNotification() {
    accountingForm.accountingPersonnelId = null
    accountingForm.note = ''
    accountingDialogVisible.value = true
  }

  async function saveAccountingNotification() {
    if (!accountingForm.accountingPersonnelId || !selectedCase.value?.caseUid) {
      return ElMessage.warning('Select the Accounting recipient.')
    }
    workflowSaving.value = true
    try {
      await jsonOrThrow(await apiFetch('/api/case-workflow', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          action: 'notify_accounting',
          caseUid: selectedCase.value.caseUid,
          rowVersion: selectedCase.value.rowVersion,
          accountingPersonnelId: accountingForm.accountingPersonnelId,
          note: accountingForm.note
        })
      }))
      accountingDialogVisible.value = false
      await startViewCase({ caseUid: selectedCase.value.caseUid })
      ElMessage.success('Accounting notification recorded')
    } catch (err) {
      reportWriteError(err, () => loadCaseWorkflow())
    } finally { workflowSaving.value = false }
  }

  async function reverseSelectedCase() {
    if (!selectedCase.value?.caseUid || selectedCase.value.status !== 'closed') return
    try {
      await ElMessageBox.confirm(
        propertyEnabled(selectedPayload.value) ? 'Reverse this case? Recognized performance receives an equal negative entry; unrecognized performance is cancelled. Corrected cases must repeat Review / Announce using the same reference.' : 'Existing premium transactions remain in the SoA as Reversed. After correction and Production close, offsets and a new transaction cycle will be appended.',
        'Reverse confirmed case',
        { confirmButtonText: 'Reverse case', cancelButtonText: 'Cancel', type: 'warning' }
      )
    } catch { return }
    workflowSaving.value = true
    try {
      const body = await jsonOrThrow(await apiFetch('/api/case-workflow', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ action: 'reverse_case', caseUid: selectedCase.value.caseUid, rowVersion: selectedCase.value.rowVersion })
      }))
      await loadData()
      await startViewCase({ caseUid: body.case.caseUid })
      ElMessage.success('Case reversed — correct the figures and save to move it back to Announced')
    } catch (err) {
      reportWriteError(err, () => loadCaseWorkflow())
    } finally { workflowSaving.value = false }
  }

  async function refreshSelectedCase() {
    if (!selectedCase.value?.caseUid) return
    const response = await apiFetch('/api/cases?caseUid=' + encodeURIComponent(selectedCase.value.caseUid), { headers: { Accept: 'application/json' } })
    const body = await response.json()
    if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
    selectedCase.value = body.case
  }

  async function claimSnapshotRequest(index, action, updates = {}, decisions = {}, detail = false) {
    const inForm = !detail && activeView.value === 'case-create'
    if (inForm && !await draftAutosave.flush(true)) return false
    const caseUid = inForm ? editingCaseUid.value : selectedCase.value?.caseUid
    const rowVersion = inForm ? editingRowVersion.value : selectedCase.value?.rowVersion
    const rows = inForm ? draft.claimLossSnapshots : selectedCase.value?.payload?.claimLossSnapshots
    if (!caseUid || !Array.isArray(rows) || !rows[index]) return false
    let reason = ''
    if (action === 'edit' && Object.prototype.hasOwnProperty.call(updates, 'date') && updates.date !== rows[index].date) {
      try {
        const response = await ElMessageBox.prompt('Enter the reason for changing the Date of Loss.', 'Change Date of Loss', {
          inputType: 'textarea', inputValidator: value => !!String(value || '').trim() || 'Enter the reason.'
        })
        reason = response.value
      } catch { return false }
    }
    claimSnapshotSaving.value = true
    try {
      const body = await jsonOrThrow(await apiFetch('/api/claim-loss-snapshot', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ caseUid, rowVersion, index, action, updates, decisions, reason })
      }))
      rows[index] = body.snapshot
      if (inForm) editingRowVersion.value = Number(body.rowVersion)
      else selectedCase.value.rowVersion = Number(body.rowVersion)
      ElMessage.success('Claim loss detail saved')
      return true
    } catch (error) {
      reportWriteError(error, inForm ? () => startEditCase({ caseUid, status: 'draft' }) : () => startViewCase({ caseUid }))
      return false
    } finally { claimSnapshotSaving.value = false }
  }

  async function saveClaimSnapshot(index, updates, done) {
    if (await claimSnapshotRequest(index, 'edit', updates)) done?.()
  }
  function retryClaimSnapshot(index, decisions, detail = false) {
    return claimSnapshotRequest(index, 'retry', {}, decisions, detail)
  }

  function onCaseDetailTabChange(name) {
    if (name === 'overview' || name === 'documents') loadCaseDocuments()
    if (name === 'reminders') loadCaseReminders()
    if (name === 'claims') loadClaims()
    if (name === 'endorsements') loadCaseWorkflow()
  }
  watch(caseDetailTab, name => {
    if (activeView.value !== 'case-detail') return
    if (name === 'documents') void workspaceLeases.enterReference().catch(error => ElMessage.error(error.message))
    else void workspaceLeases.releaseReference()
  })

  function openAnnounceReview() {
    if (selectedCase.value?.status !== 'draft') return
    if (selectedAnnounceIssues.value.length) return ElMessage.error(`Complete ${selectedAnnounceIssues.value.length} required case fields before Announce.`)
    if (!documentCoverage.value.ready) return ElMessage.error(documentReadinessText.value)
    announceConfirmed.value = false
    announceDialogVisible.value = true
  }

  async function announceSelectedCase() {
    if (!announceConfirmed.value || !selectedCase.value?.caseUid || documentsLoading.value || documentsSaving.value) return
    if (!documentCoverage.value.ready || selectedAnnounceIssues.value.length) return ElMessage.error('Complete the required case data and selected evidence before Announce.')
    const fromDraftReview = reviewDialogVisible.value && selectedCase.value.caseUid === editingCaseUid.value
    const reviewedCase = fromDraftReview ? { caseUid: editingCaseUid.value, status: 'draft' } : null
    announcing.value = true
    try {
      const body = await saveWithInsuredMerge('/api/case-announce', {
        caseUid:selectedCase.value.caseUid,rowVersion:selectedCase.value.rowVersion,
        confirmed:true,documentIds:documentCoverage.value.selected || []
      })
      selectedCase.value = {
        ...selectedCase.value,
        twRef: body.case.twRef,
        status: body.case.status,
        rowVersion: Number(body.case.rowVersion),
        announcedAt: body.case.announcedAt
      }
      announceDialogVisible.value = false
      announceConfirmed.value = false
      if (fromDraftReview) {
        const announced = { ...selectedCase.value }
        resetDraft()
        await startViewCase(announced)
      }
      await loadData()
      ElMessage.success(`Case Announced · ${displayTwRef(selectedCase.value)}`)
      for (const warning of body.warnings || []) ElMessage.warning({ message: warning.message, duration: 8000, showClose: true })
      if (body.productionDeferrals?.length) {
        const moves = [...new Set(body.productionDeferrals.map((row) => `${row.fromMonth} → ${row.toMonth}`))]
        ElMessage.warning({ message: `Production automatically deferred because the original month is closed: ${moves.join(', ')}`, duration: 8000, showClose: true })
      }
    } catch (err) {
      announceConfirmed.value = false
      // A reloaded version must replace the form summary as well as the saved
      // snapshot; the user reviews and attests to that version again.
      reportWriteError(err, fromDraftReview ? () => startEditCase(reviewedCase) : () => refreshSelectedCase())
      await loadCaseDocuments()
    } finally { announcing.value = false }
  }
  function addSituation() { draft.situations.push({ clientKey: clientKey(), address: '', postcode: '' }) }
  async function removeSituation(index) {
    if (draft.situations.length <= 1 || !draft.situations[index]) return
    const situation = draft.situations[index]
    const linked = allFacilityReinsurers.value || draft.classOfBusiness === 'Electronic Equipment' ? 0 : draft.sumInsured.filter(row => sumLocationIndex(row, draft.situations.length) === index).length
    try {
      await ElMessageBox.confirm(`Delete ${isCglInformation.value ? 'Principal Address' : 'Location'} ${index + 1}${situation.address ? ' — ' + situation.address : ''}?${linked ? ` Its ${linked} Sum Insured item(s) will also be deleted.` : ''}`, isCglInformation.value ? 'Delete Principal Address' : 'Delete Location', { type: 'warning', confirmButtonText: 'Delete', cancelButtonText: 'Cancel' })
    } catch { return }
    if (draft.situations[index] !== situation) return
    if (!allFacilityReinsurers.value && draft.classOfBusiness !== 'Electronic Equipment') {
      const count = draft.situations.length
      draft.sumInsured = draft.sumInsured.filter(row => sumLocationIndex(row, count) !== index).map(row => {
        const location = sumLocationIndex(row, count)
        return { ...row, locationIndex: location === null ? null : location > index ? location - 1 : location }
      })
    }
    draft.situations.splice(index, 1)
    // 2026-10-14：刪除 Location 不可讓 Sum Insured 變成零筆；留一筆空白項目給第 1 個 Location 填寫
    if (!draft.sumInsured.length) {
      draft.sumInsured.push({ clientKey: clientKey(), category: '', amount: null, locationIndex: allFacilityReinsurers.value ? null : 0 })
    }
  }
  watch(()=>(Array.isArray(draft.reinsurers)?draft.reinsurers:[]).map(r=>r?.name||'').join('|'),()=>{if(!replacingDraft && !draft.parentTwRef && fixedCedant(draft)){draft.paymentTermsDays=90;draft.performanceInstallments.forEach(p=>p.paymentTermsDays=90)}},{flush:'sync'})
  function addReinsurer() { if (keyInScope(draft)) draft.performanceInstallments.forEach(p => {p.reinsurerPaymentTerms ||= {};p.reinsurerPaymentTerms['r'+(draft.reinsurers.length+1)]=90}); draft.reinsurers.push({ clientKey: clientKey(), name: '', sharePct: null, premium: draft.propertyXolRules === 'property-xol-v1' && !draft.parentTwRef ? draft.originalPremium : null, riCommPct: null, taxPct: 1, paymentTermsDays: keyInScope(draft) ? 90 : null, foreignBroker: '', settlementRef: '' }) }
  const removingReinsurer = ref(false)
  async function removeReinsurer(index) {
    if (draft.parentTwRef || draft.reinsurers.length <= 1 || removingReinsurer.value) return
    const row = draft.reinsurers[index]
    if (!row) return
    removingReinsurer.value = true
    try {
      await ElMessageBox.confirm(`Remove ${row.name || ('Reinsurer ' + (index + 1))} and all of its premium, deductions, tax and payment terms?`, 'Remove reinsurer?', { type: 'warning', confirmButtonText: 'Remove reinsurer', cancelButtonText: 'Keep reinsurer' })
      index = draft.reinsurers.indexOf(row)
      if (index < 0 || draft.reinsurers.length <= 1 || draft.parentTwRef) return
      draft.performanceInstallments.forEach(period => {const old=period.reinsurerPaymentTerms || {};period.reinsurerPaymentTerms=Object.fromEntries(draft.reinsurers.map((r,i)=>i).filter(i=>i!==index).map((i,j)=>['r'+(j+1),old['r'+(i+1)]]))}); draft.reinsurers.splice(index, 1); syncCaseClauses(); syncSumInsuredMode()
      if (relaxedDraft.value) {
        await nextTick()
        if (!await draftAutosave.flush(true)) ElMessage.error(autosaveError.value || 'Save the Draft before leaving this page.')
      }
    } catch { /* Cancellation preserves the card and its values. */ }
    finally { removingReinsurer.value = false }
  }
  function addSumInsured(locationIndex = 0) { draft.sumInsured.push({ clientKey: clientKey(), category: '', amount: null, locationIndex: allFacilityReinsurers.value ? null : locationIndex }) }
  function removeSumInsured(index) { if (draft.sumInsured.length > 1) draft.sumInsured.splice(index, 1) }

  function masterOptions(type, currentValue = '') {
    const facilityPlacement = draft.reinsuranceStructure === 'FACILITY'
    const options = mdmRecords.value
      .filter((row) => row.entityType === type && row.isActive)
      .filter((row) => facilityPlacement || type !== 'class' || (draft.reinsuranceStructure === 'XOL' ? ['Commercial General Liability', 'Property'] : overseaEnabled(draft) ? overseaClasses : draft.reinsuranceStructure ? entryClasses : [...entryClasses,...overseaClasses]).includes(row.name))
      .filter((row) => facilityPlacement || type !== 'reinsurer' || facilitySelectionAllowed(draft,row.name))
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name, 'en'))
    const current = String(currentValue || '').trim()
    if (current && (facilityPlacement || type !== 'class' || (draft.reinsuranceStructure === 'XOL' ? ['Commercial General Liability', 'Property'] : overseaEnabled(draft) ? overseaClasses : draft.reinsuranceStructure ? entryClasses : [...entryClasses,...overseaClasses]).includes(current)) && !options.some((row) => row.name === current) && !(type === 'reinsurer' && !facilityPlacement && !facilitySelectionAllowed(draft,current))) {
      const isCreator = type === 'ae' && !isEditing.value && current === auth.principal?.name
      options.push({ id: `historical-${type}-${current}`, entityType: type, code: '', name: current, isActive: isCreator, historical: !isCreator })
    }
    if (type === 'class') {
      const rank = name => { const index = classDisplayOrder.indexOf(name); return index < 0 ? classDisplayOrder.length : index }
      options.sort((a, b) => rank(a.name) - rank(b.name) || a.name.localeCompare(b.name, 'en'))
    }
    return options
  }

  function splitPersonOptions(row, index = draft.splitParties.indexOf(row)) {
    const options = personnelRecords.value
      .filter((person) => person.isActive && person.isSplitEligible && (!keyInScope(draft) || ((index === 0) === (person.roleCode === 'sales'))))
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
    const currentId = Number(row?.personnelId)
    const currentName = String(row?.name || '').trim()
    if (currentName && !options.some((person) => Number(person.id) === currentId || person.name === currentName)) {
      options.push({
        id: Number.isInteger(currentId) && currentId > 0 ? currentId : `historical-${currentName}`,
        name: currentName,
        department: '',
        historical: true
      })
    }
    return options
  }

  function onSplitPersonSelected(row) {
    const person = personnelRecords.value.find((item) => item.isActive && item.isSplitEligible && item.name === row.name)
    if (person) row.personnelId = Number(person.id)
    else if (!row.name) row.personnelId = null
  }

  function onClassSelected(name) {
    if (draft.reinsuranceStructure === 'FACILITY') {
      if (name && name !== 'Personal Accident') return
      draft.classOfBusiness = name || ''
      draft.classCode = mdmRecords.value.find(row => row.entityType === 'class' && row.name === name)?.code || ''
      return
    }
    if (name && draft.reinsuranceStructure && (draft.reinsuranceStructure === 'XOL' ? !['Commercial General Liability', 'Property'].includes(name) : overseaEnabled(draft) ? !overseaClasses.includes(name) : !entryClasses.includes(name))) return
    const scopeIssues = facilitySelectionIssues({ ...draft, classOfBusiness: name })
    if (scopeIssues.length) {
      ElMessage.warning('Remove restricted Facility reinsurers before changing Class. ' + scopeIssues[0].label)
      return
    }
    const priorClass = draft.classOfBusiness
    draft.classOfBusiness = name || ''
    if (name === 'Property' && draft.reinsuranceStructure === 'XOL' && (!isEditing.value || priorClass !== 'Property')) draft.propertyXolRules = 'property-xol-v1'
    else if (name !== 'Property') draft.propertyXolRules = ''
    const record = mdmRecords.value.find((row) => row.entityType === 'class' && row.name === name)
    if (record) draft.classCode = record.code || ''
    if (name === 'Electronic Equipment') {
      applyEquipmentType(draft)
      draft.equipmentCoverage = equipmentCoverageRows(draft.equipmentCoverage, draft.occupation)
    }
    if (name === 'Product Recall') {
      draft.classCode = 'PR'
      if (!draft.productRecall) {
        draft.productRecall = initialRecall()
        draft.currency = currencyEdited ? draft.currency : 'USD'
        draft.newOrRenew ||= 'New'
        draft.cglInformation.policyForm ||= 'Occurrence Form'
        draft.cglInformation.territorialLimits ||= 'Worldwide including USA/Canada'
        draft.reinsuredRetention = 'Advice of Reinsured’s retention waived'
        draft.reinsurers.forEach(row => { row.paymentTermsDays ??= 90; row.taxPct ??= 1 })
      }
      draft.typePrefix = 'Product Recall'
      draft.type = 'Product Recall Facultative Reinsurance'
      draft.interest = 'Reinsurance of the Reinsured’s liability under the original policy.'
    }
    if (name === 'Stock Throughput' && !isEditing.value) {
      draft.classCode = 'ST'; draft.taxPct = 1; draft.interest = ''; draft.limitOfLiability = '';
      draft.reinsuredRetention = 'Advice of Reinsured’s retention waived.';
    }
    if (['Property', 'Electronic Equipment'].includes(name)) {
      if (!isEditing.value && propertyScope(draft)) draft.reinsurers.forEach(row => {row.paymentTermsDays ??= 90;row.taxPct ??= 1})
    }
    else if (!name) draft.classCode = ''
    syncCaseClauses()
  }

  function syncCaseClauses() {
    const details = UNIVERSAL_CLAUSES.map((row) => ({ ...row }))
    if (recallScope(draft)) {
      draft.clauseDetails = details
      draft.clauses = details.map(row => row.code)
      draft.autoClauses = []
      return
    }
    // VM 才有（2026-09-29 決定）：Class 自己的 Fixed Clause，以及再保人條款的適用 Class（沒有 classIds = All classes）
    const classRecord = mdmRecords.value.find((row) => row.entityType === 'class' && row.name === draft.classOfBusiness)
    const classId = classRecord ? Number(classRecord.id) : null
    const appliesToCaseClass = (row) => !Array.isArray(row?.classIds) || (classId !== null && row.classIds.map(Number).includes(classId))
    normalizeClauseList(classRecord?.payload?.fixedClauses).forEach((row) => details.push(row))
    draft.reinsurers.forEach((line) => {
      const master = mdmRecords.value.find((row) => row.entityType === 'reinsurer' && row.name === line.name)
      const fixed = Array.isArray(master?.payload?.fixedClauses) ? master.payload.fixedClauses : []
      normalizeClauseList(fixed.filter(appliesToCaseClass)).forEach((row) => details.push(row))
    })
    normalizeClauseList(draft.manualClauses).forEach((row) => details.push(row))
    const unique = resolveClauseTitles(details, mdmRecords.value, draft).sort(compareClauses)
    draft.clauseDetails = unique
    draft.clauses = unique.map((row) => row.code)
    const manualCodes = new Set(normalizeClauseList(draft.manualClauses).map((row) => row.code))
    draft.autoClauses = unique.filter((row) => !UNIVERSAL_CLAUSES.some((base) => base.code === row.code) && !manualCodes.has(row.code)).map((row) => row.code)
  }
  function applyAuwReinsurerRules() {
    if (draft.parentTwRef) return
    draft.reinsurers.forEach((row) => {
      if (isAuwReinsurer(row.name)) {
        row.taxPct = 0
        row.paymentTermsDays = 120
        row.foreignBroker = AUW_FOREIGN_BROKER
        auwBoundRows.add(row)
      }
    })
  }
  function onReinsurerSelected(row) {
    if (row && !isAllianzReinsurer(row.name) && allianzBoundRows.has(row)) {
      row.paymentTermsDays = null
      draft.performanceInstallments.forEach(period => { delete period.reinsurerPaymentTerms?.["r" + (draft.reinsurers.indexOf(row)+1)] })
      allianzBoundRows.delete(row)
    }
    if (row && !isAuwReinsurer(row.name) && auwBoundRows.has(row)) {
      row.foreignBroker = ''
      row.riCommPct = null
      row.taxPct = null
      row.paymentTermsDays = null
      draft.performanceInstallments.forEach((installment) => { delete installment.reinsurerPaymentTerms?.['r' + (draft.reinsurers.indexOf(row) + 1)] })
      auwBoundRows.delete(row)
    }
    if (keyInScope(draft) && row && !/facility|\bpws\b/i.test(row.name || '')) { row.paymentTermsDays ??= 90; row.taxPct ??= 1 }
    if (isAuwReinsurer(row?.name)) row.riCommPct = 10
    applyAuwReinsurerRules()
    syncCaseClauses()
    syncSumInsuredMode()
  }
  function addCaseClause() {
    if (!hasNonFacilityReinsurer.value) return ElMessage.error('Case-specific clauses are available only when at least one selected reinsurer is not a Facility')
    const clause = normalizeClauseList([caseClauseDraft])[0]
    if (!clause) return ElMessage.error('Enter both Clause code and Clause name')
    if (draft.clauses.some((code) => normalizeClauseCode(code) === clause.code)) return ElMessage.error('This Clause code is already included in the case')
    draft.manualClauses.push(clause)
    Object.assign(caseClauseDraft, { code: '', title: '' })
    syncCaseClauses()
  }
  function toggleCglTemplateClause(code, selected) {
    if (!isCglInformation.value || !hasNonFacilityReinsurer.value) return
    const clause = CGL_CLAUSE_PRESETS.find(row => row.code === code)
    if (!clause) return
    if (selected) {
      if (draft.clauses.includes(code)) return
      draft.manualClauses.push({ ...clause })
      syncCaseClauses()
    } else if (isManualClause(code)) removeCaseClause(code)
  }
  function removeCaseClause(code) {
    draft.manualClauses = normalizeClauseList(draft.manualClauses).filter((row) => row.code !== code)
    syncCaseClauses()
  }
  function isManualClause(code) { return normalizeClauseList(draft.manualClauses).some((row) => row.code === code) }
  function clauseSourceLabel(code) {
    const normalized = normalizeClauseCode(code)
    if (UNIVERSAL_CLAUSES.some((row) => row.code === normalized)) return 'Universal'
    return isManualClause(normalized) ? 'Manual' : 'Fixed'
  }

  watch(() => draft.occupation, subject => {
    if (draft.classOfBusiness === 'Electronic Equipment' && draft.equipmentCoverage.length) draft.equipmentCoverage[0].name = subject
  }, { flush: 'sync' })

  function recomputeType() {
    if (draft.classOfBusiness === 'Electronic Equipment') {
      applyEquipmentType(draft)
      return
    }
    if (recallScope(draft)) { draft.type = 'Product Recall Facultative Reinsurance'; return }
    if (isStandardCgl(draft)) {
      draft.type = cglType({ ...draft, type: '' })
      return
    }
    const suffix = STRUCTURE_SUFFIX[draft.reinsuranceStructure] || ''
    const prefix = String(draft.typePrefix || '').trim()
    draft.type = suffix ? (prefix ? `${prefix} ${suffix}` : suffix) : prefix
  }

  function onStructureSelected(value) {
    if (value === 'FACILITY') {
      draft.reinsuranceStructure = value
      if (draft.classOfBusiness !== 'Personal Accident') { draft.classOfBusiness = ''; draft.classCode = '' }
      return
    }
    if (!facilityStructureAllowed(draft, value)) {
      ElMessage.warning('Swiss Re CGL Facility supports Quota Share (QS) only. Remove the Swiss Facility before changing the reinsurance type.')
      return
    }
    const priorStructure = draft.reinsuranceStructure
    draft.reinsuranceStructure = value || ''
    if (value === 'XOL' && draft.classOfBusiness === 'Property' && (!isEditing.value || priorStructure !== 'XOL')) draft.propertyXolRules = 'property-xol-v1'
    else if (value !== 'XOL') draft.propertyXolRules = ''
    if (overseaEnabled(draft) && !isEditing.value) {
      draft.currency = 'USD'
      draft.newOrRenew ||= 'New'
      draft.ownerPersonnelId ||= auth.principal?.personnelId || auth.principal?.id
      draft.ownerPersonnelName ||= auth.principal?.name || ''
    }
    const allowed = value === 'XOL' ? ['Commercial General Liability', 'Property'] : overseaEnabled(draft) ? overseaClasses : entryClasses
    if (draft.reinsuranceStructure && !allowed.includes(draft.classOfBusiness)) { draft.classOfBusiness = ''; draft.classCode = '' } 
    if (draft.reinsuranceStructure === 'QS') draft.underlyingLimits = ''
    recomputeType()
  }

  let masterDataQueue = Promise.resolve()
  async function loadMasterData({ required = false, quiet = false } = {}) {
    if (!can('mdm.read')) { mdmRecords.value=[]; return }
    const request = masterDataQueue.catch(() => {}).then(async () => {
      const response = await apiFetch('/api/master-data', { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      mdmRecords.value = Array.isArray(body.records) ? body.records : []
    })
    masterDataQueue = request
    try { await request }
    catch (err) {
      if (required) throw err
      if (quiet) return
      shell.error = err instanceof Error ? err.message : String(err)
      ElMessage.error(shell.error)
    }
  }

  function loadDraftIntoForm(payload) {
    draftFamily.value=payload?.draftInputScope || (payload?.reinsuranceStructure==='QS' ? payload?.classOfBusiness : '') || ''
    const source=initializeConstruction({...payload,...(payload?.draftInput || {})})
    const fresh = emptyDraft()
    Object.assign(fresh, source)
    if (overseaEnabled(fresh) && !fresh.newOrRenew) fresh.newOrRenew = 'New'
    if (overseaEnabled(source) && !Object.hasOwn(source, 'performanceMonth')) fresh.performanceMonth = String(source.receiptPaymentDate || '').slice(0, 7)
    delete fresh.draftInput
    Object.assign(caseClauseDraft,{code:payload?.pendingClause?.code || '',title:payload?.pendingClause?.title || ''})
    fresh.propertyOriginalRules = payload?.propertyOriginalRules || ''
    fresh.accountingRules=payload?.accountingRules || ''
    fresh.accountingLegacyMath=Boolean(payload?.accountingLegacyMath)
    if (fresh.reinsuranceStructure === 'FACULTATIVE') fresh.reinsuranceStructure = 'QS'
    if (fresh.reinsuranceStructure === 'QS') fresh.underlyingLimits = ''
    const suffix = STRUCTURE_SUFFIX[fresh.reinsuranceStructure] || ''
    if (!String(source?.typePrefix || '').trim()) {
      const storedType = String(source?.type || '').trim()
      fresh.typePrefix = suffix && storedType.endsWith(suffix)
        ? storedType.slice(0, -suffix.length).trim()
        : storedType
    }
    fresh.type = suffix
      ? (fresh.typePrefix ? `${fresh.typePrefix} ${suffix}` : suffix)
      : fresh.typePrefix
    if (isStandardCgl(fresh)) {
      fresh.typePrefix = cglTypePrefix(source || {})
      fresh.type = cglType({ ...fresh, type: '' })
      fresh.interest = String(source?.interest ?? '')
    }
    fresh.situations = (Array.isArray(source?.situations) && source.situations.length ? source.situations : fresh.situations)
      .map((row) => ({ ...row, clientKey: clientKey() }))
    fresh.reinsurers = (Array.isArray(source?.reinsurers) && source.reinsurers.length ? source.reinsurers : fresh.reinsurers)
      .map((row) => ({ ...row, clientKey: clientKey() }))
    fresh.sumInsured = (Array.isArray(source?.sumInsured) && source.sumInsured.length ? source.sumInsured : fresh.sumInsured)
      .map((row) => ({ ...row, clientKey: clientKey() }))
    fresh.equipmentCoverage = Array.isArray(source?.equipmentCoverage) && source.equipmentCoverage.length ? source.equipmentCoverage.map(row => ({ ...row })) : fresh.equipmentCoverage
    if (fresh.classOfBusiness === 'Electronic Equipment') {
      applyEquipmentType(fresh)
      fresh.equipmentCoverage = equipmentCoverageRows(fresh.equipmentCoverage, fresh.occupation)
    }
    fresh.coverages = Array.isArray(source?.coverages) ? [...source.coverages] : []
    fresh.coveragesOther = String(source?.coveragesOther || '')
    fresh.coveragesOtherItems = Array.isArray(source?.coveragesOtherItems) ? [...source.coveragesOtherItems] : (fresh.coveragesOther.trim() ? [fresh.coveragesOther.trim()] : [])
    fresh.selfInsuredRetention = String(source?.selfInsuredRetention || '')
    fresh.cglInformation = { ...emptyCglInformation(), ...(source?.cglInformation || {}) }
    fresh.cglInformation.estimatedTurnover = (Array.isArray(source?.cglInformation?.estimatedTurnover) ? source.cglInformation.estimatedTurnover : [])
      .map(row => ({ ...row, clientKey: clientKey() }))
    if (!source?.cglInformation && fresh.specialAgreement) fresh.cglInformation.specialAgreementApplies = 'applicable'
    fresh.performanceInstallments = (Array.isArray(source?.performanceInstallments) ? source.performanceInstallments : [])
      .map((row) => ({ ...row, ...(overseaEnabled(source) && !Object.hasOwn(row, 'performanceMonth') ? {performanceMonth: String(row?.paymentBaseDate || '').slice(0, 7)} : {}), paymentBaseDate: row?.paymentBaseDate || '', paymentTermsDays: row?.paymentTermsDays ?? null, reinsurerPaymentTerms: row?.reinsurerPaymentTerms && typeof row.reinsurerPaymentTerms === 'object' ? row.reinsurerPaymentTerms : {}, clientKey: clientKey() }))
    fresh.lossRecord = (Array.isArray(source?.lossRecord) ? source.lossRecord : [])
      .map((row) => ({ ...row, clientKey: clientKey() }))
    fresh.splitParties = (Array.isArray(source?.splitParties) && source.splitParties.length ? source.splitParties : fresh.splitParties)
      .slice(0, 2).map((row) => ({ ...row, clientKey: clientKey() }))
    fresh.manualClauses = normalizeClauseList(source?.manualClauses)
    fresh.clauseDetails = normalizeClauseList(source?.clauseDetails?.length ? source.clauseDetails : UNIVERSAL_CLAUSES).sort(compareClauses)
    fresh.clauses = fresh.clauseDetails.map((row) => row.code)
    fresh.autoClauses = Array.isArray(source?.autoClauses) ? source.autoClauses.map(normalizeClauseCode).filter(Boolean) : []
    replaceDraft(fresh)
    sumInsuredFacilityMode = allSumInsuredFacility(draft)
    applyAuwReinsurerRules()
    editingAccountingBaseline.value = JSON.parse(JSON.stringify(draft, (key,value) => key==='clientKey' ? undefined : value))
  }

  async function startEditCase(row) {
    // 允許 reversed，「Correct reversed case」才走得到 #7 的確認（原本是 VM 的修正，2026-09-29 已同步回 Alpha v59）
    if (!row?.caseUid || !['draft', 'posted', 'reversed', 'closed'].includes(row.status)) return
    loading.value = true; shell.error = ''
    try {
      if (!await workspaceLeases.enterCase(row.caseUid)) {
        ElMessage.warning(`This case is in use${leaseState.caseHolder ? ` by ${leaseState.caseHolder}` : ''}. You can view it in read-only mode.`)
        return
      }
      await loadMasterData({ required: true })
      if (!personnelRecords.value.length) await loadPersonnelOptions()
      const response = await apiFetch('/api/cases?caseUid=' + encodeURIComponent(row.caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      if(financialIssues(body.case?.payload).length)throw new Error('Case data is invalid. The saved data is retained; correct it before editing financial terms.')
      resetDraft()
      editingInsuredMaster.value=body.case?.insuredMaster || null
      loadDraftIntoForm(body.case?.payload || {})
      if (!body.case?.payload?.placingRulesVersion) delete draft.placingRulesVersion
      editingCaseUid.value = body.case.caseUid
      editingRowVersion.value = Number(body.case.rowVersion)
      editingOriginalStatus.value = body.case.status || 'draft'
        openSections.value = draft.parentTwRef ? [] : [...OPEN_SECTIONS]
      activeView.value = 'case-create'
      await nextTick()
      draftAutosave.reset()
      draftBaseline = draftSignature()
      window.scrollTo({ top: 0 })
    } catch (err) {
      shell.error = err instanceof Error ? err.message : String(err)
      ElMessage.error(shell.error)
    } finally { loading.value = false }
  }

  async function openCasePreview(row) {
    if (!row?.caseUid) return
    try {
      const response = await apiFetch('/api/cases?latest=1&caseUid=' + encodeURIComponent(row.caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || `HTTP ${response.status}`)
      casePreview.value = body.preview
      casePreviewVisible.value = true
    } catch (error) { ElMessage.error(error.message) }
  }

  async function openPreviewFullCase() {
    const row = casePreview.value
    casePreviewVisible.value = false
    if (row) await startViewCase(row)
  }

  async function startViewCase(row) {
    if (!row?.caseUid) return
    caseDetailLoading.value = true; shell.error = ''
    try {
      await workspaceLeases.enterCase(row.caseUid)
      const response = await apiFetch('/api/cases?caseUid=' + encodeURIComponent(row.caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      selectedCase.value = body.case
      resetClaims()
      await loadMasterData({ required: true })
      caseDetailTab.value = 'overview'
      resetCaseDocuments({ resetReminder: true })
      caseWorkflow.value = null
      activeView.value = 'case-detail'
      // Word 文件的 AE Email 要靠人員清單補；重新登入／F5／直接連結時清單尚未載入，文件會被擋
      await Promise.all([loadCaseWorkflow(), loadCaseDocuments(), can('cases.write') ? loadPersonnelOptions() : null, can('cases.read.all') && !overseaEnabled(selectedPayload.value) ? loadClaims() : null])
      window.scrollTo({ top: 0 })
    } catch (err) {
      shell.error = err instanceof Error ? err.message : String(err)
      ElMessage.error(shell.error)
    } finally { caseDetailLoading.value = false }
  }

  function editSelectedCase() {
    if (['draft', 'posted', 'reversed', 'closed'].includes(selectedCase.value?.status)) startEditCase(selectedCase.value)
  }

  async function acquireCurrentCase() {
    const uid = leaseState.caseUid
    if (!uid) return
    try {
      if (activeView.value === 'case-create') {
        await ElMessageBox.confirm('Acquiring control reloads the latest case data. Copy any unsaved input before continuing.', 'Acquire control', { confirmButtonText: 'Reload and acquire', cancelButtonText: 'Stay here', type: 'warning' })
      }
      if (!await workspaceLeases.acquireCase()) return ElMessage.warning(`This case is still in use${leaseState.caseHolder ? ` by ${leaseState.caseHolder}` : ''}.`)
      if (activeView.value === 'case-create') await startEditCase({ caseUid: uid, status: editingOriginalStatus.value })
      else await startViewCase({ caseUid: uid })
    } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
  }

  async function acquireReferenceControl() {
    try {
      if (!await workspaceLeases.enterReference()) ElMessage.warning(`The reference list is still in use${leaseState.referenceHolder ? ` by ${leaseState.referenceHolder}` : ''}.`)
    } catch (error) { ElMessage.error(error.message) }
  }

  function collectPayloadAnnounceIssues(value, generic = false) {
    if (overseaEnabled(value) && !generic) {
      return collectOverseaIssues(value).map(i => i.label)
    }
    const storedValue = value
    value={...value,...(value?.draftInput || {})}
    const issues = [...insuranceIssues(value),...facilitySelectionIssues(value),...cglQsIssues(value),...productRecallIssues(value),...propertyQsCurrencyIssues(value),...stpIssues(value),...(ordinaryDraftScope(value) ? draftFormatIssues(value) : [])].map(issue => issue.label)
    if (ordinaryDraftScope(value)) issues.push(...premiumInputErrors(value, storedValue))
    const add = (label) => issues.push(label)
    if (!value.parentTwRef && requiresManualTwRef(value) && !filled(value?.manualTwRef)) add('TW Ref. (for AUW)')
    if (!Number.isInteger(Number(value?.ownerPersonnelId)) || Number(value.ownerPersonnelId) < 1) add('Case Owner');
    ;[
      ['reinsuranceStructure', 'Reinsurance type'], ['ae', 'Account Executive'], ['currency', 'Currency'],
      ['classOfBusiness', 'Class'], ['newOrRenew', 'New / Renew'], ['type', 'Type'],
      ['reinsured', 'Reinsured'], ['originalInsured', 'Original insured (EN)'],
      ['policyFrom', 'Effective date'], ['policyTo', 'Expiration date'], ['interest', 'Interest']
    ].forEach(([field, label]) => { if (field === 'type' && isStandardCgl(value) || field === 'interest' && fixedFacilityInterest(value)) return; if (!filled(value?.[field])) add(label) })
    if (filled(value?.parentTwRef)) {
      if (!filled(value?.endoEffectiveDate)) add('Endorsement effective date')
      if (!Array.isArray(value?.endoTypes) || !value.endoTypes.length) add('At least one endorsement type')
      if (!filled(value?.endoText)) add('Endorsement wording')
    }
    const situations = Array.isArray(value?.situations) ? value.situations : []
    if (!situations.length && !recallScope(value) && !cglXolScope(value)) add(isStandardCgl(value) ? 'Principal Address' : 'Situation')
    situations.forEach((row, index) => {
      if ((recallScope(value) || cglXolScope(value)) && !filled(row?.address) && !filled(row?.postcode)) return
      if (!filled(row?.address)) add(isStandardCgl(value) ? `Principal Address ${index + 1}` : `Situation ${index + 1} Risk Address`)
      if (!validPostcode(row?.postcode, value)) add(`${isStandardCgl(value) ? 'Principal Address' : 'Situation'} ${index + 1} Postcode`)
    })
    const reinsurers = Array.isArray(value?.reinsurers) ? value.reinsurers : []
    if (!reinsurers.length) add('Schedule of Security')
    reinsurers.forEach((row, index) => {
      if (!filled(row?.name)) add(`Reinsurer ${index + 1}`)
      if (!filled(row?.sharePct)) add(`Reinsurer ${index + 1} Order hereon`)
      if (!overseaEnabled(value) && !filled(row?.premium)) add(`Reinsurer ${index + 1} Premium`)
      if (!overseaEnabled(value) && !cglXolScope(value) && !filled(row?.riCommPct)) add(`Reinsurer ${index + 1} Deductions`)
      if (!overseaEnabled(value) && !filled(row?.taxPct)) add(`Reinsurer ${index + 1} Tax`)
      if (isAuwReinsurer(row?.name)) {
        if (row.foreignBroker !== AUW_FOREIGN_BROKER) add(`Reinsurer ${index + 1} Foreign RI Broker must be Howden Specialty Limited for AUW`)
        if (filled(row?.taxPct) && Number(row.taxPct) !== 0) add(`Reinsurer ${index + 1} Tax must be 0% for AUW`)
      }
    });
    [['limitOfLiability', liabilityLimitLabel(value)], ...(!recallScope(value) && !cglXolScope(value) ? [['deductibles', 'Deductibles']] : []), ['originalConditions', 'Original Conditions'], ...((isStandardCgl(value) || recallScope(value) || value?.classOfBusiness === 'Stock Throughput') ? [] : [['occupation', value?.classOfBusiness === 'Electronic Equipment' ? 'Subject Matter Insured' : 'Occupation'], ...(value?.classOfBusiness === 'Electronic Equipment' ? [] : [['construction', 'Construction']])])]
      .forEach(([field, label]) => { if (field === 'originalConditions' && allSumInsuredFacility(value) && !cglQsScope(value) && !cglXolScope(value)) return; if (!filled(value?.[field])) add(label) })
    if ((cglQsScope(value) || cglXolScope(value)) && !filled(value?.originalExclusions)) add('Original Exclusions')
    if (!isStandardCgl(value) && !recallScope(value) && value?.classOfBusiness !== 'Stock Throughput' && value?.basisOfValuation === 'Other' && !filled(value?.basisOfValuationOther)) add('Basis of Valuation — Other')
    if (value?.classOfBusiness === 'Electronic Equipment') {
      equipmentCoverageIssues(value.equipmentCoverage).forEach(add)
    } else if (!isStandardCgl(value) && !recallScope(value) && value?.classOfBusiness !== 'Stock Throughput') {
    const sumInsured = Array.isArray(value?.sumInsured) ? value.sumInsured : []
    if (!sumInsured.length) add('Breakdown of Sum Insured')
    sumInsured.forEach((row, index) => {
      if (!filled(row?.category)) add(`Sum insured ${index + 1} Interest insured`)
      if (!validSumInsuredAmount(row?.amount)) add(`Sum insured ${index + 1} Amount must be greater than 0`)
    })
    sumInsuredPlacementIssues(value).forEach(issue => add(issue.label))
    }
    cglUnderlyingIssues(value).forEach(issue => add(issue.label))
    cglXolIssues(value).forEach(issue => add(issue.label))
    cglTypeIssues(value).forEach(issue => add(issue.label))
    cglRiskDetailsIssues(value).forEach(issue => add(issue.label))
    cglInformationIssues(value).forEach(issue => add(issue.label))
    cglAggregateIssues(value).forEach(issue => add(issue.label))
    if (!filled(value?.lossAdvisedDate)) add('Loss record advised by broker on')
    if (!validLossRecordYears(value?.lossRecordYears, value)) add('Loss history years')
    const lossRecord = Array.isArray(value?.lossRecord) ? value.lossRecord : []
    if (filled(value?.lossRecordYears) && Number(value.lossRecordYears) === 0 && lossRecord.length) add('Loss Record must be empty when loss history years is 0')
    lossRecord.forEach((row, index) => {
      if (!filled(row?.date)) add(`Loss ${index + 1} Date of Loss`)
      if (!filled(row?.cause)) add(`Loss ${index + 1} Cause`)
      if (!filled(row?.lossPaid)) add(`Loss ${index + 1} Loss Amount`)
    });
    claimLossSnapshotIssues(value).forEach(add);
    [['originalPremium', '100% Premium']]
      .forEach(([field, label]) => { if (!filled(value?.[field])) add(label) })
    if (value?.installmentEnabled) {
      const installmentResult = installmentValidationFor(value)
      if (!installmentResult.valid) add(installmentResult.message)
      if (value?.renewedFromTwRef) {
        const start = String(value.policyFrom || '')
        const expiry = String(value.policyTo || '')
        ;(Array.isArray(value.performanceInstallments) ? value.performanceInstallments : []).forEach((row, index) => {
          const month = String(row?.performanceMonth || '')
          const validMonth = /^\d{4}-(0[1-9]|1[0-2])$/.test(month)
          const nextMonth = validMonth
            ? new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 1)).toISOString().slice(0, 10)
            : ''
          if (!validMonth || !(`${month}-01` < expiry && nextMonth > start)) {
            add(`Installment ${index + 1} performance month must be within renewal coverage`)
          }
          const baseDate = String(row?.paymentBaseDate || '')
          if (!(baseDate >= start && baseDate < expiry)) {
            add(`Installment ${index + 1} payment base date must be within renewal coverage`)
          }
        })
      }
    }
    if (value?.splitEnabled) {
      const splitResult = splitValidationFor(value)
      if (!splitResult.valid) add(splitResult.message)
    }
    propertyIssues(value).forEach(issue => add(issue.label))
    issues.push(...constructionIssues(value).map(i=>i.label))
    return adjustClientIssues(value, issues.concat(shareClientIssues(value, storedValue).map(i => i.label)), true)
  }

  function validPostcode(value, caseData = draft) { if((cglQsScope(caseData) || cglXolScope(caseData) || recallScope(caseData)) && !filled(value))return true; return (propertyScope(caseData) || caseData?.classOfBusiness === 'Stock Throughput') ? propertyPostcode(value) : /^\d{3,6}$/.test(String(value || '').trim()) }
  function validPositiveInteger(value) {
    const number = Number(value)
    return filled(value) && Number.isInteger(number) && number > 0
  }
  function validLossRecordYears(value, caseData) {
    const number = Number(value)
    return filled(value) && Number.isInteger(number) && number >= 0
      && (number > 0 || (caseData?.newOrRenew === 'New' && !filled(caseData?.renewedFromTwRef)))
  }

  function fieldInvalid(key, validator) {
    if (key === 'manualTwRef' && manualRefSaveAttempted.value && requiresManualTwRef(draft)) return !filled(draft.manualTwRef)
    if (key === 'lossAdvisedDate' && lossSaveAttempted.value) return !filled(draft.lossAdvisedDate)
    if (key === 'lossRecordYears' && lossSaveAttempted.value) return !validLossRecordYears(draft.lossRecordYears, draft)
    if (!reviewAttempted.value) return false
    if (key==='aggregateLimit' && isStandardCgl(draft)) return cglAggregateIssues(draft).length > 0
    if (key==='construction' && constructionScope(draft)) return constructionIssues(draft).length>0
    if (placingRulesEnabled(draft) && key === "reinsuredRetention") return false
    if (newCgl(draft) && key === "interest") return false
    if (newCgl(draft) && key === "deductibles") return !filled(draft.deductibles) && !filled(draft.selfInsuredRetention)
    if ([...insuranceIssues(draft),...propertyIssues(draft),...cglQsIssues(draft),...productRecallIssues(draft),...propertyQsCurrencyIssues(draft),...(relaxedDraft.value ? draftFormatIssues(draft) : [])].some(issue => issue.field === key)) return true
    const value = draft[key]
    if (Array.isArray(value)) return value.length === 0
    if (validator === 'positiveInteger') return !validPositiveInteger(value)
    if (validator === 'lossRecordYears') return !validLossRecordYears(value, draft)
    return !filled(value)
  }

  function rowInvalid(listName, index, key, validator) {
    if (!reviewAttempted.value) return false
    const row = draft[listName] && draft[listName][index]
    const value = row && row[key]
    if (listName === 'situations' && key === 'address' && (newCgl(draft) || recallScope(draft) && !filled(row?.postcode))) return false
    if (validator === 'postcode') return !validPostcode(value)
    if (listName === 'sumInsured' && key === 'category' && sumInsuredPlacementIssues(draft).some(issue => issue.kind === 'duplicate' && issue.field === `sumInsured.${index}.category`)) return true
    if (validator === 'sumInsuredLocation') return sumLocationIndex(row, draft.situations.length) === null
    if (validator === 'sumInsuredAmount') return !validSumInsuredAmount(value)
    return !filled(value)
  }

  function collectOverseaIssues(value) {
    return [...financialIssues(value),...overseaIssues(value,true)].map(i => ({section:'oversea',label:typeof i === 'string' ? i : i.label}))
  }

  function collectRequiredIssues() {
    const person = personnelRecords.value.find(row => Number(row.id) === Number(draft.aePersonnelId))
    const email = draft.aePersonnelId ? String(person ? person.email || '' : draft.aeResolvedEmail || '').trim() : String(draft.aeEmail || '').trim()
    const emailMissing = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
    if (overseaEnabled(draft)) return [...collectOverseaIssues(draft), ...(!Number.isInteger(Number(draft.ownerPersonnelId)) || Number(draft.ownerPersonnelId) < 1 ? [{section:'oversea', label:'Case Owner'}] : []), ...(emailMissing ? [{section:'oversea', label:'Account Executive must have a valid Email.'}] : [])]
    const integrity=financialIssues(draft)
    if(integrity.length)return integrity.map(issue=>({section:'security',label:issue.label}))
    const issues = []
    const add = (section, label) => {
      if (draft.parentTwRef && ['Case Owner', 'Account Executive'].includes(label)) section = 'personnel'
      if (draft.parentTwRef && ['Endorsement effective date', 'At least one endorsement type', 'Endorsement wording'].includes(label)) section = 'endorsementDetails'
      const combined = ['Property', 'Electronic Equipment'].includes(draft.classOfBusiness)
        ? ['occupation', 'sumInsured', 'loss', 'specialAgreement'].includes(section)
        : isCglInformation.value && ['loss', 'specialAgreement'].includes(section)
      issues.push({ section: combined ? 'information' : section, label })
    }
    if (emailMissing) add('personnel', 'Account Executive must have a valid Email.')
    insuranceIssues(draft).forEach(issue => add('risk', issue.label))
    facilitySelectionIssues(draft).forEach(issue => add('security', issue.label))
    productRecallIssues(draft).forEach(issue => add(issue.field.startsWith('productRecall') ? 'risk' : 'terms', issue.label))
    stpIssues(draft).forEach(issue => add(issue.field.startsWith('reinsurers') ? 'security' : 'information', issue.label))
    if (relaxedDraft.value) premiumInputErrors(draft, editingAccountingBaseline.value).forEach(label => add('cedantPremium', label))
    ;[...cglQsIssues(draft),...propertyQsCurrencyIssues(draft),...(relaxedDraft.value ? draftFormatIssues(draft) : [])].forEach(issue=>add(issue.field.startsWith('performanceInstallments') || ['originalPremium','riCommPct','taxPct','paymentTermsDays'].includes(issue.field) ? 'cedantPremium' : issue.field.startsWith('loss') ? 'information' : issue.field.startsWith('reinsurers') ? 'security' : issue.field==='splitParties' ? 'split' : 'risk',issue.label))
    if (!draft.parentTwRef && hasManualTwRefReinsurer.value && !filled(draft.manualTwRef)) add('security', 'TW Ref. (for AUW)')
    ;[
      ['reinsuranceStructure', 'Reinsurance type'], ['ae', 'Account Executive'], ['currency', 'Currency'],
      ['classOfBusiness', 'Class'], ['newOrRenew', 'New / Renew'], ['type', 'Type'],
      ['reinsured', 'Reinsured'], ['originalInsured', 'Original insured (EN)'],
      ['policyFrom', 'Effective date'], ['policyTo', 'Expiration date'], ['interest', 'Interest']
    ].forEach(([key, label]) => { if (key === 'type' && isCglInformation.value || key === 'interest' && fixedFacilityInterest(draft)) return; if (!filled(draft[key])) add('risk', label) })
    if (draft.parentTwRef) {
      if (!filled(draft.endoEffectiveDate)) add('risk', 'Endorsement effective date')
      if (!Array.isArray(draft.endoTypes) || !draft.endoTypes.length) add('risk', 'At least one endorsement type')
      if (!filled(draft.endoText)) add('risk', 'Endorsement wording')
    }
    if (!draft.situations.length && !recallScope(draft) && !cglXolScope(draft)) add('risk', isCglInformation.value ? 'Principal Address' : 'Situation')
    draft.situations.forEach((row, index) => {
      if ((recallScope(draft) || cglXolScope(draft)) && !filled(row.address) && !filled(row.postcode)) return
      if (!filled(row.address)) add('risk', isCglInformation.value ? `Principal Address ${index + 1}` : `Situation ${index + 1} Risk Address`)
      if (!validPostcode(row.postcode)) add('risk', `${isCglInformation.value ? 'Principal Address' : 'Situation'} ${index + 1} Postcode`)
    })

    if (!draft.reinsurers.length) add('security', 'Schedule of Security')
    draft.reinsurers.forEach((row, index) => {
      if (!filled(row.name)) add('security', `Reinsurer ${index + 1}`)
      if (!filled(row.sharePct)) add('security', `Reinsurer ${index + 1} Order hereon`)
    })

    if (!filled(draft.limitOfLiability)) add('terms', liabilityLimitLabel(draft))
    if (!recallScope(draft) && !cglXolScope(draft) && !filled(draft.deductibles)) add('terms', 'Deductibles')
    if ((cglQsScope(draft) || cglXolScope(draft)) && !filled(draft.originalExclusions)) add('terms', 'Original Exclusions')
    if ((!allFacilityReinsurers.value || cglQsScope(draft) || cglXolScope(draft)) && !filled(draft.originalConditions)) add('terms', 'Original Conditions')
    if (!isCglInformation.value && !recallScope(draft) && !isStp(draft) && draft.basisOfValuation === 'Other' && !filled(draft.basisOfValuationOther)) add('terms', 'Basis of Valuation — Other')
    if (!isCglInformation.value && !recallScope(draft) && !isStp(draft)) {
    if (!filled(draft.occupation)) add('occupation', draft.classOfBusiness === 'Electronic Equipment' ? 'Subject Matter Insured' : 'Occupation')
    if (draft.classOfBusiness !== 'Electronic Equipment' && !filled(draft.construction)) add('occupation', 'Construction')

    if (draft.classOfBusiness === 'Electronic Equipment') {
      equipmentCoverageIssues(draft.equipmentCoverage).forEach(label => add('sumInsured', label))
    } else {
    if (!draft.sumInsured.length) add('sumInsured', 'Breakdown of Sum Insured')
    draft.sumInsured.forEach((row, index) => {
      if (!filled(row.category)) add('sumInsured', `Sum insured ${index + 1} Interest insured`)
      if (!validSumInsuredAmount(row.amount)) add('sumInsured', `Sum insured ${index + 1} Amount must be greater than 0`)
    })
    sumInsuredPlacementIssues(draft).forEach(issue => add('sumInsured', issue.label))
    }
    }
    cglUnderlyingIssues(draft).forEach(issue => add('terms', issue.label))
    cglXolIssues(draft).forEach(issue => add('terms', issue.label))
    if (draft.propertyXolRules === 'property-xol-v1' && draft.reinsuranceStructure === 'XOL') {
      if (!filled(draft.propertyXolExcess) || Number(draft.propertyXolExcess) < 0) add('terms', 'Excess of must be 0 or greater.')
      if (Number(draft.limitOfLiability) <= 0) add('terms', 'Limit of Liability must be greater than 0.')
    }
    cglTypeIssues(draft).forEach(issue => add('risk', issue.label))
    cglRiskDetailsIssues(draft).forEach(issue => add('risk', issue.label))
    cglInformationIssues(draft).forEach(issue => add('information', issue.label))
    cglAggregateIssues(draft).forEach(issue => add('terms', issue.label))
    if (!filled(draft.lossAdvisedDate)) add('loss', 'Loss record advised by broker on')
    if (!validLossRecordYears(draft.lossRecordYears, draft)) add('loss', 'Loss history years')
    if (filled(draft.lossRecordYears) && Number(draft.lossRecordYears) === 0 && draft.lossRecord.length) add('loss', 'Loss Record must be empty when loss history years is 0')
    draft.lossRecord.forEach((row, index) => {
      if (!filled(row.date)) add('loss', `Loss ${index + 1} Date of Loss`)
      if (!filled(row.cause)) add('loss', `Loss ${index + 1} Cause`)
      if (!filled(row.lossPaid)) add('loss', `Loss ${index + 1} Loss Amount`)
    });
    claimLossSnapshotIssues(draft).forEach(label => add('loss', label))

    ;[
      ['originalPremium', '100% Premium'],
    ].forEach(([key, label]) => { if (!filled(draft[key])) add('cedantPremium', label) })
    if (draft.installmentEnabled) {
      const installmentResult = installmentValidationFor(draft)
      if (!installmentResult.valid) add('cedantPremium', installmentResult.message)
    }
    if (draft.splitEnabled) {
      const splitResult = splitValidationFor(draft)
      if (!splitResult.valid) add('split', splitResult.message)
    }
    draft.reinsurers.forEach((row, index) => {
      if (!filled(row.premium)) add('security', `Reinsurer ${index + 1} Premium`)
      if (!filled(row.riCommPct)) add('security', `Reinsurer ${index + 1} Deductions`)
      if (!filled(row.taxPct)) add('security', `Reinsurer ${index + 1} Tax`)
    })
    propertyIssues(draft).forEach(issue => add(issue.field.startsWith('performanceInstallments') || ['originalPremium','riCommPct','taxPct','paymentTermsDays'].includes(issue.field) ? 'cedantPremium' : issue.field.startsWith('reinsurers') ? 'security' : issue.field === 'splitParties' ? 'split' : 'risk', issue.label))
    issues.push(...constructionIssues(draft).map(i=>({...i,section:'occupation'})))
    return adjustClientIssues(draft, issues.concat(shareClientIssues(draft, editingAccountingBaseline.value).map(i => ({...i,section: "security"}))))
  }

  const reviewDraftCase = computed(() => selectedCase.value?.status === 'draft' && selectedCase.value?.caseUid === editingCaseUid.value)

  async function prepareDraftReview() {
    if (relaxedDraft.value) {
      if (!await draftAutosave.flush(true)) { ElMessage.error(autosaveError.value || 'Save the Draft before reviewing evidence.'); return false }
    } else if (!await saveDraft({ stayInForm: true })) return false
    if (!editingCaseUid.value) return false
    const body = await jsonOrThrow(await apiFetch('/api/cases?caseUid=' + encodeURIComponent(editingCaseUid.value), { headers: { Accept: 'application/json' } }))
    if (body.case?.caseUid !== editingCaseUid.value || body.case.status !== 'draft') throw new Error('The case changed. Reload before reviewing evidence.')
    selectedCase.value = body.case
    editingRowVersion.value = Number(body.case.rowVersion)
    resetCaseDocuments()
    announceConfirmed.value = false
    await loadCaseDocuments()
    editingEndorsementSection.value = ''
    sectionEditBaseline = ''
    return true
  }

  async function reviewAndConfirm() {
    if (reviewPreparing.value || saving.value || announcing.value) return
    try { await loadMasterData({ required: true }) }
    catch (err) { ElMessage.error(err instanceof Error ? err.message : String(err)); return }
    reviewAttempted.value = true
    const issues = collectRequiredIssues()
    if (!issues.length) {
      reviewPreparing.value = true
      try {
        if (editingOriginalStatus.value === 'draft' && !await prepareDraftReview()) return
        reviewDialogVisible.value = true
      } catch (err) { reportWriteError(err, editingCaseUid.value ? () => startEditCase({ caseUid: editingCaseUid.value, status: editingOriginalStatus.value }) : undefined) }
      finally { reviewPreparing.value = false }
      return
    }
    openSections.value = Array.from(new Set(openSections.value.concat(issues.map((issue) => issue.section))))
    ElMessage.error(validationMessage.value)
    await nextTick()
    window.setTimeout(() => {
      const first = document.querySelector('.case-form .is-required-error, .case-form .required-invalid')
      if (!first) return
      first.scrollIntoView({ behavior: 'smooth', block: 'center' })
      const focusTarget = first.querySelector('input, textarea, button, [role="combobox"]')
      if (focusTarget && typeof focusTarget.focus === 'function') focusTarget.focus({ preventScroll: true })
    }, 180)
  }

  async function saveReviewedDraft() {
    reviewDialogVisible.value = false
    await saveDraft()
  }

  watch(() => [draft.policyFrom, draft.policyTo], () => {
    if (!loading.value && editingOriginalStatus.value === 'draft') recomputeRenewal(draft)
  }, {flush:'post'})

  function plainDraft() {
    if (editingOriginalStatus.value === 'draft') recomputeRenewal(draft)
    if(!cglQsScope(draft)) syncSumInsuredMode()
    applyAuwReinsurerRules()
    const value = JSON.parse(JSON.stringify(draft))
    value.construction = constructionText(value)
    delete value.draftInput
    delete value.pendingClause
    value.clauseDetails = draftClauseDetails.value.map(row => ({ ...row }))
    value.manualClauses = resolveClauseTitles(value.manualClauses, mdmRecords.value, draft)
    value.situations.forEach((row) => delete row.clientKey)
    value.reinsurers.forEach((row) => delete row.clientKey)
    value.sumInsured.forEach((row) => delete row.clientKey)
    value.performanceInstallments.forEach((row) => delete row.clientKey)
    value.splitParties.forEach((row) => delete row.clientKey)
    value.lossRecord.forEach((row) => delete row.clientKey)
    return value
  }

  async function loadData() {
    if (!can('cases.read.all') && !can('cases.read.own')) {
      loading.value = false
      cases.value = []
      summary.value = { total: 0, draft: 0, posted: 0, closed: 0, reversed: 0 }
      return
    }
    loading.value = true; shell.error = ''
    try {
      const response = await apiFetch('/api/cases', { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      cases.value = Array.isArray(body.cases) ? body.cases : []
      summary.value = body.summary || summary.value
    } catch (err) { shell.error = err instanceof Error ? err.message : String(err) }
    finally { loading.value = false }
  }

  async function recycleDraft(row) {
    try {
      await ElMessageBox.confirm(
        'Move this Draft to the recycle bin? It can be restored for five years and cannot be permanently deleted by any role.',
        'Recycle Draft',
        { type: 'warning', confirmButtonText: 'Move to recycle bin', cancelButtonText: 'Cancel' }
      )
    } catch (_) { return }
    recycleSaving.value = true
    const temporaryLease = leaseState.caseUid !== row.caseUid
    try {
      if (!await workspaceLeases.enterCase(row.caseUid)) throw new Error(`This case is in use${leaseState.caseHolder ? ` by ${leaseState.caseHolder}` : ''}.`)
      await jsonOrThrow(await apiFetch('/api/draft-recycle-bin', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ action: 'recycle', caseUid: row.caseUid, rowVersion: Number(row.rowVersion) })
      }))
      ElMessage.success('Draft moved to the five-year recycle bin.')
      await loadData()
    } catch (err) {
      reportWriteError(err, () => loadData())
    } finally {
      if (temporaryLease) await workspaceLeases.releaseCase()
      recycleSaving.value = false
    }
  }

  function onOwnerSelected(personnelId) {
    const person = personnelRecords.value.find((row) => Number(row.id) === Number(personnelId))
    draft.ownerPersonnelName = person?.name || ''
  }

  function onAeSelected(personnelId) {
    const person = personnelRecords.value.find(row => Number(row.id) === Number(personnelId))
    draft.ae = person?.name || ''
  }

  const eligiblePersonnel = computed(() => personnelRecords.value.filter(row => row.isActive && ['sales', 'general_manager', 'admin'].includes(row.roleCode)))

  async function loadPersonnelOptions() {
    try {
      const response = await apiFetch('/api/personnel-options', { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      personnelRecords.value = Array.isArray(body.personnel) ? body.personnel : []
      if (activeView.value === 'case-create' && !isEditing.value && !draft.ownerPersonnelId && body.defaultOwnerId) {
        draft.ownerPersonnelId = Number(body.defaultOwnerId)
        onOwnerSelected(draft.ownerPersonnelId)
      }
      if (activeView.value === 'case-create' && !isEditing.value && body.defaultOwnerId) {
        draft.aePersonnelId = Number(body.defaultOwnerId)
        onAeSelected(draft.aePersonnelId)
      }
    } catch (err) {
      shell.error = err instanceof Error ? err.message : String(err)
    }
  }

  async function saveDraft({ stayInForm = false } = {}) {
    const riskIssue = [...productRecallDraftIssues(draft), ...cglOtherDraftIssues(draft)][0]
    if (riskIssue) { ElMessage.error(riskIssue.label); return }
    if(relaxedDraft.value){await draftAutosave.flush(true);return}
    const scopeIssue = facilitySelectionIssues(draft)[0]
    if (scopeIssue) {
      openSections.value = [...new Set([...openSections.value, 'security'])]
      ElMessage.error(scopeIssue.label)
      return
    }
    const premiumError = premiumInputErrors(draft, selectedPayload.value)[0]
    if (premiumError) {
      openSections.value = [...new Set([...openSections.value, 'cedantPremium', 'security'])]
      ElMessage.error(premiumError)
      return
    }
    const installmentCountError = propertyScope(draft) || isStp(draft) || overseaEnabled(draft) ? '' : installmentCountErrorFor(draft)
    if (installmentCountError) {
      openSections.value = [...new Set([...openSections.value, 'cedantPremium'])]
      ElMessage.error(installmentCountError)
      return
    }
    const deferredLossRequirements = cglQsScope(draft) || recallScope(draft)
    lossSaveAttempted.value = !(propertyScope(draft) || isStp(draft) || deferredLossRequirements)
    const lossError = overseaEnabled(draft) || deferredLossRequirements ? '' : (propertyScope(draft) || isStp(draft)) ? (filled(draft.lossRecordYears) && (!validLossRecordYears(draft.lossRecordYears, draft) || Number(draft.lossRecordYears) === 0 && draft.lossRecord.length) ? 'Loss history years must be valid; Year 0 is only for a New case with no loss entries.' : '') : !filled(draft.lossAdvisedDate)
      ? 'Loss record advised by broker on is required before saving.'
      : !validLossRecordYears(draft.lossRecordYears, draft)
        ? 'Loss history years is required, and 0 is allowed only for a New case.'
        : Number(draft.lossRecordYears) === 0 && draft.lossRecord.length
          ? 'Loss Record must be empty when loss history years is 0.' : ''
    if (lossError) {
      openSections.value = [...new Set([...openSections.value, isCglInformation.value || draft.classOfBusiness === 'Property' ? 'information' : 'loss'])]
      ElMessage.error(lossError)
      return
    }
    manualRefSaveAttempted.value = true
    if (!draft.parentTwRef && requiresManualTwRef(draft) && !filled(draft.manualTwRef)) {
      ElMessage.error('TW Ref. (for AUW) is required before saving an AUW Draft.')
      await nextTick()
      document.querySelector('[data-testid="manual-tw-ref-section"] input')?.focus()
      return
    }
    const updating = isEditing.value
    let changeReason = ''
    const accountingFields=['receiptPaymentDate','performanceMonth','ae','originalPremium','premiumAdjustment','riCommPct','taxPct','currency','reinsurers','policyFrom','policyTo','performanceInstallments','installmentEnabled','paymentTermsDays','splitParties','splitEnabled','endoEffectiveDate','reinsured','classOfBusiness','classCode','reinsuranceStructure']
    const accountingCandidate=JSON.parse(JSON.stringify(draft,(key,value)=>key==='clientKey'?undefined:value))
    const accountingChanged=accountingFields.some(key=>JSON.stringify(accountingCandidate[key]??null)!==JSON.stringify(editingAccountingBaseline.value[key]??null))
    if (updating && (propertyEnabled(draft) || overseaEnabled(draft)) && ['posted','closed','reversed'].includes(editingOriginalStatus.value) && (Boolean(draft.parentTwRef)||editingOriginalStatus.value==='reversed'||propertyScope(draft)&&draft.propertyOriginalRules==='property-original-v1'||isStp(draft)&&!draft.parentTwRef||accountingChanged)) {
      try { const answer = await ElMessageBox.prompt('Enter the reason for these changes.', 'Case change reason', { inputValidator: value => Boolean(String(value || '').trim()) || 'Reason is required.' }); changeReason = answer.value } catch { return }
    }
    // Alpha #7：Reversed 案件存檔會直接回到 Announced，要先明確確認；後端也會獨立檢查
    const wasReversed = editingOriginalStatus.value === 'reversed'
    if (updating && wasReversed) {
      try {
        await ElMessageBox.confirm(
          propertyEnabled(draft) ? 'Save the corrected case as Draft, then repeat Review / Announce using the original reference?' : 'This case was Reversed. Saving will correct it and move it back to Announced status. Continue?',
          'Confirm correction',
          { confirmButtonText: propertyEnabled(draft) ? 'Save correction as Draft' : 'Save and move to Announced', cancelButtonText: 'Cancel', type: 'warning' }
        )
      } catch { return }
    }
    saving.value = true; shell.error = ''; saveMessage.value = ''
    try {
      await loadMasterData({ required: true })
      const body = await saveWithInsuredMerge('/api/cases', updating
        ? {caseUid:editingCaseUid.value,rowVersion:editingRowVersion.value,case:plainDraft(),endorsementUnlocked:endorsementFieldsUnlocked.value,reason:changeReason,reverseCorrectionConfirmed:wasReversed,insuredMasterVersion:editingInsuredMaster.value?.rowVersion}
        : {case:plainDraft(),workspaceToken:draftWorkspaceToken}, updating ? 'PUT' : 'POST')
      if (body.workspaceLease) await workspaceLeases.enterCase(body.case.caseUid, body.workspaceLease)
      draftBaseline = draftSignature()
      if (stayInForm) {
        editingCaseUid.value = body.case.caseUid
        editingRowVersion.value = Number(body.case.rowVersion)
        editingOriginalStatus.value = body.case.status || 'draft'
        editingInsuredMaster.value = body.case.insuredMaster || null
        editingAccountingBaseline.value = plainDraft()
        return body
      }
      if (updating) editingRowVersion.value = Number(body.case.rowVersion)
      const wasAnnounced = editingOriginalStatus.value === 'posted'
      saveMessage.value = updating
        ? `${wasReversed ? (propertyEnabled(draft) ? 'Correction saved as Draft; Review / Announce required' : 'Reversed case corrected and moved to Announced') : wasAnnounced ? 'Announced case' : 'Draft'} · version ${body.case.rowVersion}.`
        : 'Draft saved. Reference will be assigned later in the confirmed workflow.'
      ElMessage.success(updating
        ? (wasReversed ? (propertyEnabled(draft) ? 'Correction saved as Draft; Review / Announce required' : 'Correction saved — case moved to Announced; record Accounting notification') : wasAnnounced ? 'Announced case updated — record Accounting notification if required' : 'Draft updated')
        : 'Draft saved')
      await loadData()
      if (updating) {
        const savedCase = { caseUid: body.case.caseUid, status: body.case.status }
        resetDraft()
        await startViewCase(savedCase)
      } else {
        await workspaceLeases.releaseCase()
        activeView.value = 'cases'
        resetDraft()
        window.scrollTo({ top: 0 })
      }
    } catch (err) {
      shell.error = err instanceof Error ? err.message : String(err)
      reportWriteError(err, () => refreshSelectedCase())
    } finally { saving.value = false }
  }

  async function saveFacilityDraft() {
    if (saving.value) return
    saving.value = true
    try {
      const updating = Boolean(editingCaseUid.value)
      const payload = { case: JSON.parse(JSON.stringify(draft)), workspaceToken: draftWorkspaceToken }
      if (updating) { payload.caseUid = editingCaseUid.value; payload.rowVersion = Number(editingRowVersion.value) }
      const result = await jsonOrThrow(await apiFetch('/api/facility-placement', {
        method: updating ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload)
      }))
      if (result.workspaceLease) await workspaceLeases.enterCase(result.case.caseUid, result.workspaceLease)
      ElMessage.success(updating ? 'Facility Draft updated.' : 'Facility Draft saved.')
      resetDraft()
      await workspaceLeases.releaseCase()
      activeView.value = 'cases'
      await loadData()
    } catch (err) { reportWriteError(err, () => loadData()) }
    finally { saving.value = false }
  }

  // 在案件畫面時再按一次左側「Account List」：回到列表（Alpha 的 selectView('cases')）
  watch(() => shell.navClicks, async () => {
    if (activeView.value === 'case-create') { await cancelNewCase(); return }
    await backToCases()
    await loadData()
  })

  // Accounting 的「開啟案件」：/cases?case=<caseUid>&tab=soa（Alpha 的 openAccountingCase）
  const route = useRoute()
  const router = useRouter()
  async function openFromQuery() {
    if(typeof route.query.draft==='string') {
      await startEditCase({caseUid:route.query.draft,status:'draft'})
      return
    }
    if (route.query.action === 'new') {
      await router.replace({ path: '/cases' })
      if (can('cases.write')) startNewCase()
      return
    }
    const caseUid = typeof route.query.case === 'string' ? route.query.case : ''
    if (!caseUid) return
    const tab = route.query.tab === 'soa' ? 'soa' : ''
    router.replace({ path: '/cases' })
    await startViewCase({ caseUid })
    if (tab && selectedCase.value?.caseUid === caseUid) caseDetailTab.value = tab
  }

  onMounted(async () => {
    workspaceLeases.start()
    await loadData()
    await openFromQuery()
  })
  onBeforeRouteLeave(() => mayLeaveDraft())
  function warnUnsavedBeforeUnload(event) {
    if (activeView.value === 'case-create' && (relaxedDraft.value ? draftAutosave.isDirty() : draftSignature() !== draftBaseline)) {
      event.preventDefault(); event.returnValue = ''
    }
  }
  watch(activeView,value=>{if(value!=='case-create' && route.query.draft)void router.replace({path:'/cases'})})

  let clauseTitleRefresh = null
  let refreshingClauseTitles = false
  async function refreshVisibleClauseTitles() {
    if (document.visibilityState === 'hidden' || refreshingClauseTitles || !['case-create', 'case-detail'].includes(activeView.value)) return
    refreshingClauseTitles = true
    try { await loadMasterData({ quiet: true }) }
    finally { refreshingClauseTitles = false }
  }
  onMounted(() => {
    window.addEventListener('beforeunload', warnUnsavedBeforeUnload)
    window.addEventListener('pagehide', workspaceLeases.stop)
    window.addEventListener('focus', refreshVisibleClauseTitles)
    document.addEventListener('visibilitychange', refreshVisibleClauseTitles)
    clauseTitleRefresh = window.setInterval(refreshVisibleClauseTitles, 30000)
  })
  onBeforeUnmount(() => {
    workspaceLeases.stop()
    window.removeEventListener('beforeunload', warnUnsavedBeforeUnload)
    window.removeEventListener('pagehide', workspaceLeases.stop)
    window.removeEventListener('focus', refreshVisibleClauseTitles)
    document.removeEventListener('visibilitychange', refreshVisibleClauseTitles)
    window.clearInterval(clauseTitleRefresh)
  })

  return {
    insuranceValidationIssues, can, activeView, currentHeader, loading, saving, saveMessage, leaseState, workspaceLeases, newPageToken, acquireCurrentCase, acquireReferenceControl,
    onAggregateInput, followCglAggregate, insuranceIssues, markRenewalPremium, isCglInformation, isStandardCgl, cglInformationIssues, displayTwRef, filterMemory, savedSort, onSortChange, isAuwReinsurer, isAllianzReinsurer, isAllianzTarget, hasAllianz, isGreatAmericanTarget, hasGreatAmerican, isQbeTarget, hasQbe, isPureAuwCase, requiresManualTwRef, hasManualTwRefReinsurer, filters, filteredCases, draft, openSections, startNewCase, cancelNewCase, onPolicyFromChange, onPolicyFromTimeChange,
    recycleSaving, recycleDraft,
    addSituation, removeSituation, addReinsurer, removeReinsurer, addSumInsured, removeSumInsured,
    isEditing, isEndorsementDraft, auwRefLocked, editingRowVersion, editingOriginalStatus, editingEndorsementSection, sectionEditorBusy, editEndorsementSection, finishEndorsementSection, startEditCase, startViewCase,
    casePreviewVisible, casePreview, openCasePreview, openPreviewFullCase, formatPolicyDateTime, formatPolicyPeriod,
    refreshSelectedCase, selectedCase, selectedPayload, selectedSumInsuredIssues, selectedSumInsuredWarning, selectedOverview, selectedCaseTransactions, caseDetailLoading, caseDetailTab, caseDetailTabLabel, backToCases, editSelectedCase,
    caseWorkflow, workflowLoading, workflowSaving, loadCaseWorkflow, createEndorsement, createRenewal, reverseSelectedCase, viewWorkflowCase,
    accountingDialogVisible, accountingForm, openAccountingNotification, saveAccountingNotification,
    claimsLoading, claimsSaving, claimsState, claimForm, paymentDialogVisible, paymentForm, createClaim, updateClaimReserve, updateClaimLossDate, updateClaimCause, openClaimPayment, recordClaimPayment, claimTotalPaid, claimCurrencyTotals, loadClaims, claimCurrencyDialogVisible, claimCurrencyForm, openClaimCurrency, saveClaimCurrency, claimSnapshotSaving, saveClaimSnapshot, retryClaimSnapshot,
    generatedWordFiles, generatedWordHistory, generatedWordIssues, isQsWordCase,
    documentsLoading, documentsSaving, documentGenerating, generatedDocumentCase, endorsementNoteKind, endorsementNoteIssue, unsupportedDebitBankCurrency, missingDebitPaymentTerms, missingDebitInstallmentBaseDates, missingDebitInstallmentPaymentTerms, missingDebitInstallmentAllocation, invalidDebitInstallmentAllocation, caseDocuments, documentCoverage, signedSlipReminder, documentForm, documentFileList, selectedReinsurers, documentReadinessText, selectedAnnounceIssues,
    caseReminders, remindersLoading, loadCaseReminders, reminderPreview, reminderPreviewVisible, openReminderPreview, reminderStatusLabel, reminderStatusType, paymentReminderLabel,
    downloadGeneratedDocument, loadCaseDocuments, onCaseDetailTabChange, onDocumentKindChange, onDocumentFileChange, onDocumentFileRemove, uploadCaseDocument,
    toggleDocumentSelection, downloadCaseDocument, deleteCaseDocument, documentKindLabel, displayReinsurerName, formatFileSize, formatDateTime,
    announceDialogVisible, announceConfirmed, announcing, openAnnounceReview, announceSelectedCase,
    personnelRecords, eligiblePersonnel, onOwnerSelected, onAeSelected, departmentLabel,
    overseaEnabled, RICaseCalculations, masterOptions, caseEntryAllowed, onClassSelected, structureLabel, recomputeType, onStructureSelected, onReinsurerSelected, facilityStructureAllowed,
    draftClauseDetails, caseClauseDraft, addCaseClause, removeCaseClause, isManualClause, clauseSourceLabel, CGL_CLAUSE_PRESETS, toggleCglTemplateClause, cglAnnual,
    reviewPreparing, reviewDraftCase, reviewAttempted, reviewReady, validationMessage, fieldInvalid, rowInvalid, reviewAndConfirm,
    isSwissCgl, isSwissProperty, isSwissFacility, reviewDialogVisible, totalOrderHereon, totalSumInsured, draftSumInsuredWarning, sumInsuredGroups, unassignedSumInsured, sumGroupInvalid, allSumInsuredFacility, allFacilityReinsurers, hasNonFacilityReinsurer, lossRecordSummary, lossRecordYearsMin, installmentAllocations, installmentStatus,
    addInstallment, removeInstallment, onInstallmentToggle, installmentRowInvalid,
    propertyScope, propertyEnabled, fixedCedant, propertyInputLocked, validPostcode, onInstallmentDateChange, onInstallmentMonthChange, onSplitPctChange,
    splitStatus, onSplitToggle, splitPartyInvalid, splitPersonOptions, onSplitPersonSelected,
    formatAmount, formatMoney, selectedMoney, selectedDataIssues, formatCurrency, formatMoneyInput, parseMoneyInput, saveReviewedDraft,
    addLossRecord, removeLossRecord, lossRowInvalid,
    statusLabel, loadData, saveDraft, saveFacilityDraft, cglQsScope, propertyQsCurrencyScope, keyInScope, relaxedDraft, autosaveMessage, autosaveError, autosaveTouch, autosaveBlur, retryAutosave, onCurrencySelected
  }
}

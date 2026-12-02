import { computed, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { apiFetch } from '../api'
import { reportWriteError } from '../alpha/format'

const emptyClaimsState = () => ({ rootCaseUid: '', rootTwRef: '', rootStatus: '', rootRowVersion: null, currency: '', claims: [], actions: { canWrite: false } })

export function useCaseClaims({ selectedCase, refreshSelectedCase }) {
  const claimsLoading = ref(false)
  const claimsSaving = ref(false)
  const claimsState = ref({ ...emptyClaimsState(), splitSource: { reinsurers: [] } })
  const claimForm = reactive({ lossNo: '', dateOfLoss: '', outstandingReserve: null, causeOfLoss: '', currency: '' })
  const paymentDialogVisible = ref(false)
  const claimCurrencyDialogVisible = ref(false)
  const claimCurrencyForm = reactive({ claimId: null, currency: '', reason: '', hasPayments: false })
  const activeClaimId = ref(null)
  const paymentForm = reactive({ date: '', amount: null, note: '' })

  function resetClaims() {
    claimsState.value = { ...emptyClaimsState(), claimLossRecord: [] }
  }

  async function loadClaims() {
    if (!selectedCase.value?.caseUid) return
    claimsLoading.value = true
    try {
      const response = await apiFetch('/api/claims?caseUid=' + encodeURIComponent(selectedCase.value.caseUid), { headers: { Accept: 'application/json' } })
      const body = await response.json()
      if (!response.ok) throw new Error(body.message || body.error || ('HTTP ' + response.status))
      claimsState.value = body.claimsState
      claimForm.currency = body.claimsState.currency || ''
    } catch (err) {
      ElMessage.error(err instanceof Error ? err.message : String(err))
    } finally { claimsLoading.value = false }
  }

  async function submitClaimAction(action, extra = {}) {
    claimsSaving.value = true
    try {
      const response = await apiFetch('/api/claims', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          action,
          caseUid: selectedCase.value.caseUid,
          rowVersion: claimsState.value.rootRowVersion,
          ...extra
        })
      })
      const body = await response.json()
      if (!response.ok) {
        const requestErr = new Error(body.message || body.error || ('HTTP ' + response.status))
        requestErr.status = response.status
        throw requestErr
      }
      claimsState.value = body.claimsState
      await refreshSelectedCase()
      return true
    } catch (err) {
      reportWriteError(err, () => loadClaims())
      return false
    } finally { claimsSaving.value = false }
  }

  // 2026-11-14 owner decision: TWD Claim amounts are whole numbers in every class; others at most two decimals.
  function claimPrecisionError(value, currency, label) {
    const number = Number(String(value ?? '').replace(/,/g, ''))
    if (!Number.isFinite(number)) return ''
    const digits = String(currency || '').toUpperCase() === 'TWD' ? 0 : 2
    const factor = 10 ** digits
    return Math.abs(number * factor - Math.round(number * factor)) > 1e-7 ? `${label} has too many decimal places for ${currency || 'the Claim currency'}.` : ''
  }
  function activeClaimCurrency(claim) {
    return String(claim?.currency || claimsState.value.currency || '').toUpperCase()
  }

  async function createClaim() {
    const createError = claimPrecisionError(claimForm.outstandingReserve, claimForm.currency || claimsState.value.currency, 'Outstanding Reserve')
    if (createError) return ElMessage.error(createError)
    const saved = await submitClaimAction('create_claim', { claim: { ...claimForm } })
    if (!saved) return
    Object.assign(claimForm, { lossNo: '', dateOfLoss: '', outstandingReserve: null, causeOfLoss: '', currency: claimsState.value.currency || '' })
    ElMessage.success('Claim added')
  }

  async function updateClaimReserve(claim) {
    const reserveError = claimPrecisionError(claim.outstandingReserve, activeClaimCurrency(claim), 'Outstanding Reserve')
    if (reserveError) return ElMessage.error(reserveError)
    const saved = await submitClaimAction('update_reserve', { claimId: claim.id, outstandingReserve: claim.outstandingReserve })
    if (saved) ElMessage.success('Outstanding reserve updated')
  }

  async function updateClaimLossDate(claim) {
    try {
      const date = await ElMessageBox.prompt('Enter the Date of Loss (YYYY-MM-DD).', 'Change Date of Loss', {
        inputValue: claim.dateOfLoss || '',
        inputValidator: value => /^\d{4}-\d{2}-\d{2}$/.test(String(value || '')) || 'Enter a date in YYYY-MM-DD format.'
      })
      if (date.value === claim.dateOfLoss) return
      const reason = await ElMessageBox.prompt('Enter the reason for changing the Date of Loss.', 'Change Date of Loss', {
        inputType: 'textarea', inputValidator: value => !!String(value || '').trim() || 'Enter the reason.'
      })
      const saved = await submitClaimAction('update_loss_date', { claimId: claim.id, dateOfLoss: date.value, reason: reason.value })
      if (saved) ElMessage.success('Date of Loss updated')
    } catch (error) {
      if (error !== 'cancel' && error !== 'close') throw error
    }
  }

  async function updateClaimCause(claim) {
    try {
      const result = await ElMessageBox.prompt('Enter the Cause of Loss (optional).', 'Change Cause of Loss', {
        inputType: 'textarea', inputValue: claim.causeOfLoss || '', inputAttributes: { maxlength: 2000 }
      })
      const cause = String(result.value || '').trim()
      if (cause === (claim.causeOfLoss || '')) return
      if (await submitClaimAction('update_cause', { claimId: claim.id, causeOfLoss: cause })) ElMessage.success('Cause of Loss updated')
    } catch (error) {
      if (error !== 'cancel' && error !== 'close') throw error
    }
  }

  function openClaimCurrency(claim) {
    Object.assign(claimCurrencyForm, { claimId: claim.id, currency: claim.currency || claimsState.value.currency || '', reason: '', hasPayments: Boolean(claim.payments?.length) })
    claimCurrencyDialogVisible.value = true
  }

  async function saveClaimCurrency() {
    if (claimCurrencyForm.hasPayments && !claimCurrencyForm.reason.trim()) return ElMessage.error('Enter the reason for changing the Claim currency.')
    const saved = await submitClaimAction('update_currency', { claimId: claimCurrencyForm.claimId, currency: claimCurrencyForm.currency, reason: claimCurrencyForm.reason })
    if (saved) { claimCurrencyDialogVisible.value = false; ElMessage.success('Claim currency updated') }
  }

  function openClaimPayment(claim, payment = null) {
    activeClaimId.value = claim.id
    Object.assign(paymentForm, { date: payment?.date || '', amount: payment?.amount ?? null, note: payment?.note || '', paymentId: payment?.id ?? null, reason: '' })
    paymentDialogVisible.value = true
  }

  async function recordClaimPayment() {
    // 理賠付款可以是負數（追償、自負額沖抵等），只擋 0 與無效輸入（同 Alpha）
    if (!Number(paymentForm.amount)) return ElMessage.error('Enter a non-zero payment amount.')
    if (paymentForm.paymentId != null && !paymentForm.reason?.trim()) return ElMessage.error('Enter the correction reason.')
    const paymentClaim = (claimsState.value.claims || []).find(row => Number(row?.id) === Number(activeClaimId.value))
    const amountError = claimPrecisionError(paymentForm.amount, activeClaimCurrency(paymentClaim), 'Payment amount')
    if (amountError) return ElMessage.error(amountError)
    const saved = await submitClaimAction(paymentForm.paymentId == null ? 'record_payment' : 'correct_payment', { claimId: activeClaimId.value, paymentId: paymentForm.paymentId, reason: paymentForm.reason, payment: { ...paymentForm } })
    if (!saved) return
    paymentDialogVisible.value = false
    ElMessage.success('Claim obligations saved; Accounting records receipts and payments separately')
  }

  function claimTotalPaid(claim) {
    return (Array.isArray(claim?.payments) ? claim.payments : []).reduce((sum, payment) => sum + Number(payment?.amount || 0), 0)
  }

  const claimCurrencyTotals = computed(() => {
    const totals = new Map()
    for (const claim of claimsState.value.claims || []) {
      const currency = String(claim.currency || claimsState.value.currency || '').toUpperCase()
      const row = totals.get(currency) || { currency, reserve:0, obligations:0 }
      row.reserve += Number(claim.outstandingReserve || 0)
      row.obligations += claimTotalPaid(claim)
      totals.set(currency, row)
    }
    return [...totals.values()].sort((a,b) => a.currency.localeCompare(b.currency))
  })

  return {
    claimsLoading, claimsSaving, claimsState, claimForm, paymentDialogVisible, paymentForm,
    createClaim, updateClaimReserve, updateClaimLossDate, updateClaimCause, openClaimPayment, recordClaimPayment,
    claimTotalPaid, claimCurrencyTotals, loadClaims, resetClaims, claimCurrencyDialogVisible, claimCurrencyForm,
    openClaimCurrency, saveClaimCurrency,
  }
}

import { isStandardCgl } from './cglInformation'

export const CGL_COVERAGES = [
  'Premises-Operations Liability',
  'Products & Completed-Operation Liability',
  'Products Liability',
  'Personal & Advertising Injury Liability',
  'Medical Payment',
  'Other'
]

const nameKey = value => value.replace(/[A-Z]/g, c => c.toLowerCase())
export const cglMultiOther = payload => isStandardCgl(payload) && ['QS', 'FACULTATIVE', 'XOL'].includes(String(payload?.reinsuranceStructure || '').toUpperCase())
export function cglOtherItems(payload) {
  return Array.isArray(payload?.coveragesOtherItems) ? payload.coveragesOtherItems : (String(payload?.coveragesOther || '').trim() ? [String(payload.coveragesOther).trim()] : [])
}
export function cglOtherDraftIssues(payload) {
  if (!cglMultiOther(payload) || !payload?.coverages?.includes('Other')) return []
  const names = new Set(CGL_COVERAGES.filter(x => x !== 'Other').map(x => nameKey(x.trim()))), issues = []
  for (const value of cglOtherItems(payload)) {
    const name = String(value || '').trim(), key = nameKey(name)
    if (name && (names.has(key) || name.length > 240 || /[\r\n]/.test(name))) issues.push({ field: 'coveragesOther', label: 'Coverage names must be unique, single-line and at most 240 characters' })
    if (name) names.add(key)
  }
  return issues
}
export function cglRiskDetailsIssues(payload) {
  if (!isStandardCgl(payload)) return []
  const selected = payload?.coverages
  if (!Array.isArray(selected) || !selected.length || selected.some(item => !CGL_COVERAGES.includes(item))) return [{ field: 'coverages', label: 'Coverages — select at least one available option' }]
  if (selected.includes('Other')) {
    if (cglMultiOther(payload)) {
      const items = cglOtherItems(payload)
      if (!items.length || items.some(x => !String(x || '').trim())) return [{ field: 'coveragesOther', label: 'Coverages — Other' }]
      return cglOtherDraftIssues(payload)
    }
    if (!String(payload?.coveragesOther || '').trim()) return [{ field: 'coveragesOther', label: 'Coverages — Other' }]
  }
  return []
}
export function cglCoveragesText(payload) {
  const selected = Array.isArray(payload?.coverages) ? payload.coverages : []
  return CGL_COVERAGES.filter(item => selected.includes(item)).flatMap(item => item === 'Other' ? (cglMultiOther(payload) ? cglOtherItems(payload).map(x => String(x).trim()) : ['Other: ' + String(payload?.coveragesOther || '').trim()]) : [item]).filter(Boolean).join('\n')
}


export const CGL_TYPE_PREFIXES = ['Products Liability', 'Commercial General Liability']
export const CGL_INTEREST = 'Reinsurance of the Reinsured’s liability under the original policy.'
const CGL_SUFFIXES = { QS: 'Facultative Reinsurance', FACULTATIVE: 'Facultative Reinsurance', XOL: 'Excess of Loss Facultative Reinsurance' }

export function cglTypePrefix(payload) {
  const explicit = String(payload?.typePrefix || '').trim()
  if (explicit) return explicit
  const stored = String(payload?.type || '').trim().replace(/\s+as original$/i, '')
  if (stored.startsWith('Excess of Loss ') && stored.endsWith(CGL_SUFFIXES.QS)) return stored.slice('Excess of Loss '.length, -CGL_SUFFIXES.QS.length).trim()
  for (const suffix of [CGL_SUFFIXES.XOL, CGL_SUFFIXES.QS]) {
    if (stored.endsWith(suffix)) return stored.slice(0, -suffix.length).trim()
  }
  return stored
}

export function cglTypeSuffix(payload) {
  return CGL_SUFFIXES.QS + ' as original'
}

export function cglType(payload) {
  const prefix = cglTypePrefix(payload)
  return prefix ? (String(payload?.reinsuranceStructure || '').trim().toUpperCase() === 'XOL' ? 'Excess of Loss ' : '') + prefix + ' ' + cglTypeSuffix(payload) : ''
}

export function cglTypeIssues(payload) {
  return isStandardCgl(payload) && !CGL_TYPE_PREFIXES.includes(cglTypePrefix(payload))
    ? [{ field: 'typePrefix', label: 'Type — select Products Liability or Commercial General Liability' }] : []
}

export function liabilityLimitLabel(payload) {
  return isStandardCgl(payload) ? 'Limit of Indemnity' : 'Limit of Liability'
}


export function cglUnderlyingIssues(payload) {
  return [] // Structured XOL limits are validated by cglXolIssues.
}


export const CGL_CLAUSE_PRESETS = [
  { code: 'LMA3100', title: 'LMA3100 Sanctions Limitations and Exclusion Clause' },
  { code: 'LMA5396', title: 'LMA5396 Communicable Disease Exclusion' },
  { code: 'EXGRATIA', title: 'Excluding Ex-Gratia and without prejudice payment' }
]

// Missing values in new and legacy cases use the owner's checked default.
export function cglAnnual(payload) { return payload?.cglAnnual !== false }

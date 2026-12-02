import { filled } from './format'
import { validSumInsuredAmount } from './sumInsured'

const EQUIPMENT_TYPE_PREFIX = 'Electronic Equipment'
const EQUIPMENT_TYPE = 'Electronic Equipment Facultative Reinsurance'

export const EQUIPMENT_COVERAGES = [
  'Loss of External Data Storage Media',
  'Computer Extra Expenses',
  'Business Interruption Insurance',
]

export function applyEquipmentType(payload) {
  payload.typePrefix = EQUIPMENT_TYPE_PREFIX
  payload.type = EQUIPMENT_TYPE
}

export function equipmentCoverageIssues(rows) {
  const coverage = Array.isArray(rows) ? rows : []
  if (!coverage.length) return ['Coverage & Sum Insured']
  const issues = []
  coverage.slice(0, EQUIPMENT_COVERAGES.length + 1).forEach((row, index) => {
    if (!filled(row?.name)) issues.push(`Coverage ${index + 1} name`)
    if (!row?.notCovered && !validSumInsuredAmount(row?.amount)) {
      issues.push(`Coverage ${index + 1} amount must be greater than 0`)
    }
  })
  return issues
}

export function equipmentCoverageRows(rows, subject) {
  const remaining = (Array.isArray(rows) ? rows : []).map(row => ({ ...row }))
  const known = name => EQUIPMENT_COVERAGES.some(item => item.toLowerCase() === name.toLowerCase()) || name.toLowerCase() === 'business interruption'
  const canonical = remaining.length >= 4 && EQUIPMENT_COVERAGES.every((name, index) => String(remaining[index + 1].name || '').trim().toLowerCase() === name.toLowerCase())
  const subjectIndex = remaining.findIndex(row => subject && String(row.name || '').trim() === String(subject).trim())
  const firstIndex = canonical ? 0 : subjectIndex >= 0 ? subjectIndex : remaining.findIndex(row => !known(String(row.name || '').trim()))
  const first = firstIndex < 0 ? {} : remaining.splice(firstIndex, 1)[0]
  if (subject && first.name && first.name !== subject && !first.legacyName) first.legacyName = first.name
  if (first.notCovered === true) first.legacyNotCovered = true
  const result = [{ ...first, name: String(subject || first.name || ''), amount: first.amount ?? null, notCovered: false }]
  for (const name of EQUIPMENT_COVERAGES) {
    const index = remaining.findIndex(row => {
      const stored = String(row.name || '').trim().toLowerCase()
      return stored === name.toLowerCase() || name === 'Business Interruption Insurance' && stored === 'business interruption'
    })
    const row = index < 0 ? {} : remaining.splice(index, 1)[0]
    result.push({ ...row, name, amount: row.amount ?? null, notCovered: index < 0 ? true : row.notCovered === true })
  }
  return result.concat(remaining.filter(row => String(row.name || '').trim() || row.amount != null))
}

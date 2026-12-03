// Case selection scope is independent of each Facility's accounting rules.
const rules = [
  {
    "name": "Lloyd's Underwriter Syndicate No. 0609 AUW (Facility)",
    "label": "AUW Facility",
    "classes": [
      "Property"
    ]
  },
  {
    "name": "Allianz Global Corporate & Specialty SE, Hong Kong Branch (Facility)",
    "label": "Allianz Facility",
    "classes": [
      "Property"
    ]
  },
  {
    "name": "Great American Insurance Company, Singapore Branch (Facility)",
    "label": "Great American Facility",
    "classes": [
      "Property"
    ]
  },
  {
    "name": "QBE Hongkong & Shanghai Insurance Limited (Facility)",
    "label": "QBE Facility",
    "classes": [
      "Property"
    ]
  },
  {
    "name": "Swiss Re Asia Pte. Ltd. (Facility)",
    "label": "Swiss Re Singapore Facility",
    "classes": ["Commercial General Liability"]
  },
  {
    "name": "Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)",
    "label": "Swiss Re Asia Facility",
    "classes": [
      "Property",
      "Commercial General Liability"
    ]
  }
]
const normalizedName = name => String(name || '').trim().replace(/\s+/g, ' ').toLowerCase()
const swissCglSelection = (payload, name) => String(payload?.classOfBusiness || '').trim().toLowerCase() === 'commercial general liability'
  && ['swiss re asia pte. ltd., hong kong branch (facility)', 'swiss re asia pte. ltd. (facility)'].includes(normalizedName(name))
export function facilityStructureAllowed(payload, structure) {
  return !(Array.isArray(payload?.reinsurers) ? payload.reinsurers : []).some(row => swissCglSelection(payload, row?.name))
    || ['QS','XOL'].includes(String(structure || '').trim().toUpperCase())
}
export function facilitySelectionAllowed(payload, name) {
  if (String(payload?.classOfBusiness || '').toLowerCase() === 'product recall' && /\bfacility\b/i.test(name || '')) return false
  if (String(payload?.classOfBusiness || '').toLowerCase() === 'stock throughput' && /\bfacility\b/i.test(name || '')) return false
  const rule = rules.find(rule => normalizedName(rule.name) === normalizedName(name))
  return (!rule || rule.classes.some(klass => klass.toLowerCase() === String(payload?.classOfBusiness || '').trim().toLowerCase() || klass === 'Property' && String(payload?.classOfBusiness || '').trim().toLowerCase() === 'electronic equipment'))
    && (!swissCglSelection(payload, name) || ['QS','XOL'].includes(String(payload?.reinsuranceStructure || '').trim().toUpperCase()))
}
export function facilitySelectionIssues(payload) {
  return (Array.isArray(payload?.reinsurers) ? payload.reinsurers : []).flatMap((row, index) => {
    if (String(payload?.classOfBusiness || '').toLowerCase() === 'product recall' && /\bfacility\b/i.test(row?.name || '')) return [{field:`reinsurers.${index}.name`, label:`Reinsurer ${index + 1}: Facility is not available for Product Recall.`}]
    const rule = rules.find(rule => normalizedName(rule.name) === normalizedName(row?.name))
    if (String(payload?.classOfBusiness || '').toLowerCase() === 'stock throughput' && /\bfacility\b/i.test(row?.name || '') && !rule) return [{field:`reinsurers.${index}.name`, label:`Reinsurer ${index + 1}: Facility is not available for Stock Throughput.`}]
    if (swissCglSelection(payload, row?.name) && !['QS','XOL'].includes(String(payload?.reinsuranceStructure || '').trim().toUpperCase())) {
      return [{ field: 'reinsuranceStructure', label: `Reinsurer ${index + 1}: Swiss Re CGL Facility is available only for Quota Share or Excess of Loss.` }]
    }
    return rule && !facilitySelectionAllowed(payload, row?.name)
      ? [{ field: `reinsurers.${index}.name`, label: `Reinsurer ${index + 1}: ${rule.label} is available only for ${[...rule.classes, ...(rule.classes.includes('Property') ? ['Electronic Equipment'] : [])].join(' or ')}.` }]
      : []
  })
}

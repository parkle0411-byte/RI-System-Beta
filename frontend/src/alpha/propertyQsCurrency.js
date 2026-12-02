export const propertyQsCurrencyScope = p =>
  ['property', 'electronic equipment'].includes(String(p?.classOfBusiness || '').trim().toLowerCase()) &&
  (['QS', 'FACULTATIVE'].includes(String(p?.reinsuranceStructure || '').trim().toUpperCase()) || p?.propertyXolRules === 'property-xol-v1' && String(p?.reinsuranceStructure || '').trim().toUpperCase() === 'XOL')

export const propertyQsCurrencyIssues = p => propertyQsCurrencyScope(p) &&
  !['TWD', 'USD'].includes(String(p?.currency || '').trim().toUpperCase())
  ? [{ field: 'currency', label: 'Property QS Currency must be TWD or USD.' }] : []

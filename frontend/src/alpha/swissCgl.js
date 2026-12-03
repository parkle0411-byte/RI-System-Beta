const swissNames = new Set(['swiss re asia pte. ltd., hong kong branch (facility)', 'swiss re asia pte. ltd. (facility)'])
export const swissCglScope = (p, name = null) => ['QS','XOL'].includes(String(p?.reinsuranceStructure || '').trim().toUpperCase())
  && String(p?.classOfBusiness || '').trim().toLowerCase() === 'commercial general liability'
  && (name === null ? (p?.reinsurers || []).map(r => r?.name) : [name])
    .some(n => swissNames.has(String(n || '').trim().replace(/\s+/g, ' ').toLowerCase()))

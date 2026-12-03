export const SWISS_FACILITY_NAME='Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)'
export const SWISS_CGL_SG_NAME='Swiss Re Asia Pte. Ltd. (Facility)'
export function isSwissFacility(name){return [SWISS_FACILITY_NAME, SWISS_CGL_SG_NAME].some(n=>String(name||'').trim().replace(/\s+/g,' ').toLowerCase()===n.toLowerCase())}
export function isSwissPropertyCase(payload){return ['property','electronic equipment','commercial general liability'].includes(String(payload?.classOfBusiness||'').trim().toLowerCase())&&payload?.reinsurers?.some(row=>isSwissFacility(row.name))===true}

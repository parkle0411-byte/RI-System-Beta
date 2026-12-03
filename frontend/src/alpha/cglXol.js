import { hasText } from './hasText.js'   // 2026-12-03: shared copy of the local filled()
export const cglXolScope = p => String(p?.classOfBusiness || '').trim().toLowerCase() === 'commercial general liability' && String(p?.reinsuranceStructure || '').trim().toUpperCase() === 'XOL'
export const retentionKinds = ['Deductible', 'Self-Insured Retention']
export function emptyCglXol() {
  return {limitBasis:'any one occurrence', underlyingBasis:'any one occurrence', underlyingAmount:null, underlyingRetention:'Deductible', sublimits:[], retentions:{
    'Deductible':{active:true,amount:null,description:'each and every occurrence'},
    'Self-Insured Retention':{active:false,amount:null,description:'each and every occurrence'}
  }}
}
export function cglXolIssues(p) {
  if (!cglXolScope(p)) return []
  const x = p.cglXol || {}, issues = [], add = (field,label) => issues.push({field,label})
  const valid = value => value !== null && value !== undefined && String(value).trim() !== '' && Number.isFinite(Number(value)) && Number(value)>0 && Math.abs(Number(value)*(p.currency==='TWD'?1:100)-Math.round(Number(value)*(p.currency==='TWD'?1:100)))<1e-6
  if (!['TWD','USD'].includes(p.currency)) add('currency','CGL XOL Currency must be TWD or USD.')
  if (p.splitEnabled && ![[40,60],[70,30]].some(pair=>pair.every((value,i)=>Number(p.splitParties?.[i]?.pct)===value))) add('splitParties','Reinsurance Staff / Other Staff split must be 40% / 60% or 70% / 30%.')
  const named=(p.reinsurers || []).filter(r=>String(r.name||'').trim()), pure=named.length>0 && named.every(r=>/\(Facility\)\s*$/i.test(r.name))
  const filled=hasText
  for (const [key,label] of [['subjectivities','Subjectivities'],['taxPct','Cedant Tax'],['paymentTermsDays','Cedant Collection Days']]) if(!filled(p[key])) add(key,label+' is required.')
  if (!pure) for (const [key,label] of [['reinsuredRetention','Reinsured’s Retention'],['expressWarranties','Express Warranties'],['conditionsPrecedent','Conditions Precedent']]) if(!filled(p[key])) add(key,label+' is required.')
  const days=value=>filled(value) && Number.isInteger(Number(value)) && Number(value)>=15
  if(!days(p.paymentTermsDays)) add('paymentTermsDays','Cedant Collection Days must be an integer of at least 15.')
  ;(p.reinsurers || []).forEach((row,i)=>{
    if(!filled(row.taxPct)) add(`reinsurers.${i}.taxPct`,`Reinsurer ${i+1} Tax is required.`)
    if(!days(row.paymentTermsDays)) add(`reinsurers.${i}.paymentTermsDays`,`Reinsurer ${i+1} Payment Terms Days must be an integer of at least 15.`)
  })
  if (p.installmentEnabled && !p.parentTwRef) {
    let previous=''
    ;(p.performanceInstallments || []).forEach((row,i)=>{
      if (!valid(row.premium)) add(`performanceInstallments.${i}.premium`,`Installment ${i+1} Premium must be greater than 0 and use the currency precision.`)
      const stamp=String(row.paymentBaseDate || '')
      if (!/^\d{4}-\d{2}-\d{2}$/.test(stamp) || stamp<String(p.policyFrom || '') || stamp>String(p.policyTo || '') || previous && stamp<=previous) add(`performanceInstallments.${i}.paymentBaseDate`,'Payment Base Dates must be in the policy period and strictly increasing.')
      if(stamp) previous=stamp
      if(Number(row.paymentTermsDays)!==Number(p.paymentTermsDays)) add(`performanceInstallments.${i}.paymentTermsDays`,'Installment Cedant Collection Days must match the case.')
      ;(p.reinsurers || []).forEach((ri,j)=>{if(Number(row.reinsurerPaymentTerms?.[`r${j+1}`])!==Number(ri.paymentTermsDays)) add(`performanceInstallments.${i}.reinsurerPaymentTerms.r${j+1}`,`Installment Reinsurer ${j+1} terms must match that reinsurer.`)})
    })
  }
  if (!p.parentTwRef) {
    if (!valid(p.originalPremium)) add('originalPremium','100% Premium must be greater than 0 and use the currency precision.')
    ;(p.reinsurers || []).forEach((r,i)=>{ if (!valid(r.premium)) add(`reinsurers.${i}.premium`,`Reinsurer ${i+1} Premium must be greater than 0 and use the currency precision.`) })
  }
  ;(p.lossRecord || []).forEach((row,i)=>{if(row.lossPaid != null && (!(Number(row.lossPaid)>0) || !Number.isFinite(Number(row.lossPaid)))) add(`lossRecord.${i}.lossPaid`,`Loss ${i+1} Loss Amount must be greater than 0.`)})
  let shares=0
  ;(p.reinsurers || []).forEach((r,i)=>{
    const raw=String(r.sharePct ?? '').trim(), match=raw.match(/^(\d+)(?:\.(\d{1,8}))?$/), n=Number(raw)
    if (!match || !(n>0 && n<=100)) add(`reinsurers.${i}.sharePct`,`Reinsurer ${i+1} share must be greater than 0, at most 100%, and have at most 8 decimal places.`)
    else shares+=n
  })
  if (shares>100+1e-10) add('reinsurers','Total Order Hereon must not exceed 100%.')
  if (!valid(p.limitOfLiability)) add('limitOfLiability','Limit of Indemnity must be greater than 0 and use the currency precision.')
  const under = valid(x.underlyingAmount) ? Number(x.underlyingAmount) : null
  if (under === null) add('cglXol.underlyingAmount','Underlying Limits must be greater than 0 and use the currency precision.')
  for (const [key,label] of [['limitBasis','Limit of Indemnity'],['underlyingBasis','Underlying Limits']]) if (!['any one occurrence','any one claim'].includes(x[key])) add('cglXol.'+key,label+' requires an occurrence or claim option.')
  if (!retentionKinds.includes(x.underlyingRetention)) add('cglXol.underlyingRetention','Select the underlying Deductible or Self-Insured Retention.')
  const seen = new Set()
  ;(Array.isArray(x.sublimits)?x.sublimits:[]).forEach((r,i)=>{
    if (!valid(r.amount)) add(`cglXol.sublimits.${i}.amount`,`Sub-Limit ${i+1} requires an amount greater than 0.`)
    else if (under !== null && Number(r.amount)>under) add(`cglXol.sublimits.${i}.amount`,`Sub-Limit ${i+1} cannot exceed Underlying Limits.`)
    const name=String(r.description || '').trim(), key=name.toLowerCase()
    if (!name) add(`cglXol.sublimits.${i}.description`,`Sub-Limit ${i+1} requires a description.`)
    else if (seen.has(key)) add(`cglXol.sublimits.${i}.description`,'Combine Sub-Limits with the same description.')
    seen.add(key)
  })
  for (const kind of retentionKinds) {
    const row=x.retentions?.[kind] || {}
    if (x.underlyingRetention===kind && !row.active) add(`cglXol.retentions.${kind}`,`Complete the selected Underlying Policy ${kind}.`)
    if (!row.active) continue
    if (!valid(row.amount)) add(`cglXol.retentions.${kind}.amount`,`${kind} requires an amount greater than 0.`)
    else if (kind==='Deductible' && under!==null && Number(row.amount)>under) add(`cglXol.retentions.${kind}.amount`,'Deductible cannot exceed Underlying Limits.')
    if (!String(row.description || '').trim()) add(`cglXol.retentions.${kind}.description`,`${kind} requires a description.`)
  }
  return issues
}

const assert = require('assert')
const fs = require('fs')
const path = require('path')
const vm = require('vm')
const JSZip = require('jszip')

const dir = path.join(__dirname, '..', 'public', 'alpha-documents')
const ctx = { window: { JSZip }, JSZip, console, Intl, Date, TextEncoder, TextDecoder }
ctx.self = ctx.window
vm.createContext(ctx)
for (const file of ['docx-templates.js', 'vm-docx-generator.js']) vm.runInContext(fs.readFileSync(path.join(dir, file), 'utf8'), ctx)
const doc = ctx.window.RIDocx, templates = ctx.window.RI_DOCX_TEMPLATES
const base = {
  classOfBusiness: 'Property', reinsuranceStructure: 'QS', placingRulesVersion: 'placing-qs-20261028-v1',
  currency: 'USD', twRef: 'SAMPLE-TW260001', type: 'Facultative Reinsurance as Original',
  originalInsured: 'Example Insured', reinsured: 'Example Insurer', policyFrom: '2026-01-01', policyTo: '2027-01-01',
  interest: 'Property damage', limitOfLiability: 1000000, aggregateLimit: 1000000, originalPremium: 10000,
  originalConditions: 'Condition Alpha\nCondition Beta', originalExclusions: 'Exclusion Alpha\nExclusion Beta',
  deductibles: 'USD 10,000 each loss', paymentTermsDays: 90, lossRecordYears: 5,
  reinsurers: [{name: 'Example Reinsurer', sharePct: 100, premium: 10000}],
  situations: [{address: 'Example Road', postcode: '100'}], occupation: 'Manufacturing', construction: 'A1 Class',
  sumInsured: [{category: 'Building', amount: 1000000, locationIndex: 0}], lossRecord: [],
}
const cgl = {classOfBusiness: 'Commercial General Liability', cglCoveragesText: 'Products Liability', cglInformationRows: [{label: 'Policy Form', value: 'Occurrence Form'}]}
const variants = {
  property_qs: {}, property_facility: {reinsurers: [{name: 'Example (Facility)', sharePct: 100}]},
  property_xol: {reinsuranceStructure: 'XOL', propertyXolRules: 'property-xol-v1'},
  cgl_qs: cgl, cgl_facility: {...cgl, reinsurers: [{name: 'Example (Facility)', sharePct: 100}]},
  cgl_xol: {...cgl, reinsuranceStructure: 'XOL', cglXol: {limitBasis: 'any one occurrence', underlyingAmount: 500000, underlyingBasis: 'any one claim', underlyingRetention: 'Deductible', sublimits: [], retentions: {}}},
  product_recall: {classOfBusiness: 'Product Recall', deductibles: 10000, productRecall: {events: [{name: 'Defect', selected: true}], losses: [{name: 'Recall Costs', selected: true, amount: 400}]}},
  stp: {classOfBusiness: 'Stock Throughput', classCode: 'ST', limitOfLiability: 'USD 1,000,000', stpHubs: [], stpTurnover: []},
  equipment: {classOfBusiness: 'Electronic Equipment', equipmentCoverage: [{name: 'Equipment', amount: 1000000}]},
}
function paragraphs(xml) { return [...xml.matchAll(/<w:p(?:\s[^>]*)?>[\s\S]*?<\/w:p>/g)].map(m => m[0]) }
function numberOf(p) { return p.match(/<w:numId\b[^>]*w:val="(\d+)"/)?.[1] }
async function check(name, c) {
  const blob = await doc.generateCover(c, templates, 'nodebuffer')
  const zip = await JSZip.loadAsync(blob)
  const xml = await zip.file('word/document.xml').async('string')
  const numbering = await zip.file('word/numbering.xml').async('string')
  const ps = paragraphs(xml)
  const find = text => ps.find(p => p.includes(text))
  const condition = find('Condition Alpha'), condition2 = find('Condition Beta')
  const exclusion = find('Exclusion Alpha'), exclusion2 = find('Exclusion Beta')
  assert(condition || exclusion, `${name}: no list text was rendered`)
  const a = condition && numberOf(condition), b = exclusion && numberOf(exclusion)
  if (condition) assert(a && condition2 && numberOf(condition2) === a, `${name}: conditions continue within their own list`)
  if (exclusion) assert(b && exclusion2 && numberOf(exclusion2) === b, `${name}: exclusions continue within their own list`)
  if (a && b) assert(a !== b, `${name}: lists must have different numbering instances`)
  for (const id of [a, b].filter(Boolean)) {
    const definition = numbering.match(new RegExp(`<w:num\\b[^>]*w:numId="${id}"[^>]*>[\\s\\S]*?<\\/w:num>`))?.[0]
    assert(definition && /<w:startOverride w:val="1"\/>/.test(definition), `${name}: list ${id} starts at one`)
  }
  if (process.env.NUMBERING_SAMPLE_DIR) fs.writeFileSync(path.join(process.env.NUMBERING_SAMPLE_DIR, `${name}.docx`), blob)
  console.log(`PASS ${name}: rendered lists ${a || 'absent'}/${b || 'absent'} start at 1 independently`)
}
;(async () => {
  for (const [name, extra] of Object.entries(variants)) await check(name, {...base, ...extra})
  for (const [name, extra] of Object.entries(variants)) {
    const data = {...base, ...extra,
      originalConditions: '1. Condition Alpha\n2) Condition Beta\n1.1 Nested reference\nUnnumbered item\nClause 100 remains',
      originalExclusions: '1. Exclusion Alpha\n2) Exclusion Beta'}
    const before = JSON.stringify(data)
    const blob = await doc.generateCover(data, templates, 'nodebuffer')
    if (process.env.NUMBERING_SAMPLE_DIR) fs.writeFileSync(path.join(process.env.NUMBERING_SAMPLE_DIR, `manual_${name}.docx`), blob)
    const zip = await JSZip.loadAsync(blob)
    const xml = await zip.file('word/document.xml').async('string')
    const ps = paragraphs(xml)
    for (const text of ['Condition Alpha', 'Condition Beta']) {
      const p = ps.find(p => p.includes(text))
      assert(p && !new RegExp(`>\\s*\\d+[.)]\\s+${text}`).test(p), `${name}: existing number is removed from ${text}`)
    }
    const nested = ps.find(p => p.includes('Nested reference'))
    assert(nested && nested.includes('1.1 Nested reference'), `${name}: hierarchical reference stays intact`)
    assert(ps.some(p => p.includes('Clause 100 remains')), `${name}: numbers inside wording stay intact`)
    for (const text of ['Exclusion Alpha', 'Exclusion Beta']) {
      const p = ps.find(p => p.includes(text))
      if (p) assert(!new RegExp(`>\\s*\\d+[.)]\\s+${text}`).test(p), `${name}: existing number is removed from ${text}`)
    }
    assert.equal(JSON.stringify(data), before, `${name}: source Case data is unchanged`)
    console.log(`PASS ${name}: manual numbering is removed only in the generated document`)
  }
  // Empty sections must not leak list state into the remaining section.
  for (const [name, data] of [['only_conditions', {...base, originalExclusions: ''}], ['only_exclusions', {...base, originalConditions: ''}]]) {
    const zip = await JSZip.loadAsync(await doc.generateCover(data, templates, 'nodebuffer'))
    const xml = await zip.file('word/document.xml').async('string'), num = await zip.file('word/numbering.xml').async('string')
    const item = paragraphs(xml).find(p => p.includes(name === 'only_conditions' ? 'Condition Alpha' : 'Exclusion Alpha'))
    const id = item && numberOf(item)
    assert(id && new RegExp(`<w:num\\b[^>]*w:numId="${id}"[^>]*>[\\s\\S]*?<w:startOverride w:val="1"\\/>`).test(num), `${name}: starts at 1`)
    console.log(`PASS ${name}: remaining section starts at 1`)
  }
})().catch(error => { console.error(error); process.exit(1) })

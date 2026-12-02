const fs = require('fs')
const vm = require('vm')
const path = require('path')
const assert = require('assert')
const JSZip = require('jszip')

const dir = path.join(__dirname, '..', 'public', 'alpha-documents')
const context = { window: { JSZip }, JSZip, console }
context.self = context.window
vm.createContext(context)
for (const file of ['docx-templates.js', 'vm-docx-generator.js']) {
  vm.runInContext(fs.readFileSync(path.join(dir, file), 'utf8'), context)
}

async function main() {
  const data = {
    classOfBusiness: 'Electronic Equipment', reinsuranceStructure: 'QS',
    placingRulesVersion: 'placing-qs-20261028-v1', currency: 'TWD',
    occupation: 'Energy storage', construction: 'SHOULD NOT APPEAR',
    lossPayee: 'Example loss payee', selfInsuredRetention: 'Example SIR', coReinsuranceWarranty: 'Example warranty',
    equipmentCoverage: [
      { name: 'Battery Energy Storage System', amount: 27492000 },
      { name: 'Business Interruption', notCovered: true },
    ],
    reinsurers: [{ name: 'Example Re', sharePct: 100 }],
  }
  const file = await context.window.RIDocx.generateCover(data, context.window.RI_DOCX_TEMPLATES, 'nodebuffer')
  const zip = await JSZip.loadAsync(file)
  const xml = await zip.file('word/document.xml').async('string')
  const contents = xml.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&')
  assert(contents.includes('COVERAGE & SUM INSURED'))
  assert(contents.includes('Battery Energy Storage System'))
  assert(contents.includes('27,492,000'))
  assert(contents.includes('Business Interruption'))
  assert(contents.includes('Not Covered'))
  assert(contents.includes('Example loss payee'))
  assert(contents.includes('Example SIR'))
  assert(contents.includes('Example warranty'))
  assert(!contents.includes('SHOULD NOT APPEAR'))
  assert(!contents.includes('BREAKDOWN OF SUM INSURED'))
  assert(!xml.includes('{{SUM_INSURED_TOTAL}}'))
  console.log('Electronic Equipment Cover Note checks passed')
}

main().catch(error => { console.error(error); process.exit(1) })

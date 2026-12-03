// Regression checks for the actual Announce readiness function.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');
const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../src/views/case-workspace.script.js'), 'utf8');
function extract(start, end) {
  const first = source.indexOf(start), last = source.indexOf(end, first);
  assert(first >= 0 && last > first, start);
  return source.slice(first, last);
}
const context = {
  filled: v => v !== null && v !== undefined && (typeof v !== 'string' || v.trim() !== ''),
  requiresManualTwRef: () => false, isAuwReinsurer: () => false,
};
vm.createContext(context);
// 2026-12-03: shared hasText() used by several modules below (their import lines are removed before loading).
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/hasText.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/stp.js'), 'utf8').replace(/export /g, '') + '\nObject.assign(globalThis,{isStp,stpIssues});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/oversea.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext('(function(){'+fs.readFileSync(path.join(__dirname,'../src/alpha/construction.js'),'utf8').replace(/export /g,'')+'\nObject.assign(globalThis,{constructionIssues,constructionScope,constructionText,initializeConstruction});})()',context);
vm.runInContext("(function(){" + fs.readFileSync(path.join(__dirname, "../src/alpha/placingRules.js"), "utf8").replace(/^import .*$/gm, "").replace(/export /g, "") + "\nObject.assign(globalThis,{placingRulesEnabled,newCgl,adjustClientIssues,shareClientIssues,placingExtraIssues,businessText});})()", context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/endorsementRules.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, '') + '\nObject.assign(globalThis,{insuranceIssues});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/facilitySelection.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/dataIntegrity.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, '') + '\nObject.assign(globalThis,{financialIssues,pendingTotals});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/propertyOriginal.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, ''), context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/lib/accounting.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, '') + '\nObject.assign(globalThis,{premiumInputErrors});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/swissCgl.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/cglXol.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, '') + '\nObject.assign(globalThis,{cglXolScope,cglXolIssues,emptyCglXol});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/cglRetroactive.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/productRecall.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, ''), context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/claimLossSnapshots.js'), 'utf8').replace(/export /g, ''), context);
// 2026-11-18: the shared currency list (cglInformation.js imports it).
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/currencies.js'), 'utf8').replace(/export /g, '') + '\nObject.assign(globalThis,{ALL_CURRENCIES,FX_CURRENCIES});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/cglInformation.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, ''), context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/cglQs.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, '') + '\nObject.assign(globalThis,{cglQsScope,cglQsIssues,draftFormatIssues});})()', context);
vm.runInContext('(function(){' + fs.readFileSync(path.join(__dirname, '../src/alpha/propertyQsCurrency.js'), 'utf8').replace(/export /g, '') + '\nObject.assign(globalThis,{propertyQsCurrencyScope,propertyQsCurrencyIssues});})()', context);
vm.runInContext(extract('  const keyInScope =', '\n  const draftFamily =').replace('const ordinaryDraftScope =','globalThis.ordinaryDraftScope ='),context);
// Own scope: cglRiskDetails.js and productRecall.js both declare a local nameKey (2026-11-24).
const cglRiskSource = fs.readFileSync(path.join(__dirname, '../src/alpha/cglRiskDetails.js'), 'utf8').replace(/^import .*$/gm, '');
const cglRiskNames = [...cglRiskSource.matchAll(/^export (?:const|function) (\w+)/gm)].map(m => m[1]);
vm.runInContext('(function(){' + cglRiskSource.replace(/export /g, '') + '\nObject.assign(globalThis,{' + cglRiskNames.join(',') + '});})()', context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/sumInsured.js'), 'utf8').replace(/export /g, ''), context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/equipmentCoverage.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, ''), context);
context.FIXED_TEXT = { interest: "The Reinsured's Insurance Interest in the Real and Personal Property of the Insured including Property whilst in their Care, Custody or Control." };
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/alpha/facilityRules.js'), 'utf8').replace(/^import .*$/gm, '').replace(/export /g, ''), context);
vm.runInContext(extract('  function collectPayloadAnnounceIssues(', '\n  function validPostcode')
  + extract('  function validPostcode(value', '\n  function validPositiveInteger')
  + extract('  function validLossRecordYears(value, caseData)', '\n  function fieldInvalid'), context);
const base = {
  ownerPersonnelId: 1, reinsuranceStructure: 'QS', ae: 'QA AE', currency: 'USD',
  classOfBusiness: 'QA Class', newOrRenew: 'New', type: 'Property', reinsured: 'QA Cedant',
  originalInsured: 'QA Insured', policyFrom: '2026-01-01', policyTo: '2027-01-01', interest: 'Buildings',
  situations: [{address: '1 QA Road', postcode: '100'}],
  reinsurers: [{name: 'QA Re', sharePct: 100, premium: 1000, riCommPct: 5, taxPct: 0}],
  limitOfLiability: 1000000, deductibles: 'As original', originalConditions: 'As original',
  occupation: 'Office', construction: 'Concrete', sumInsured: [{category: 'Building', amount: 1000000}],
  lossAdvisedDate: '2026-01-01', lossRecordYears: 5, lossRecord: [],
  originalPremium: 1000, paymentTermsDays: 30, riCommPct: 10, taxPct: 0,
};
const row = {date: '2025-01-01', cause: 'Fire', lossPaid: 0};
let count = 0;
function check(name, changes, expected) {
  const actual = Array.from(context.collectPayloadAnnounceIssues({...base, ...changes}));
  assert.deepStrictEqual(actual, expected, name);
  count++;
  console.log('PASS ' + name);
}
check('positive history with no losses is clean', {}, []);
check('zero-year New with no losses is clean', {lossRecordYears: 0}, []);
check('completed row accepts zero paid loss', {lossRecord: [row]}, []);
check('empty date is reported', {lossRecord: [{...row, date: ''}]}, ['Loss 1 Date of Loss']);
check('empty cause is reported', {lossRecord: [{...row, cause: '  '}]}, ['Loss 1 Cause']);
check('missing paid amount is reported', {lossRecord: [{...row, lossPaid: null}]}, ['Loss 1 Loss Amount']);
check('all missing row fields are reported', {lossRecord: [{date: '', cause: '', lossPaid: null}]},
  ['Loss 1 Date of Loss', 'Loss 1 Cause', 'Loss 1 Loss Amount']);
check('every loss row is checked', {lossRecord: [row, {...row, cause: ''}]}, ['Loss 2 Cause']);
check('zero-year history with a row rejects without runtime error', {lossRecordYears: 0, lossRecord: [row]},
  ['Loss Record must be empty when loss history years is 0']);
check('zero-year incomplete row reports both conflicting history and missing fields',
  {lossRecordYears: 0, lossRecord: [{date: '', cause: '', lossPaid: null}]},
  ['Loss Record must be empty when loss history years is 0', 'Loss 1 Date of Loss', 'Loss 1 Cause', 'Loss 1 Loss Amount']);
check('Renew cannot use zero years', {lossRecordYears: 0, newOrRenew: 'Renew'}, ['Loss history years']);
check('renewal linkage prevents zero-year New bypass', {lossRecordYears: 0, renewedFromTwRef: 'QA-ROOT'},
  ['Loss history years']);
console.log(`${count}/${count} Loss Record readiness regression checks passed`);
assert.deepStrictEqual(Array.from(context.claimLossSnapshotIssues({renewedFromTwRef:'X', claimLossSnapshots:[{date:'2026-01-01',cause:'Fire',lossPaid:0,snapshotModified:false}]})), []);
assert.deepStrictEqual(Array.from(context.claimLossSnapshotIssues({renewedFromTwRef:'X', claimLossSnapshots:[{date:'2026-01-01',cause:'',lossPaid:0,snapshotModified:true}]})), ['Claim loss 1 Cause','Claim loss 1 Loss Amount']);
console.log('PASS renewal Claim loss snapshot readiness');

const cgl = {aggregateLimit:1000000,originalExclusions:'As original',originalInsuredCn:'QA CN',reinsuredRetention:'As original',reinsurers:[{...base.reinsurers[0],paymentTermsDays:90}],typePrefix: 'Commercial General Liability', type: 'Commercial General Liability Facultative Reinsurance as original', coverages: ['Premises-Operations Liability'], classOfBusiness: 'Commercial General Liability', occupation: '', construction: '', sumInsured: [],
  cglInformation: {policyForm: 'Occurrence Form', territorialLimits: 'USA/Canada Only', insuredBusiness: 'Manufacturing', insuredProducts: 'Products',
    estimatedTurnover: [{region: 'USA/Canada', currency: 'USD', amount: 1000000}], specialAgreementApplies: 'notApplicable'}};
check('CGL replaces removed Property requirements', cgl, []);
check('CGL requires Business', {...cgl, cglInformation: {...cgl.cglInformation, insuredBusiness: ''}}, ['Insured’s Business']);
check('CGL requires Products', {...cgl, cglInformation: {...cgl.cglInformation, insuredProducts: ''}}, ['Insured’s Products']);
check('CGL Claims-Made requires retroactive date and ERP choice', {...cgl, cglInformation: {...cgl.cglInformation, policyForm: 'Claims-Made Form'}}, ['Retroactive Date — at least one entry', 'Extended Reporting Period applicability']);
check('CGL requires selected agreement content', {...cgl, cglInformation: {...cgl.cglInformation, specialAgreementApplies: 'applicable'}}, ['Special Agreement']);
check('CGL requires one coverage', {...cgl, coverages: []}, ['Coverages — select at least one available option']);
check('CGL Other requires wording', {...cgl, coverages: ['Other']}, ['Coverages — Other']);
check('CGL accepts Other alone and optional blank SIR', {...cgl, coverages: ['Other'], coveragesOther: 'Extra liability', selfInsuredRetention: ''}, []);
check('CGL requires permitted Type', {...cgl, typePrefix: 'Property'}, ['Type — select Products Liability or Commercial General Liability']);
check('CGL uses Limit of Indemnity label', {...cgl, limitOfLiability: null}, ['Limit of Indemnity']);
assert(Array.from(context.collectPayloadAnnounceIssues({...base,...cgl,reinsuranceStructure:'XOL',cglXol:context.emptyCglXol()})).some(x=>x.includes('Underlying Limits must be greater')));
console.log('PASS CGL XOL requires structured Underlying Limits');
check('CGL hidden valuation Other does not block readiness', {...cgl, basisOfValuation: 'Other', basisOfValuationOther: '', indemnityPeriod: 'Legacy period', notices: ''}, []);
check('Property valuation Other still requires wording', {basisOfValuation: 'Other', basisOfValuationOther: ''}, ['Basis of Valuation — Other']);
const allianz = 'Allianz Global Corporate & Specialty SE, Hong Kong Branch (Facility)';
check('Allianz Property combination is ready', {constructionSelections:['A2 Class'],classOfBusiness: 'Property', originalInsuredCn:'QA CN', reinsuredRetention:'As original', typePrefix:'Fire', reinsurers: [{...base.reinsurers[0], name: allianz}]}, []);
check('Allianz outside Property or Electronic Equipment blocks readiness', {classOfBusiness: 'CGL', reinsurers: [{...base.reinsurers[0], name: allianz}]}, ['Reinsurer 1: Allianz Facility is available only for Property or Electronic Equipment.']);
check('ordinary Allianz outside Property is unchanged', {reinsurers: [{...base.reinsurers[0], name: allianz.replace(' (Facility)', '')}]}, []);
check('CGL USD precision blocks formal readiness', {...cgl, originalPremium: 1000.001}, ['100% Premium must have at most two decimal places for USD.']);
check('CGL TWD precision blocks formal readiness', {...cgl, currency: 'TWD', originalPremium: 1000.5}, ['100% Premium must be a whole number for TWD; decimals are not allowed.']);
// Property QS currency is limited to TWD or USD (2026-11-11); other classes keep their currencies.
const pqcMsg = 'Property QS Currency must be TWD or USD.';
const pqcIssues = changes => Array.from(context.collectPayloadAnnounceIssues({...base, classOfBusiness: 'Property', ...changes}));
for (const currency of ['TWD', 'USD']) { assert(!pqcIssues({currency}).includes(pqcMsg), 'Property QS accepts ' + currency); count++; console.log('PASS Property QS accepts ' + currency); }
for (const currency of ['EUR', 'JPY', 'GBP', 'HKD', 'MYR', '']) { assert(pqcIssues({currency}).includes(pqcMsg), 'Property QS refuses ' + (currency || 'blank')); count++; console.log('PASS Property QS refuses ' + (currency || 'blank')); }
assert(pqcIssues({currency: 'EUR', parentTwRef: 'TW-1'}).includes(pqcMsg), 'Property QS endorsement refuses EUR'); count++; console.log('PASS Property QS endorsement refuses EUR');
assert(!Array.from(context.collectPayloadAnnounceIssues({...base, currency: 'EUR'})).includes(pqcMsg), 'other classes keep EUR'); count++; console.log('PASS other classes keep EUR');
const equipmentIssues = equipmentCoverage => Array.from(context.collectPayloadAnnounceIssues({
  ...base, classOfBusiness: 'Electronic Equipment', equipmentCoverage,
})).filter(label => label.startsWith('Coverage '));
assert.deepStrictEqual(equipmentIssues([]), ['Coverage & Sum Insured']);
assert.deepStrictEqual(equipmentIssues([
  {name: 'Subject', amount: 100},
  {name: 'Media', notCovered: true, amount: null},
  {name: 'Expenses', notCovered: false, amount: 0},
  {name: 'Interruption', notCovered: false, amount: 10},
  {name: '', notCovered: false, amount: 0}, // Historical extra row is retained but does not block approval.
]), ['Coverage 3 amount must be greater than 0']);
count += 2;
console.log('PASS Electronic Equipment Announce validates the four active rows and preserves historical extras');
console.log(`${count}/${count} total readiness checks passed`);

require('./check_draft_autosave.cjs');
assert(context.draftFormatIssues({parentTwRef:'ROOT',originalPremium:-100,reinsurers:[{premium:-80}]}).every(i=>!i.field.endsWith('premium') && i.field!=='originalPremium'), 'Endorsement negative premium is valid raw input');
assert(context.draftFormatIssues({originalPremium:-100,reinsurers:[{premium:-80}]}).filter(i=>i.field.endsWith('premium') || i.field==='originalPremium').length===2, 'Original premiums retain their non-negative constraint');
require('./check_endorsement_rules.cjs');

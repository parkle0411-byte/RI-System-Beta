import { emptyCglInformation } from './cglInformation'
// 移植自 Alpha public/app.js 第 1–158 行（常數與共用小工具），內容逐項相同；只改成 ES module 的 export。
export const FIXED_TEXT = {
  interest: "The Reinsured's Insurance Interest in the Real and Personal Property of the Insured including Property whilst in their Care, Custody or Control.",
  reinsuredRetention: "Advice of Reinsured's retention waived.",
  standardNone: 'None - other than as may exist in this document or in the wording that forms part of this contract.'
};

export const STRUCTURE_SUFFIX = {
  QS: 'Facultative Reinsurance',
  XOL: 'Excess of Loss Facultative Reinsurance',
  OVERSEA: 'Oversea Business'
};

export const STRUCTURE_LABEL = { QS: 'Quota Share', XOL: 'Excess of Loss', OVERSEA: 'Oversea Business', FACILITY: 'Facility' };
export const UNIVERSAL_CLAUSES = [
  // VM 與 Alpha 不同（2026-09-29）：標題含代碼，文件上印出「LMA3333 …」
  { code: 'LMA3333', title: 'LMA3333 Reinsurers Liability Clause' },
  { code: 'INTERMEDIARY', title: 'Intermediary Clause (TW Insurance Brokers Ltd.)' }
];
export { FX_CURRENCIES, ALL_CURRENCIES } from './currencies'   // 2026-11-18: 15 currencies (currencies.js)
export const PERSONNEL_DEPARTMENTS = [
  { value: 'board_of_directors', label: 'Board of Directors' },
  { value: 'reinsurance', label: 'Reinsurance Dept.' },
  { value: 'finance', label: 'Finance Dept.' },
  { value: 'admin', label: 'Admin Dept.' },
  { value: 'business_1', label: 'Business Dept. 1' },
  { value: 'business_2', label: 'Business Dept. 2' },
  { value: 'special_risk', label: 'Special Risk Dept.' },
  { value: 'business_development', label: 'Business Development Dept.' }
];
export const PERSONNEL_ROLES = [
  { value: 'legacy_supervisor', label: 'Read-only Supervisor' },
  { value: 'president', label: 'President' },
  { value: 'general_manager', label: 'General Manager' },
  { value: 'sales', label: 'Reinsurance Staff' },
  { value: 'accounting_manager', label: 'Finance Manager' },
  { value: 'accounting', label: 'Finance Staff' },
  { value: 'admin', label: 'System Administrator' },
  { value: 'viewer', label: 'Case Viewer' }
];
export const PERSONNEL_DEPARTMENT_ORDER = PERSONNEL_DEPARTMENTS.map((item) => item.value);
export const PERSONNEL_ROLE_ORDER = PERSONNEL_ROLES.map((item) => item.value);
export const DEFAULT_ROLE_BY_DEPARTMENT = {
  board_of_directors: 'president',
  business_1: 'viewer', business_2: 'viewer', special_risk: 'viewer',
  business_development: 'viewer', reinsurance: 'sales',
  finance: 'accounting', admin: 'admin'
};
export function defaultSplitEligibility(department, roleCode) {
  return department !== 'finance' && department !== 'admin' && department !== 'board_of_directors'
    && !(department === 'reinsurance' && roleCode === 'general_manager');
}

const navSvg = (body) => "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23AF2D41' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>";
export const NAV_ICONS = {
  dashboard: navSvg("<path d='M3 16a9 9 0 0 1 18 0'/><path d='M12 16l4.5-5'/><circle cx='12' cy='16' r='1.5'/><path d='M3 20h18'/>"),
  cases: navSvg("<path d='M9 6h11M9 12h11M9 18h11'/><circle cx='4.5' cy='6' r='1'/><circle cx='4.5' cy='12' r='1'/><circle cx='4.5' cy='18' r='1'/>"),
  legacy: navSvg("<rect x='3' y='4' width='18' height='5' rx='1'/><path d='M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9'/><path d='M10 13h4'/>"),
  mdm: navSvg("<ellipse cx='12' cy='5' rx='8' ry='3'/><path d='M20 5v14c0 1.66-3.58 3-8 3s-8-1.34-8-3V5'/><path d='M20 12c0 1.66-3.58 3-8 3s-8-1.34-8-3'/>"),
  personnel: navSvg("<rect x='2' y='4' width='20' height='16' rx='2'/><circle cx='9' cy='11' r='2.5'/><path d='M5.5 17a3.5 3.5 0 0 1 7 0'/><path d='M15 10h4M15 14h3'/>"),
  production: navSvg("<path d='M3 3v18h18'/><path d='M7 15l4-4 3 3 6-6'/><path d='M16 8h4v4'/>"),
  accounting: navSvg("<rect x='5' y='2' width='14' height='20' rx='2'/><rect x='8' y='5' width='8' height='4' rx='.5'/><path d='M8.5 13h.01M12 13h.01M15.5 13h.01M8.5 17h.01M12 17h.01M15.5 17h.01'/>"),
  fxrates: navSvg("<path d='M17 2l4 4-4 4'/><path d='M3 11V9a4 4 0 0 1 4-4h14'/><path d='M7 22l-4-4 4-4'/><path d='M21 13v2a4 4 0 0 1-4 4H3'/>"),
  recycle: navSvg("<path d='M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15'/><path d='M9.5 13.5L12 11l2.5 2.5M12 11v6'/>"),
  reference: navSvg("<path d='M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5z'/><path d='M4 19.5A2.5 2.5 0 0 1 6.5 17H20'/><path d='M9 7h7'/>"),
  reconciliation: navSvg("<path d='M4 12l5 5L20 6'/><path d='M4 4h10M4 20h16'/>"),
  audit: navSvg("<path d='M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z'/><path d='M8.5 12l2.5 2.5 4.5-5'/>")
};

export function normalizeClauseCode(value) { return String(value || '').trim().toUpperCase().replace(/\s+/g, '_').slice(0, 80); }
export function normalizeClauseList(value) {
  const seen = new Set();
  return (Array.isArray(value) ? value : [])
    .map((row) => ({ code: normalizeClauseCode(row?.code), title: String(row?.title || '').trim().slice(0, 300) }))
    .filter((row) => row.code && row.title && !seen.has(row.code) && seen.add(row.code));
}
export function compareClauses(a, b) {
  const codeA = normalizeClauseCode(a?.code);
  const codeB = normalizeClauseCode(b?.code);
  // Alpha #17：先 universal，再 LMA、NMA、LPO，其餘依字母（與 lib/case-draft.js 的順序相同）
  const rank = (code) => code === 'LMA3333' ? 0 : code === 'INTERMEDIARY' ? 1 : code.startsWith('LMA') ? 2 : code.startsWith('NMA') ? 3 : code.startsWith('LPO') ? 4 : 5;
  return rank(codeA) - rank(codeB) || codeA.localeCompare(codeB, 'en', { numeric: true, sensitivity: 'base' });
}
export const RATING_AGENCIES = Object.freeze(['S&P Global', 'A.M. Best', "Moody's", 'Fitch']);
function normalizeRatingAgency(value) {
  const agency = String(value || '').trim().slice(0, 120);
  return agency === 'AM Best' ? 'A.M. Best' : agency === 'Fitch Ratings' ? 'Fitch' : agency;
}
export function normalizeRatingList(value) {
  return (Array.isArray(value) ? value : []).map((row) => ({
    agency: normalizeRatingAgency(row?.agency),
    grade: String(row?.grade || '').trim().slice(0, 80),
    outlook: String(row?.outlook || '').trim().slice(0, 80),
    ratingType: 'Financial Strength',
    asOfDate: String(row?.asOfDate || '').trim().slice(0, 40),
    legalEntity: String(row?.legalEntity || '').trim().slice(0, 240),
    sourceUrl: String(row?.sourceUrl || '').trim().slice(0, 1000),
    checkedAt: String(row?.checkedAt || '').trim().slice(0, 80),
    status: String(row?.status || '').trim().slice(0, 80)
  })).filter((row) => row.agency && row.grade).slice(0, 50);
}

export function clientKey() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

export function currentMonth() {
  return new Date().toISOString().slice(0, 7);
}

export function emptyDraft() {
  return {
    placingRulesVersion: 'placing-qs-20261028-v1', coReinsuranceWarranty: '',
    conveyance: '', voyage: '', attachmentTermination: '', geographicalScope: '', storage: '', stpPremiumRate: '', stpWebsite: '', stpTurnoverMode: 'combined', stpTurnover: [{ company: '', currency: '', amount: null }], stpHubs: [{ name: '', address: '', currency: '', amount: null }],
    propertyOriginalRules: 'property-original-v1',
    ownerPersonnelId: null, ownerPersonnelName: '', parentTwRef: '', endorsementSeq: null, manualTwRef: '',
    renewedFromTwRef: '', endoEffectiveDate: '', endoTypes: [], endoText: '',
    type: '', typePrefix: '', originalInsured: '', originalInsuredCn: '', reinsured: '',
    situations: [{ clientKey: clientKey(), address: '', postcode: '' }],
    classOfBusiness: '', classCode: '', reinsuranceStructure: '', policyFrom: '', policyFromTime: '12:00', policyTo: '', policyToTime: '12:00', currency: '',
    originalPremium: null, riCommPct: null, taxPct: null, paymentTermsDays: null,
    installmentEnabled: false, performanceMonth: '', performanceInstallments: [], paymentScheduleReviewRequired: false, paymentEntries: [],
    splitEnabled: false,
    splitParties: [
      { clientKey: clientKey(), personnelId: null, name: '', pct: null },
      { clientKey: clientKey(), personnelId: null, name: '', pct: null }
    ],
    reinsurers: [{ clientKey: clientKey(), name: '', sharePct: null, premium: null, riCommPct: null, taxPct: null, paymentTermsDays: null, foreignBroker: '', settlementRef: '' }],
    sumInsured: [{ clientKey: clientKey(), category: '', amount: null, locationIndex: 0 }],
    equipmentCoverage: [{ name: '', amount: null, notCovered: false }],
    lossAdvisedDate: '', lossRecordYears: null, lossRecord: [], lossRecordText: '',
    clauses: UNIVERSAL_CLAUSES.map((row) => row.code),
    clauseDetails: UNIVERSAL_CLAUSES.map((row) => ({ ...row })),
    autoClauses: [], manualClauses: [],
    status: 'draft',
    interest: FIXED_TEXT.interest,
    coverages: [], coveragesOther: '', coveragesOtherItems: [], selfInsuredRetention: '',
    limitOfLiability: null,
    propertyXolExcess: null,
    propertyXolRules: '',
    aggregateLimit: null,
    underlyingLimits: '',
    subLimits: '',
    deductibles: '',
    reinsuredRetention: FIXED_TEXT.reinsuredRetention,
    reinstatementProvisions: '',
    indemnityPeriod: '',
    originalExclusions: '',
    basisOfValuation: '',
    basisOfValuationOther: '',
    originalConditions: '',
    expressWarranties: FIXED_TEXT.standardNone,
    conditionsPrecedent: FIXED_TEXT.standardNone,
    subjectivities: FIXED_TEXT.standardNone,
    occupation: '', construction: '', constructionSelections: [], constructionLegacyText: '', constructionLegacyConfirmed: false, lossPayee: '', notices: '', specialAgreement: '',
    cglInformation: { ...emptyCglInformation(), insuredBusinessSelections: [], insuredBusinessOther: '' },
    ae: '', aePersonnelId: null, newOrRenew: '', exchRate: null, remark: '', postedAt: '',
    confirmedProductionKeys: [], productionExclusions: {}, endorsements: [], transactions: [], claims: [],
    statementNo: '', reversalCycle: 0, pendingReversalOffset: false, accountingNotifications: []
  };
}

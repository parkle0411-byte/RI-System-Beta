import JSZip from 'jszip'
import { displayTwRef } from '../alpha/manualTwRef'
import { paymentDirection, transactionParty } from '../alpha/transactionParty'
import { cashTotals, isDerivedBrokerage } from './accountingCash'
import { rowTitle } from './accountingList'

const COMPANY_NAME = 'TW Insurance Brokers Ltd.'
const MIME_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
const MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const REL_PACKAGE_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
const XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
const STYLE = { header: 1, date: 2, whole: 3, decimal: 4 }

const RECEIPT_PAYMENT_AMOUNT = 'Receipt / Payment Amount'
const columns = [
  ['Transaction', 30],
  ['TW Ref', 24],
  ['SoA', 24],
  ['Transaction Date', 20],
  ['Insured (EN)', 34],
  ['Insured (CN)', 28],
  ['Party', 30],
  ['Direction', 40],
  ['Currency', 12],
  ['Original Amount', 20],
  ['Total Received / Paid', 24],
  ['Outstanding', 20],
]

function excelDate(isoDate) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate || '')) return null
  const date = new Date(isoDate + 'T00:00:00Z')
  if (!Number.isFinite(+date) || date.toISOString().slice(0, 10) !== isoDate) return null
  return { value: (+date - Date.UTC(1899, 11, 30)) / 86400000, style: STYLE.date }
}

function dueDate(row) {
  if (row.swissFacility && !row.swissCgl) {
    const projected = row.projectedDueDate ||
      row.schedules?.find(item => item.swissFacility && !item.swissCgl && item.projectedDueDate)?.projectedDueDate
    if (projected) return projected
  }
  return row.contractDueDate || row.schedules?.find(item => item.contractDueDate)?.contractDueDate || ''
}

function moneyCell(value, currency) {
  if (value == null || value === '' || !Number.isFinite(Number(value))) return null
  const amount = Math.abs(Number(value))
  return { value: amount, style: currency === 'TWD' && Number.isInteger(amount) ? STYLE.whole : STYLE.decimal }
}

function rowCells({ row, cashAmount }, includePayment) {
  const currency = String(row.currency || '').toUpperCase()
  const party = transactionParty(row)
  const payer = paymentDirection(row) === 'Payable' ? COMPANY_NAME : party
  const soa = isDerivedBrokerage(row) || String(row.legType || '').startsWith('Leg 3') ? '' : row.reconciliationRef
  const amounts = [
    moneyCell(row.amount, currency),
    moneyCell(row.cashPaid ?? row.paid, currency),
    moneyCell(row.outstanding, currency),
  ]
  if (includePayment) amounts.push(moneyCell(cashAmount, currency))
  return [
    rowTitle(row), displayTwRef(row, ''), soa, excelDate(row.accountDisplayDate),
    row.originalInsured, row.originalInsuredCn, party, 'Payable by ' + payer,
    currency, ...amounts, excelDate(dueDate(row)),
  ]
}

function xml(value) {
  return String(value)
    // Excel's XML rejects control characters even in string cells.
    .replace(/[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/gu, '')
    .replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[char])
}

function worksheet(columns, detail, totals) {
  const columnName = index => String.fromCharCode(65 + index)
  const header = labels => labels.map(value => ({ value, style: STYLE.header }))
  const rows = [
    header(columns.map(([name]) => name)),
    ...detail,
    [],
    header(['Currency', totals.receivableLabel, totals.payableLabel]),
    ...totals.rows.map(({ currency, receivable, payable }) => [
      currency, moneyCell(receivable, currency), moneyCell(payable, currency),
    ]),
  ]
  const data = rows.map((row, index) => {
    const cells = row.map((cell, col) => {
      if (cell == null || cell === '') return ''
      const { value, style } = typeof cell === 'object' ? cell : { value: cell }
      const ref = columnName(col) + (index + 1)
      const styleAttr = style ? ` s="${style}"` : ''
      if (typeof value === 'number') return `<c r="${ref}"${styleAttr}><v>${value}</v></c>`
      return `<c r="${ref}"${styleAttr} t="inlineStr"><is><t xml:space="preserve">${xml(value)}</t></is></c>`
    }).join('')
    return `<row r="${index + 1}">${cells}</row>`
  }).join('')
  const widths = columns.map(([, width], index) =>
    `<col min="${index + 1}" max="${index + 1}" width="${width}" customWidth="1"/>`).join('')
  const filterRange = detail.length ? `<autoFilter ref="A1:${columnName(columns.length - 1)}${detail.length + 1}"/>` : ''
  return `<worksheet xmlns="${MAIN_NS}">
    <sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>
    <cols>${widths}</cols><sheetData>${data}</sheetData>${filterRange}
  </worksheet>`
}

const styles = `<styleSheet xmlns="${MAIN_NS}">
  <numFmts count="3">
    <numFmt numFmtId="164" formatCode="yyyy-mm-dd"/>
    <numFmt numFmtId="165" formatCode="#,##0"/>
    <numFmt numFmtId="166" formatCode="#,##0.00"/>
  </numFmts>
  <fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
  <borders count="1"><border/></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
  </cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>`

export function reconciliationWorkbook(transactions, { includePayment = false } = {}) {
  const detailColumns = [...columns]
  if (includePayment) detailColumns.push([RECEIPT_PAYMENT_AMOUNT, 28])
  detailColumns.push(['Due Date', 16])
  const subtotalInputs = transactions.map(({ row, cashAmount }) => ({
    row: { currency: row.currency, paymentDirection: paymentDirection(row) === 'Payable' ? 'payable' : 'receivable' },
    cashAmount: includePayment ? cashAmount : Math.abs(row.outstanding),
  }))
  const totals = {
    receivableLabel: includePayment ? 'Receipt total' : 'Receivable Outstanding',
    payableLabel: includePayment ? 'Payment total' : 'Payable Outstanding',
    rows: cashTotals(subtotalInputs),
  }

  const zip = new JSZip()
  const add = (file, content) => zip.file(file, XML_HEADER + content)
  add('[Content_Types].xml', `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
    <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
    <Default Extension="xml" ContentType="application/xml"/>
    <Override PartName="/xl/workbook.xml" ContentType="${MIME_TYPE.replace('.sheet', '.sheet.main+xml')}"/>
    <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
    <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
  </Types>`)
  add('_rels/.rels', `<Relationships xmlns="${REL_PACKAGE_NS}">
    <Relationship Id="rId1" Type="${REL_NS}/officeDocument" Target="xl/workbook.xml"/>
  </Relationships>`)
  add('xl/workbook.xml', `<workbook xmlns="${MAIN_NS}" xmlns:r="${REL_NS}">
    <sheets><sheet name="Reconciliation" sheetId="1" r:id="rId1"/></sheets>
  </workbook>`)
  add('xl/_rels/workbook.xml.rels', `<Relationships xmlns="${REL_PACKAGE_NS}">
    <Relationship Id="rId1" Type="${REL_NS}/worksheet" Target="worksheets/sheet1.xml"/>
    <Relationship Id="rId2" Type="${REL_NS}/styles" Target="styles.xml"/>
  </Relationships>`)
  add('xl/styles.xml', styles)
  add('xl/worksheets/sheet1.xml', worksheet(detailColumns, transactions.map(entry => rowCells(entry, includePayment)), totals))
  return zip.generateAsync({ type: 'blob', mimeType: MIME_TYPE, compression: 'DEFLATE' })
}

export async function downloadReconciliationExcel(transactions, filename, options) {
  const file = await reconciliationWorkbook(transactions, options)
  const url = URL.createObjectURL(file)
  const link = Object.assign(document.createElement('a'), { href: url, download: filename })
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1500)
}

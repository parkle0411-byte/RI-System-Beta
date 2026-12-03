// 危險操作先說明影響（2026-12-03，項目 7）：確認視窗列出「會影響幾筆、哪些幣別各多少」。
import { ElMessageBox } from 'element-plus'
import { formatAmount } from '../alpha/format'

// items：要被影響的列；currency／amount：怎麼從一列取幣別與金額（取絕對值加總）
export function summarizeImpact(items, { currency = (r) => r.currency, amount = (r) => r.amount } = {}) {
  const byCurrency = new Map()
  for (const item of items) {
    const code = String(currency(item) || '').toUpperCase() || '—'
    const entry = byCurrency.get(code) || { currency: code, count: 0, total: 0 }
    entry.count += 1
    entry.total += Math.abs(Number(amount(item)) || 0)
    byCurrency.set(code, entry)
  }
  return { count: items.length, byCurrency: [...byCurrency.values()].sort((a, b) => a.currency.localeCompare(b.currency)) }
}

export function impactLines(summary) {
  return [`${summary.count} transaction${summary.count === 1 ? '' : 's'} affected:`, ...summary.byCurrency.map((c) => `• ${c.currency}: ${c.count} transaction${c.count === 1 ? '' : 's'}, ${formatAmount(c.total)}`)]
}

// 回傳 true＝使用者確認；false＝取消
export async function confirmImpact({ title, lead, items, confirmText = 'Confirm', type = 'warning', ...pick }) {
  const lines = impactLines(summarizeImpact(items, pick))
  try {
    await ElMessageBox.confirm(`${lead ? lead + '\n\n' : ''}${lines.join('\n')}`, title, { confirmButtonText: confirmText, cancelButtonText: 'Cancel', type, customClass: 'ri-impact-box' })
    return true
  } catch { return false }
}

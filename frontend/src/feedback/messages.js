// 統一提示訊息（2026-12-03，項目 2）：不改各頁的 ElMessage 呼叫，改在這裡統一處理。
//  - 只有「HTTP 500」「Failed to fetch」這類看不懂的訊息，才換成「發生什麼＋下一步」；後端寫好的說明原樣保留。
//  - 錯誤提示停留較久並可關閉；同樣的訊息連續出現只顯示一則（grouping）。
//  - 網路中斷／恢復時各提示一次。
import { ElMessage } from 'element-plus'

export function friendlyHttp(status) {
  const code = Number(status)
  if (code === 0) return 'Could not reach the server. Check your network connection, then try again.'
  if (code === 401) return 'Your session has ended. Sign in again to continue.'
  if (code === 403) return 'You do not have permission to do this. Ask the System Administrator if you need access.'
  if (code === 404) return 'This record could not be found. It may have been removed. Refresh the page and try again.'
  if (code === 409) return 'Someone else changed this record. Reload the latest version, then make your change again.'
  if (code === 413) return 'The file is too large to upload.'
  if (code === 429) return 'Too many attempts. Wait a moment, then try again.'
  if (code >= 500) return 'The system hit a problem and could not finish. Try again in a moment. If it keeps happening, contact the System Administrator.'
  return `The request could not be completed (HTTP ${code}). Refresh the page and try again.`
}

const GENERIC_HTTP = /^HTTP (\d{3})$/
const NETWORK = /^(Failed to fetch|NetworkError.*|Load failed|network error)$/i

export function friendlyText(message) {
  if (typeof message !== 'string') return message
  const text = message.trim()
  const hit = GENERIC_HTTP.exec(text)
  if (hit) return friendlyHttp(hit[1])
  if (NETWORK.test(text)) return friendlyHttp(0)
  return message
}

export function installMessageDefaults() {
  for (const type of ['error', 'warning', 'success', 'info']) {
    const original = ElMessage[type]
    if (typeof original !== 'function' || original._riWrapped) continue
    const wrapped = (options) => {
      const o = typeof options === 'string' ? { message: options } : { ...(options || {}) }
      if (typeof o.message === 'string') o.message = friendlyText(o.message)
      o.grouping = true
      if (type === 'error') { o.showClose = true; if (o.duration === undefined) o.duration = 7000 }
      return original(o)
    }
    wrapped._riWrapped = true
    ElMessage[type] = wrapped
  }
  let offline = null
  window.addEventListener('offline', () => { offline?.close?.(); offline = ElMessage.error({ message: 'You are offline. Changes cannot be saved until the connection is back.', duration: 0 }) })
  window.addEventListener('online', () => { offline?.close?.(); offline = null; ElMessage.success('Back online.') })
}

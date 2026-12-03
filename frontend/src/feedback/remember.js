// 記住篩選與排序（2026-12-03，項目 14）：只存在本人這個瀏覽器、以登入者代號區分（同一台電腦換人登入不會看到對方的）。
// 不經過伺服器，其他使用者完全不受影響。
import { watch } from 'vue'
import { auth } from '../auth'

function storageKey(name) { return auth.principal ? `ri-ui:${auth.principal.id}:${name}` : '' }
function read(name) {
  const key = storageKey(name)
  if (!key) return null
  try { return JSON.parse(localStorage.getItem(key) || 'null') } catch { return null }
}
function write(name, value) {
  const key = storageKey(name)
  if (!key) return
  try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, JSON.stringify(value)) } catch { /* 無法儲存時照常使用 */ }
}

// 把 reactive 物件 state 的 fields 欄位記起來；還原時只接受型別相同的值（結構改版後舊紀錄不會壞掉）
export function rememberFilters(name, state, fields, defaults = { ...state }) {
  const saved = read(name)
  if (saved && typeof saved === 'object') {
    for (const field of fields) {
      if (field in saved && typeof saved[field] === typeof defaults[field] && Array.isArray(saved[field]) === Array.isArray(defaults[field])) state[field] = saved[field]
    }
  }
  let timer = null
  watch(() => fields.map((f) => state[f]), () => {
    clearTimeout(timer)
    timer = setTimeout(() => write(name, Object.fromEntries(fields.map((f) => [f, state[f]]))), 200)
  }, { deep: true })
  // 徽章數字：所有篩選欄位（含不記憶的文字框）中，目前和預設值不同的項數
  const activeCount = () => Object.keys(defaults).filter((f) => JSON.stringify(state[f]) !== JSON.stringify(defaults[f])).length
  const reset = () => { for (const f of Object.keys(defaults)) state[f] = Array.isArray(defaults[f]) ? [...defaults[f]] : defaults[f]; write(name, null) }
  return { activeCount, reset }
}

export function rememberValue(name, fallback) {
  const saved = read(name)
  return saved === null || saved === undefined ? fallback : saved
}
export function saveValue(name, value) { write(name, value) }

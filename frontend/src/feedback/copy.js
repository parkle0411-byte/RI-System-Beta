// 複製提示（2026-12-03，項目 13）：v-copy="文字"。滑過該文字時旁邊出現小複製鈕，按下複製並提示「Copied」。
// 內網是 http（非安全環境），navigator.clipboard 不可用時退回 execCommand。
import { ElMessage } from 'element-plus'

export async function copyText(text) {
  const value = String(text ?? '')
  if (!value) return false
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(value); return true }
  } catch { /* 退回舊方式 */ }
  const area = document.createElement('textarea')
  area.value = value
  area.setAttribute('readonly', '')
  area.style.cssText = 'position:fixed;top:-1000px;opacity:0'
  document.body.appendChild(area)
  area.select()
  let ok = false
  try { ok = document.execCommand('copy') } catch { ok = false }
  area.remove()
  return ok
}

const ICON = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.4" d="M5.5 5.5h7v8h-7zM3.5 10.5v-8h7"/></svg>'

function build(el, binding) {
  const text = () => (typeof binding.value === 'string' || typeof binding.value === 'number' ? binding.value : el.textContent.trim())
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'ri-copy-btn'
  button.title = 'Copy'
  button.setAttribute('aria-label', 'Copy')
  button.innerHTML = ICON
  button.addEventListener('click', async (event) => {
    event.stopPropagation(); event.preventDefault()
    const value = String(text())
    if (await copyText(value)) { ElMessage.success({ message: `Copied: ${value}`, duration: 1500 }); button.classList.add('done'); setTimeout(() => button.classList.remove('done'), 900) }
    else ElMessage.error('Could not copy. Select the text and press Ctrl+C.')
  })
  return button
}

export const vCopy = {
  mounted(el, binding) {
    el.classList.add('ri-copy-host')
    el._riCopy = build(el, binding)
    el.after(el._riCopy)
  },
  updated(el, binding) {
    if (el._riCopy && !el._riCopy.isConnected) el.after(el._riCopy)
    el._riCopy?.setAttribute('data-value', String(binding.value ?? ''))
  },
  unmounted(el) { el._riCopy?.remove() },
}

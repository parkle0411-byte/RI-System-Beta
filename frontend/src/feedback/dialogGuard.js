// 未儲存離開提醒（2026-12-03，項目 5）：視窗（el-dialog）裡的欄位改過但還沒存，
// 按右上角 × 關閉前，先問「放棄修改？」。重新整理或關閉分頁時，瀏覽器也會提醒。
// 不攔 Esc 與點視窗外：各視窗原本是否因它們關閉由 Element Plus 與各頁決定（很多測試與操作用 Esc 收下拉選單），不改變。不處理：密碼欄、標了 data-no-dirty 的欄位、沒有 × 的視窗（強制改密碼等）；案件頁自己的草稿離開提醒維持不變。
import { ElMessageBox } from 'element-plus'

const DIRTY = 'riDirty'

function dialogOf(node) { return node?.closest?.('.el-dialog') || null }
function openDialogs() { return [...document.querySelectorAll('.el-overlay-dialog .el-dialog')].filter((d) => d.offsetParent !== null || d.getClientRects().length) }
function closeButton(dialog) { return dialog?.querySelector('.el-dialog__headerbtn') || null }

async function confirmDiscard() {
  try {
    await ElMessageBox.confirm('You have changes that are not saved. Close this window and discard them?', 'Discard changes?', { confirmButtonText: 'Discard', cancelButtonText: 'Keep editing', type: 'warning' })
    return true
  } catch { return false }
}

async function interceptClose(event, dialog) {
  if (!dialog || dialog.dataset[DIRTY] !== '1' || dialog.dataset.riAllow === '1') return
  const button = closeButton(dialog)
  if (!button) return
  event.stopImmediatePropagation()
  event.preventDefault()
  if (document.querySelector('.el-message-box')) return
  if (await confirmDiscard()) {
    dialog.dataset.riAllow = '1'
    delete dialog.dataset[DIRTY]
    button.click()
    setTimeout(() => { delete dialog.dataset.riAllow }, 300)
  }
}

export function installDialogGuard() {
  const onEdit = (event) => {
    if (!event.isTrusted) return
    const target = event.target
    if (!(target instanceof Element) || target.closest('[data-no-dirty]') || target.type === 'password') return
    const dialog = dialogOf(target)
    if (dialog && !dialog.closest('.el-message-box')) dialog.dataset[DIRTY] = '1'
  }
  document.addEventListener('input', onEdit, true)
  document.addEventListener('change', onEdit, true)

  // 視窗隱藏後（v-show 保留 DOM 的情況）清掉旗標，下次打開從乾淨狀態開始
  new MutationObserver((records) => {
    for (const record of records) {
      const overlay = record.target
      if (overlay instanceof HTMLElement && overlay.classList.contains('el-overlay') && overlay.style.display === 'none') {
        overlay.querySelectorAll('.el-dialog').forEach((d) => { delete d.dataset[DIRTY] })
      }
    }
  }).observe(document.body, { attributes: true, attributeFilter: ['style'], subtree: true })

  document.addEventListener('click', (event) => {
    const button = event.target instanceof Element ? event.target.closest('.el-dialog__headerbtn') : null
    if (button) interceptClose(event, dialogOf(button))
  }, true)
  window.addEventListener('beforeunload', (event) => {
    if (openDialogs().some((d) => d.dataset[DIRTY] === '1')) { event.preventDefault(); event.returnValue = '' }
  })
}

// 儲存成功後呼叫：把目前打開的視窗標為已存（視窗接著通常會被頁面關掉）
export function markDialogsSaved() { openDialogs().forEach((d) => { delete d.dataset[DIRTY] }) }

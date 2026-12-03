// 送出中狀態（2026-12-03，項目 1）：點了按鈕之後，只要它觸發了寫入（POST/PUT/PATCH/DELETE），
// 在請求完成前該按鈕顯示轉圈並暫時鎖住，避免連點重複送出。全站共用，各頁不用改。
// 做法：點擊時（capture）記下按鈕；api.js 的寫入請求開始時呼叫 beginWrite() 認領最近 1.5 秒內點的按鈕，
// 請求結束（成功或失敗）時 beginWrite() 回傳的函式把它放開。沒有對應按鈕的寫入（例如自動存草稿）不受影響。
let last = null

export function installBusyGuard() {
  document.addEventListener('click', (event) => {
    const button = event.target?.closest?.('.el-button')
    if (!button) return
    if (button.classList.contains('ri-busy')) { event.stopImmediatePropagation(); event.preventDefault(); return }
    last = { button, at: performance.now() }
  }, true)
}

export function beginWrite() {
  const claimed = last && performance.now() - last.at < 1500 && last.button.isConnected ? last.button : null
  if (claimed) {
    claimed._riBusy = (claimed._riBusy || 0) + 1
    claimed.classList.add('ri-busy')
    claimed.setAttribute('aria-busy', 'true')
  }
  let ended = false
  return () => {
    if (ended) return
    ended = true
    if (!claimed) return
    claimed._riBusy -= 1
    if (claimed._riBusy <= 0) { claimed.classList.remove('ri-busy'); claimed.removeAttribute('aria-busy') }
  }
}

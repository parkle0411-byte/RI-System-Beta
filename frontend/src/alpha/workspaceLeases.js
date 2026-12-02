import { reactive } from 'vue'
import { apiFetch, setWorkspaceLeaseTokens, setWorkspaceLeaseLostHandler } from '../api'

export function newPageToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`
}

// This state belongs to one SPA page, never localStorage or shared tabs.
export function useWorkspaceLeases(can) {
  const state = reactive({ caseUid: '', caseToken: '', caseHolder: '', caseExpiresAt: 0,
    referenceToken: '', referenceHolder: '', referenceExpiresAt: 0, connectionLost: false })
  let timer = null, caseEpoch = 0, referenceEpoch = 0
  const sync = () => setWorkspaceLeaseTokens({ caseToken: state.caseToken, referenceToken: state.referenceToken })
  setWorkspaceLeaseLostHandler((scope, token) => {
    const tokenName = scope === 'case' ? 'caseToken' : 'referenceToken'
    const expiryName = scope === 'case' ? 'caseExpiresAt' : 'referenceExpiresAt'
    if (token && state[tokenName] === token) {
      state[tokenName] = ''; state[expiryName] = 0; sync()
      void readHolder(scope, state.caseUid)
    }
  })
  const operation = async (scope, action, uid, token = '', keepalive = false) => {
    const response = await apiFetch('/api/workspace-lease', { method: 'POST', keepalive,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ scope, action, caseUid: uid, token }) })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) { const error = new Error(body.message || `HTTP ${response.status}`); error.status = response.status; throw error }
    return body
  }
  async function releaseReference(keepalive = false) {
    referenceEpoch++
    const uid = state.caseUid, token = state.referenceToken
    state.referenceToken = ''; state.referenceHolder = ''; state.referenceExpiresAt = 0; sync()
    if (uid && token) await operation('reference', 'release', uid, token, keepalive).catch(() => {})
  }
  async function releaseCase(keepalive = false, preserveEpoch = false) {
    if (!preserveEpoch) caseEpoch++
    const referenceRelease = releaseReference(keepalive)
    const uid = state.caseUid, token = state.caseToken
    state.caseUid = ''; state.caseToken = ''; state.caseHolder = ''; state.caseExpiresAt = 0; sync()
    const caseRelease = uid && token ? operation('case', 'release', uid, token, keepalive).catch(() => {}) : Promise.resolve()
    await Promise.all([referenceRelease, caseRelease])
  }
  function setCase(uid, result) {
    state.caseUid = uid
    state.caseToken = result?.acquired ? result.token : ''
    state.caseHolder = result?.holder || ''
    state.caseExpiresAt = result?.expires_at ? Date.parse(result.expires_at) : 0
    sync()
  }
  async function readHolder(scope, uid) {
    try {
      const params = new URLSearchParams({ scope, caseUid: uid })
      const response = await apiFetch('/api/workspace-lease?' + params)
      if (!response.ok) return
      const body = await response.json()
      if (state.caseUid === uid) state[scope === 'case' ? 'caseHolder' : 'referenceHolder'] = body.holder || ''
    } catch { /* The page remains readable if the network is unavailable. */ }
  }
  async function enterCase(uid, adopted = null) {
    if (!uid) return false
    if (state.caseUid === uid && state.caseToken) return true
    const epoch = ++caseEpoch
    await releaseCase(false, true)
    if (epoch !== caseEpoch) return false
    if (adopted?.acquired) { setCase(uid, adopted); return true }
    state.caseUid = uid
    if (!can('cases.write')) { void readHolder('case', uid); return false }
    try {
      const result = await operation('case', 'acquire', uid)
      if (epoch !== caseEpoch) { if (result.acquired) await operation('case', 'release', uid, result.token).catch(() => {}); return false }
      setCase(uid, result); return !!result.acquired
    }
    catch (error) { state.connectionLost = true; throw error }
  }
  async function acquireCase() {
    if (!state.caseUid || !can('cases.write')) return false
    const uid = state.caseUid, epoch = caseEpoch
    const result = await operation('case', 'acquire', uid, state.caseToken)
    if (epoch !== caseEpoch) { if (result.acquired) await operation('case', 'release', uid, result.token).catch(() => {}); return false }
    setCase(uid, result)
    return !!result.acquired
  }
  async function enterReference() {
    if (!state.caseUid || !can('documents.write')) return false
    if (state.referenceToken) return true
    const uid = state.caseUid, epoch = ++referenceEpoch
    const result = await operation('reference', 'acquire', uid)
    if (epoch !== referenceEpoch || state.caseUid !== uid) {
      if (result.acquired) await operation('reference', 'release', uid, result.token).catch(() => {})
      return false
    }
    state.referenceToken = result.acquired ? result.token : ''
    state.referenceHolder = result.holder || ''
    state.referenceExpiresAt = result.expires_at ? Date.parse(result.expires_at) : 0
    sync()
    return !!result.acquired
  }
  async function tick() {
    if (!state.caseUid) return
    for (const scope of ['case', 'reference']) {
      const tokenName = scope === 'case' ? 'caseToken' : 'referenceToken'
      const expiryName = scope === 'case' ? 'caseExpiresAt' : 'referenceExpiresAt'
      const token = state[tokenName], uid = state.caseUid
      if (!token) continue
      try {
        const result = await operation(scope, 'heartbeat', uid, token)
        if (state.caseUid === uid && state[tokenName] === token) state[expiryName] = Date.parse(result.expires_at)
        state.connectionLost = false
      } catch (error) {
        state.connectionLost = true
        if (state.caseUid === uid && state[tokenName] === token && (error.status === 409 || Date.now() >= state[expiryName])) {
          state[tokenName] = ''; state[expiryName] = 0; sync()
          void readHolder(scope, uid)
        }
      }
    }
  }
  function start() { if (!timer) timer = window.setInterval(tick, 30000) }
  function stop() { if (timer) window.clearInterval(timer); timer = null; setWorkspaceLeaseLostHandler(null); void releaseCase(true) }
  return { state, enterCase, acquireCase, enterReference, releaseReference, releaseCase, start, stop }
}

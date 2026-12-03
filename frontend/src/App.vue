<script setup>
// 外框：照 Alpha public/index.html 的 app-shell（左側選單、頁首、內容區）。
// VM 專有：登入者的改密碼／登出、System Administrator 的唯讀資料檢視連結、強制改密碼對話框。
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { auth, can, changePassword, logout, continueSession } from './auth'
import { PASSWORD_RULE_TEXT, checkPassword } from './passwordRule'
import { allNavigation, navAllowed } from './router'
import { shell } from './alpha/shell'
import en from 'element-plus/es/locale/lang/en'
import { friendlyText } from './feedback/messages'

// 空表格說明（項目 9）：全站預設的「No Data」改成告訴使用者下一步；各表若有自己的 empty-text 仍以自己的為準
const locale = { ...en, el: { ...en.el, table: { ...en.el.table, emptyText: 'No records to show. If you expect data, check the filters or refresh.' } } }
// 載入失敗橫幅的 Retry：重新掛載目前頁面，等於重新載入該頁的資料
const viewKey = ref(0)
function retryView() { shell.error = ''; viewKey.value += 1 }

const router = useRouter()
const route = useRoute()
const navigation = computed(() => allNavigation.filter(navAllowed))
const activeNavId = computed(() => route.meta.nav?.id || '')

// 側欄選中底色：滑到被點的項目（2026-11-25 互動層；只是畫面回饋，導覽、權限與路由不變）。
// 量不到位置（例如導覽尚未顯示）時 indicator 為 null，仍用原本 .nav-item.active 的底色。
const navEl = ref(null)
const indicator = ref(null)
function measureIndicator() {
  const el = navEl.value?.querySelector('.nav-item.active')
  indicator.value = el ? { x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight } : null
}
watch([activeNavId, navigation, () => auth.principal], () => nextTick(measureIndicator), { flush: 'post' })
onMounted(() => {
  nextTick(measureIndicator)
  window.addEventListener('resize', measureIndicator)
  document.fonts?.ready?.then(measureIndicator)
})
onBeforeUnmount(() => window.removeEventListener('resize', measureIndicator))

function selectView(item) {
  if (route.path !== item.path) router.push(item.path)
  else shell.navClicks += 1 // 例如在案件明細時再按「Account List」：回到列表（Alpha 的 selectView）
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function doLogout() {
  await logout()
  router.replace({ name: 'login' })
}

// 管理員建立帳號／重設密碼／重新啟用帳號之後，本人必須先改密碼才能使用系統（後端也會擋，這裡只是引導）
const forced = computed(() => !!auth.principal?.mustChangePassword)
const idleContinuing = ref(false)
const idleCountdown = computed(() => {
  const seconds = auth.idleWarningSeconds || 0
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
})
async function staySignedIn() {
  idleContinuing.value = true
  try { await continueSession() } catch (error) { ElMessage.error(error.message || 'Your session could not be refreshed.') }
  finally { idleContinuing.value = false }
}
const pwdOpen = ref(false)
const pwdVisible = computed({
  get: () => pwdOpen.value || forced.value,
  set: (value) => {
    if (!forced.value) pwdOpen.value = value
  }
})
const pwdSaving = ref(false)
const pwd = reactive({ current: '', next: '', confirm: '' })

function openPassword() {
  Object.assign(pwd, { current: '', next: '', confirm: '' })
  pwdOpen.value = true
}

async function savePassword() {
  const problem = checkPassword(pwd.next)
  if (problem) {
    ElMessage.error(problem)
    return
  }
  if (pwd.next !== pwd.confirm) {
    ElMessage.error('The new passwords do not match.')
    return
  }
  pwdSaving.value = true
  try {
    await changePassword(pwd.current, pwd.next)
    ElMessage.success('Password updated')
    pwdOpen.value = false
  } catch (e) {
    ElMessage.error(e.message || 'The password could not be updated.')
  } finally {
    pwdSaving.value = false
  }
}
</script>

<template>
  <el-config-provider :locale="locale">
  <!-- 登入頁不顯示外框 -->
  <router-view v-if="!auth.principal" />

  <div v-else class="app-shell">
    <aside class="sidebar">
      <div class="brand-block">
        <div class="brand-name">Reinsurance Department System</div>
      </div>

      <nav v-if="!forced" ref="navEl" class="nav-list" :class="{ 'has-ind': indicator }" aria-label="系統導覽">
        <span v-if="indicator" class="nav-ind" aria-hidden="true" :style="{ transform: `translate(${indicator.x}px, ${indicator.y}px)`, width: indicator.w + 'px', height: indicator.h + 'px' }"></span>
        <button v-for="item in navigation" :key="item.id" type="button" class="nav-item"
          :class="{ active: activeNavId === item.id }" @click="selectView(item)">
          <img class="nav-icon" :src="item.icon" alt="" aria-hidden="true">
          <span>{{ item.label }}</span>
          <span v-if="item.phase" class="nav-phase">{{ item.phase }}</span>
        </button>
      </nav>
    </aside>

    <main class="main-area">
      <header class="page-header">
        <div>
          <div class="header-kicker">{{ shell.header.kicker }}</div>
          <h1>{{ shell.header.title }}</h1>
          <p>{{ shell.header.subtitle }}</p>
        </div>
        <div class="header-actions">
          <div style="text-align:right;margin-right:10px;"><strong style="display:block;font-size:13px;">{{ auth.principal.name }}</strong><small>{{ auth.principal.roleLabel }}</small></div>
          <!-- 各畫面自己的頁首按鈕（例如案件的 Save draft）以 Teleport 放進這裡 -->
          <div id="page-header-actions" class="header-action-group"></div>
          <el-tag v-if="shell.header.phase" class="phase-tag" effect="plain">{{ shell.header.phase }}</el-tag>
          <a v-if="can('accounts.manage') && !forced" href="/admin/" class="vm-header-link">Data viewer</a>
          <el-button v-if="!forced" class="header-secondary-button" @click="openPassword">Change password</el-button>
          <el-button class="header-secondary-button" @click="doLogout">Log out</el-button>
        </div>
      </header>

      <section class="content-area">
        <el-alert v-if="shell.error" title="Data could not be loaded" type="error" :closable="false" show-icon>
          <span class="ri-retry-row"><span>{{ friendlyText(shell.error) }}</span><el-button size="small" class="secondary-button" data-testid="retry-load" @click="retryView">Retry</el-button></span>
        </el-alert>
        <router-view v-if="!forced" :key="viewKey" />
      </section>
    </main>
  </div>

  <el-dialog
    v-model="pwdVisible"
    class="review-dialog"
    width="min(460px, 94vw)"
    :close-on-click-modal="!forced"
    :close-on-press-escape="!forced"
    :show-close="!forced"
  >
    <template #header><div class="review-heading"><span class="pending-badge">{{ forced ? 'Required before you continue' : 'Account security' }}</span><h2>{{ forced ? 'Change your password first' : 'Change password' }}</h2><p>{{ PASSWORD_RULE_TEXT }}</p></div></template>
    <el-alert
      v-if="forced"
      type="warning" show-icon :closable="false"
      title="You are using a temporary password set by the System Administrator. Set your own new password (it must differ from the temporary one) to use the system."
    />
    <el-form label-position="top" @submit.prevent="savePassword">
      <el-form-item label="Current password">
        <el-input v-model="pwd.current" type="password" show-password autocomplete="current-password" />
      </el-form-item>
      <el-form-item label="New password">
        <el-input v-model="pwd.next" type="password" show-password autocomplete="new-password" placeholder="At least 8 characters with letters and digits" />
      </el-form-item>
      <el-form-item label="Confirm new password">
        <el-input v-model="pwd.confirm" type="password" show-password autocomplete="new-password" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button v-if="forced" class="secondary-button" @click="doLogout">Log out</el-button>
      <el-button v-else class="secondary-button" @click="pwdVisible = false">Cancel</el-button>
      <el-button class="primary-button" :loading="pwdSaving" @click="savePassword">Update password</el-button>
    </template>
  </el-dialog>
  <el-dialog :model-value="auth.idleWarningSeconds !== null && !!auth.principal" title="Session expiring" width="min(480px, 94vw)" :show-close="false" :close-on-click-modal="false" :close-on-press-escape="false">
    <p>You will be signed out in <strong>{{ idleCountdown }}</strong> because of inactivity.</p>
    <p>Unsaved changes will be lost. Choose Continue using to stay signed in.</p>
    <template #footer><el-button @click="doLogout">Log out</el-button><el-button type="primary" :loading="idleContinuing" @click="staySignedIn">Continue using</el-button></template>
  </el-dialog>
  </el-config-provider>
</template>

<style>
/* VM 專有的頁首連結（Alpha 沒有）；樣式比照 header-secondary-button */
.vm-header-link { height: 36px; padding: 0 14px; display: inline-flex; align-items: center; border: 1px solid rgba(175,45,65,.26); border-radius: 8px; color: var(--brand-navy-text); font-size: 14px; font-weight: 500; text-decoration: none; }
.vm-header-link:hover { border-color: rgba(15,27,51,.18); background: var(--surface-card); }
#page-header-actions:empty { display: none; }
</style>

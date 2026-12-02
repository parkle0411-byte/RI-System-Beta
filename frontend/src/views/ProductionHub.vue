<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { can } from '../auth'
import Production from './Production.vue'
import FxRates from './FxRates.vue'

const route = useRoute()
const router = useRouter()
const production = ref(null)
const fxRates = ref(null)
const activeTab = computed(() => can('fx.read') && (route.query.tab === 'fx' || !can('production.read')) ? 'fx' : 'production')
function selectTab(tab) {
  const query = { ...route.query }
  if (tab === 'fx') query.tab = 'fx'
  else delete query.tab
  router.replace({ query, hash: route.hash })
}
function openRates(month) { fxRates.value?.openForMonth(month) }
function ratesSaved() { production.value?.refresh() }
</script>

<template>
  <div class="mdm-tabs" role="tablist" aria-label="Production and FX rates">
    <button v-if="can('production.read')" type="button" class="mdm-tab" role="tab" :aria-selected="activeTab === 'production'" :class="{ active: activeTab === 'production' }" @click="selectTab('production')">Production Report</button>
    <button v-if="can('fx.read')" type="button" class="mdm-tab" role="tab" :aria-selected="activeTab === 'fx'" :class="{ active: activeTab === 'fx' }" @click="selectTab('fx')">FX Rates</button>
  </div>
  <div v-if="can('production.read')" v-show="activeTab === 'production'"><Production ref="production" @set-monthly-rates="openRates" /></div>
  <div v-if="can('fx.read')" v-show="activeTab === 'fx'"><FxRates ref="fxRates" @saved="ratesSaved" /></div>
</template>

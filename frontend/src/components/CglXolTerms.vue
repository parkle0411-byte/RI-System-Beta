<script setup>
import { computed, watch } from 'vue'
import DraftNumber from './DraftNumber.vue'
import { formatMoneyInput, parseMoneyInput } from '../alpha/format'
import { emptyCglXol, retentionKinds } from '../alpha/cglXol'
const props = defineProps({payload:{type:Object,required:true},relaxed:{type:Boolean,default:true}})
watch(() => props.payload.cglXol, value => {
  const fallback=emptyCglXol()
  if (!value || typeof value !== 'object' || Array.isArray(value)) { props.payload.cglXol=fallback; return }
  for(const key of ['limitBasis','underlyingBasis','underlyingAmount','underlyingRetention','sublimits']) if (!(key in value)) value[key]=fallback[key]
  if (!value.retentions || typeof value.retentions !== 'object') value.retentions=fallback.retentions
  for(const kind of retentionKinds) if (!value.retentions[kind] || typeof value.retentions[kind] !== 'object') value.retentions[kind]=fallback.retentions[kind]
}, {immediate:true})
const x = computed(() => props.payload.cglXol)
const items = computed(() => (x.value?.sublimits || []).map((row,index)=>({row,index})).sort((a,b)=>(Number(b.row.amount)||0)-(Number(a.row.amount)||0)))
function choose(kind) { x.value.underlyingRetention=kind; x.value.retentions[kind].active=true }
function remove(kind) { const other=retentionKinds.find(k=>k!==kind); x.value.retentions[kind].active=false; if(x.value.underlyingRetention===kind) choose(other) }
</script>
<template>
  <template v-if="x">
    <el-form-item label="Limit of Indemnity basis" required><el-select v-model="x.limitBasis"><el-option label="any one occurrence" value="any one occurrence"/><el-option label="any one claim" value="any one claim"/></el-select><span>and in annual aggregate in excess of Underlying Policy</span></el-form-item>
    <el-form-item label="Underlying Limits" required><DraftNumber :relaxed="relaxed" v-model="x.underlyingAmount" :formatter="formatMoneyInput" :parser="parseMoneyInput" :min="0" :controls="false"/><span>{{ payload.currency }}</span></el-form-item>
    <el-form-item label="Underlying Limits basis" required><el-select v-model="x.underlyingBasis"><el-option label="any one occurrence" value="any one occurrence"/><el-option label="any one claim" value="any one claim"/></el-select><span>and in annual aggregate in excess of Underlying Policy</span><el-select :model-value="x.underlyingRetention" @update:model-value="choose"><el-option v-for="kind in retentionKinds" :key="kind" :label="kind" :value="kind"/></el-select></el-form-item>
    <div data-testid="xol-sublimits"><strong>Underlying Policy Sub-Limits</strong><div v-for="{row,index} in items" :key="index" class="form-grid cols-2" data-testid="xol-sublimit"><el-form-item label="Amount"><DraftNumber :relaxed="relaxed" v-model="row.amount" :formatter="formatMoneyInput" :parser="parseMoneyInput" :min="0" :controls="false"/></el-form-item><el-form-item label="Description"><el-input v-model="row.description" maxlength="3000"/><el-button @click="x.sublimits.splice(index,1)">Remove</el-button></el-form-item></div><el-button @click="x.sublimits.push({amount:null,description:''})">+ Add Sub-Limit</el-button></div>
    <template v-for="kind in retentionKinds" :key="kind"><div v-if="x.retentions[kind].active" :data-testid="kind === 'Deductible' ? 'xol-deductible' : 'xol-sir'"><h4>Underlying Policy {{ kind }}</h4><div class="form-grid cols-2"><el-form-item label="Amount" required><DraftNumber :relaxed="relaxed" v-model="x.retentions[kind].amount" :formatter="formatMoneyInput" :parser="parseMoneyInput" :min="0" :controls="false"/></el-form-item><el-form-item label="Description" required><el-input v-model="x.retentions[kind].description" type="textarea" :rows="2" maxlength="3000"/></el-form-item></div><el-button @click="remove(kind)">Remove</el-button></div></template>
    <el-button v-if="retentionKinds.some(k => !x.retentions[k].active)" @click="x.retentions[retentionKinds.find(k => !x.retentions[k].active)].active=true">+ Add another retention</el-button>
  </template>
</template>

<script setup>
import { computed } from 'vue'
import { retentionKinds } from '../alpha/cglXol'
const props=defineProps({payload:{type:Object,required:true}})
const x=computed(()=>props.payload.cglXol || {})
const money=value=>`${props.payload.currency || ''}${Number(value || 0).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}`
const subs=computed(()=>[...(x.value.sublimits || [])].sort((a,b)=>Number(b.amount||0)-Number(a.amount||0)))
</script>
<template><dl class="review-grid review-grid-single">
  <div><dt>Limit of Indemnity</dt><dd>{{ money(payload.limitOfLiability) }} {{ x.limitBasis }} and in annual aggregate in excess of Underlying Policy</dd></div>
  <div><dt>Underlying Limits</dt><dd>{{ money(x.underlyingAmount) }} {{ x.underlyingBasis }} and in annual aggregate in excess of Underlying Policy {{ x.underlyingRetention }}</dd></div>
  <div v-if="subs.length"><dt>Underlying Policy Sub-Limits</dt><dd><div v-for="(row,index) in subs" :key="index">{{ money(row.amount) }} {{ row.description }}</div></dd></div>
  <template v-for="kind in retentionKinds" :key="kind"><div v-if="x.retentions?.[kind]?.active"><dt>Underlying Policy {{ kind }}</dt><dd style="white-space:pre-wrap">{{ money(x.retentions[kind].amount) }} {{ x.retentions[kind].description }}</dd></div></template>
</dl></template>

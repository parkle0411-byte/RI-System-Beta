<script setup>
import CaseFormSection from './CaseFormSection.vue'
defineProps({ combined: Boolean, hideSpecialAgreement: Boolean, stp: Boolean, equipment: Boolean })
const sections = [
  { name: 'occupation', title: 'Occupation & Construction' },
  { name: 'sumInsured', title: 'Breakdown of Sum Insured', required: true },
  { name: 'loss', title: 'Loss Record' },
  { name: 'specialAgreement', title: 'Special Agreement' },
]
</script>

<template>
  <CaseFormSection v-if="combined" name="information" title="Information" data-testid="property-information">
    <section v-for="section in sections.filter(s => (!hideSpecialAgreement || s.name !== 'specialAgreement') && (!stp || s.name === 'loss'))" :key="section.name" class="information-section" :data-section="section.name">
      <h3>{{ equipment && section.name === 'occupation' ? 'Subject Matter Insured' : equipment && section.name === 'sumInsured' ? 'Coverage & Sum Insured' : section.title }}<span v-if="section.required" class="required-star" aria-label="required"> *</span></h3>
      <slot :name="section.name" />
    </section>
  </CaseFormSection>
  <template v-else>
    <CaseFormSection v-for="section in sections.filter(s => (!hideSpecialAgreement || s.name !== 'specialAgreement') && (!stp || s.name === 'loss'))" :key="section.name" :name="section.name" :title="section.title" :required="section.required">
      <slot :name="section.name" />
    </CaseFormSection>
  </template>
</template>

<style scoped>
.information-section + .information-section { margin-top: 24px; }
.information-section > h3 { margin: 0 0 16px; }
</style>

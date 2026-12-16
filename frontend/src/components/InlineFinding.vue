<script setup lang="ts">
import type { Finding } from '@/types'
import SeverityBadge from './SeverityBadge.vue'

defineProps<{ finding: Finding }>()
defineEmits<{ apply: [value: string] }>()
</script>

<template>
  <div class="finding" :class="finding.severity.toLowerCase().replace('_', '-')" role="status" aria-live="polite">
    <div class="finding-head"><SeverityBadge :severity="finding.severity" /><span>{{ finding.rule_code }}</span></div>
    <p>{{ finding.message }}</p>
    <div v-if="finding.suggestion" class="suggestion">{{ finding.suggestion }}</div>
    <el-button v-if="finding.suggested_value" size="small" plain @click="$emit('apply', String(finding.suggested_value))">采用建议值 {{ finding.suggested_value }}</el-button>
  </div>
</template>

<style scoped>
.finding { padding: 12px 13px; border-left: 3px solid; background: #f7f9f8; }
.finding-head { display: flex; align-items: center; gap: 8px; margin-bottom: 7px; color: var(--muted); font-size: 10px; }
.finding p { margin: 0 0 6px; font-size: 13px; line-height: 1.55; }
.suggestion { margin-bottom: 8px; color: var(--muted); font-size: 12px; }
.error { border-color: var(--error); background: #fff7f7; }.high-risk { border-color: var(--high-risk); background: #fff9f3; }.warning { border-color: var(--warning); background: #fffdf4; }.info { border-color: var(--info); background: #f5faff; }
</style>


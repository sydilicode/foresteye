<script setup lang="ts">
import type { Severity } from '@/types'

defineProps<{ severity: Severity; compact?: boolean }>()
const labels: Record<Severity, string> = { ERROR: '错误', HIGH_RISK: '高风险', WARNING: '提醒', INFO: '信息' }
</script>

<template><span class="badge" :class="severity.toLowerCase().replace('_', '-')"><i />{{ compact ? severity : labels[severity] }}</span></template>

<style scoped>
.badge { display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; white-space: nowrap; }
.badge i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.error { color: #b92525; background: #fae9e9; }.high-risk { color: #b85b12; background: #fff0e2; }.warning { color: #8a6700; background: #fff5cf; }.info { color: #28658f; background: #e6f2fa; }
</style>


<script setup lang="ts">
defineProps<{ label: string; value: string | number; note?: string; tone?: 'default' | 'error' | 'warning' | 'success' }>()
</script>

<template><div class="metric" :class="tone"><span>{{ label }}</span><strong>{{ value }}</strong><small v-if="note">{{ note }}</small></div></template>

<style scoped>
.metric {
  min-height: 130px;
  padding: 20px 22px;
  border: 1px solid var(--glass-border);
  border-top-width: 3px;
  border-radius: 16px;
  background: var(--paper);
  box-shadow: var(--glass-shadow);
  backdrop-filter: var(--glass-blur);
  -webkit-backdrop-filter: var(--glass-blur);
  transition: transform .2s cubic-bezier(.16, 1, .3, 1), box-shadow .2s;
}
.metric:hover { transform: translateY(-3px); box-shadow: 0 14px 40px rgba(12, 45, 32, .16); }
.metric span { display: block; margin-bottom: 22px; color: var(--muted); font-size: 13px; }
.metric strong { display: block; font-size: 33px; font-variant-numeric: tabular-nums; letter-spacing: -.04em; }
.metric small { display: block; margin-top: 7px; color: var(--muted); }
.metric.error { border-color: var(--error); }.metric.warning { border-color: var(--high-risk); }.metric.success { border-color: var(--forest-700); }
</style>


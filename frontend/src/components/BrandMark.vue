<template>
  <svg :width="size" :height="size" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <!-- 无人机：四轴 + 云台 -->
    <g stroke="currentColor" stroke-width="2" stroke-linecap="round" opacity="0.85">
      <line x1="24" y1="11.5" x2="15.5" y2="6" />
      <line x1="24" y1="11.5" x2="32.5" y2="6" />
      <line x1="24" y1="11.5" x2="16" y2="17.6" />
      <line x1="24" y1="11.5" x2="32" y2="17.6" />
    </g>
    <ellipse cx="14.6" cy="4.8" rx="7.4" ry="1.8" fill="currentColor" opacity="0.5" />
    <ellipse cx="33.4" cy="4.8" rx="7.4" ry="1.8" fill="currentColor" opacity="0.5" />
    <ellipse cx="15.2" cy="18.8" rx="6.4" ry="1.7" fill="currentColor" opacity="0.5" />
    <ellipse cx="32.8" cy="18.8" rx="6.4" ry="1.7" fill="currentColor" opacity="0.5" />
    <circle cx="24" cy="11.5" r="4.4" fill="currentColor" />
    <circle cx="24" cy="16.6" r="1.7" fill="currentColor" opacity="0.65" />
    <!-- 松树 -->
    <polygon points="24,21 15.5,33.5 32.5,33.5" fill="currentColor" opacity="0.7" />
    <polygon points="24,27.5 12.5,41.5 35.5,41.5" fill="currentColor" />
    <rect x="21.6" y="41.5" width="4.8" height="6" rx="1.2" fill="currentColor" opacity="0.85" />
  </svg>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ size?: number }>(), { size: 30 })
</script>

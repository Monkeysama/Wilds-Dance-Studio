<template>
  <svg class="art" viewBox="0 0 28 24" aria-hidden="true">
    <rect v-for="(height,i) in [7,15,24,12,19,8]" :key="i" :x="5*i" :y="12-height/2"
      width="3" :height="height" rx="1.5" :fill="i<3 ? 'currentColor' : 'var(--mark-highlight,currentColor)'"/>
  </svg>
</template>

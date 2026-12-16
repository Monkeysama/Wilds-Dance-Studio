<script setup lang="ts">
defineProps<{ stage:number }>()
</script>

<template>
  <svg v-if="stage===1" class="art location" viewBox="0 0 320 160" aria-hidden="true">
    <g fill="none" stroke="currentColor">
      <path v-for="n in 22" :key="n" :transform="'translate(0 '+(n*8-84)+')'"
        d="M-10 70C63 5 55 120 152 76S254 23 330 91" opacity=".18"/>
      <path d="M110 55V40h15m70 0h15v15m0 50v15h-15m-70 0h-15v-15" stroke-width="2"/>
      <ellipse cx="160" cy="102" rx="14" ry="4" opacity=".55"/>
      <path d="M160 98C154 91 144 82 144 73a16 16 0 0 1 32 0c0 9-10 18-16 25Z"
        stroke-width="2.6" fill="var(--bg)"/>
      <circle cx="160" cy="73" r="5.5" stroke-width="2.6"/>
    </g>
  </svg>
  <img v-else class="art" :src="'./covers/stage-'+stage+'.jpg'" alt="">
</template>

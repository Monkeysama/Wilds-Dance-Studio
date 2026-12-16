<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import { time } from './player'
const props = defineProps<{ label: string; value: number; min: number; max: number; step?: number; unit?: string; clock?: boolean; small?: boolean }>()
const emit = defineEmits<{ set:[number] }>()
const draft = shallowRef<number>()
const current = computed(() => draft.value ?? props.value)
const fill = computed(() => (current.value-props.min)/Math.max(.001, props.max-props.min)*100+'%')
function change(e: Event) {
  emit('set', (e.target as HTMLInputElement).valueAsNumber)
  draft.value = undefined
}
</script>

<template>
  <label class="slider" :class="{ small, timeline:clock }">
    <span v-if="!small && !clock">{{ label }}</span>
    <span v-if="clock">{{ time(current) }}</span>
    <input type="range" :aria-label="label" :min="min" :max="max" :step="step ?? 1" :value="current"
      :style="{ '--progress':fill }" @input="draft=($event.target as HTMLInputElement).valueAsNumber"
      @change="change" @pointercancel="draft=undefined" @blur="draft=undefined">
    <output>{{ clock ? time(max) : Number(current.toFixed(3)) + (unit ?? '') }}</output>
  </label>
</template>

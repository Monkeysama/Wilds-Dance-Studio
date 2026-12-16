<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import { time } from './player'
const props = defineProps<{
  label: string; value: number; min: number; max: number; step?: number; unit?: string
  clock?: boolean; small?: boolean; commit: (value: number) => Promise<void>
}>()
const draft = shallowRef<number>()
const pending = shallowRef<{ value: number }>()
const current = computed(() => draft.value ?? pending.value?.value ?? props.value)
const fill = computed(() => (current.value-props.min)/Math.max(.001, props.max-props.min)*100+'%')
async function change(e: Event) {
  const edit = { value: (e.target as HTMLInputElement).valueAsNumber }
  pending.value = edit
  draft.value = undefined
  try {
    await props.commit(edit.value)
  } finally {
    // An earlier reply must not clear a newer edit on the same slider.
    if (pending.value === edit) pending.value = undefined
  }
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

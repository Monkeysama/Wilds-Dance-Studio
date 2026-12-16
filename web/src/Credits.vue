<script setup lang="ts">
import { t, type Track } from './player'
defineProps<{ credits?:Track['credits'] }>()
</script>

<template>
  <dl v-if="credits">
    <template v-if="credits.motion_author"><dt>{{ t('动作作者','Motion author') }}</dt><dd>{{ credits.motion_author }}</dd></template>
    <template v-if="credits.camera_author"><dt>{{ t('镜头作者','Camera author') }}</dt><dd>{{ credits.camera_author }}</dd></template>
    <template v-if="credits.original_credit"><dt>{{ t('原始署名','Credits') }}</dt><dd>{{ credits.original_credit }}</dd></template>
  </dl>
</template>

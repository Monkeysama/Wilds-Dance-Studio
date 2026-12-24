<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { Play, Pause, Square, SkipBack, SkipForward, Repeat1, Shuffle, Volume2, VolumeX, RotateCcw, StepBack, StepForward } from 'lucide-vue-next'
import { type Player, type Command, t, title, time } from './player'
import Slider from './Slider.vue'
const props=defineProps<{ p:Player; send:Command }>()
const live = computed(() => props.p.playing)
const locked = computed(() => props.p.busy || props.p.importing || !props.p.track ||
  live.value?.recovery || live.value?.follow)
const holding = computed(() => live.value && props.p.track?.pose)
const skipLocked = computed(() => locked.value || live.value?.room || props.p.rows.length < (props.p.index ? 2 : 1))
const previousOrder = shallowRef(2)
watch(() => props.p.settings.order, (order,previous) => {
  if (order===4) previousOrder.value=previous
})
const play = computed(() => !live.value ? t('播放','Play') : live.value.paused ? t('继续','Resume') : t('暂停','Pause'))
</script>

<template>
  <footer>
    <div v-if="live && !locked && !holding" class="row seeking">
      <button :aria-label="t('重播','Restart')" @click="send('seek',live.first)"><RotateCcw/></button>
      <button v-if="live.paused" :aria-label="t('上一帧','Previous frame')" @click="send('frame',-1)"><StepBack/></button>
      <button @click="send('jump',-5)">−5s</button>
      <Slider clock :label="t('进度','Position')" :value="live.time" :min="live.first" :max="live.last" :step=".001" :commit="value => send('seek',value)"/>
      <button @click="send('jump',5)">+5s</button>
      <button v-if="live.paused" :aria-label="t('下一帧','Next frame')" @click="send('frame',1)"><StepForward/></button>
    </div>
    <div class="deck">
      <div class="playing">
        <strong>{{ p.track ? title(p.track) : t('未选择曲目','No track selected') }}</strong>
        <small>{{ p.importing ? t('正在导入…','Importing…') : p.busy ? t('正在切换…','Loading…') :
          live?.follow ? t('正在跟跳','Following') : live && !live.recovery ? (p.track?.pose ? t('保持姿势','Holding pose')+' · '+time(live.time) :
          (live.paused ? t('已暂停','Paused') : t('播放中','Playing'))+' · '+live.frame+' / '+live.frames) :
          !p.seats.length ? t('请先添加舞者','Add a dancer first') : p.status }}</small>
      </div>
      <div class="row controls">
        <button :disabled="skipLocked" :aria-label="t('上一首','Previous')" @click="send('Previous')"><SkipBack fill="currentColor"/></button>
        <button v-if="live?.recovery || holding || live?.follow || p.busy" class="primary" @click="send('Stop')">
          <Square fill="currentColor"/>{{ live?.recovery ? t('重试恢复','Retry') : t('停止','Stop') }}
        </button>
        <button v-else class="primary play" :aria-label="play" :title="play" :disabled="locked || !p.seats.length" @click="live ? send('pause',!live.paused) : send('Play')">
          <Pause v-if="live && !live.paused" fill="currentColor"/><Play v-else fill="currentColor"/>
        </button>
        <button :disabled="skipLocked" :aria-label="t('下一首','Next')" @click="send('Next')"><SkipForward fill="currentColor"/></button>
        <button v-if="live && !locked && !holding" :aria-label="t('停止','Stop')" @click="send('Stop')"><Square fill="currentColor"/></button>
      </div>
      <div class="row sound">
        <button :disabled="locked || live?.room" :aria-pressed="p.settings.order===4" :aria-label="t('随机播放','Shuffle')"
          :title="t('随机播放','Shuffle')" @click="send('global',p.settings.order===4 ? previousOrder : 4,'order')"><Shuffle/></button>
        <button :disabled="locked || holding" :aria-pressed="!!p.settings.loop" :aria-label="t('单曲循环','Repeat track')"
          :title="t('单曲循环','Repeat track')" @click="send('global',!p.settings.loop,'loop')"><Repeat1/></button>
        <template v-if="p.song && !p.track?.pose && !live?.follow && !live?.room">
          <Volume2 v-if="p.song.volume"/><VolumeX v-else/>
          <Slider small :label="p.settings.shared_volume ? t('全局音量','Global volume') : t('音量','Volume')" :value="p.song.volume" :min="0" :max="100" unit="%" :commit="value => send('song',value,'volume')"/>
        </template>
      </div>
    </div>
  </footer>
</template>

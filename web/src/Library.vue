<script setup lang="ts">
import { computed, onMounted, onUnmounted, shallowRef, useTemplateRef, watch } from 'vue'
import { Camera, ChevronDown, Heart, ListMusic, ListPlus, ListCheck, Music2, RefreshCw, Search, Smile, ArrowUp, ArrowDown, SlidersHorizontal, Check } from 'lucide-vue-next'
import { t, title, source, artist, type Player, type Command } from './player'
import Artwork from './Artwork.vue'
import Credits from './Credits.vue'

const props = defineProps<{ p:Player; send:Command }>()
const emit = defineEmits<{ open:[string] }>()
const song = computed(() => props.p.track)
const locked = computed(() => props.p.busy || props.p.importing || !!props.p.playing)
const tracks = useTemplateRef('tracks')
const search = shallowRef(props.p.query)
let debounce = 0
function query(value: string) {
  window.clearTimeout(debounce)
  debounce = window.setTimeout(() => props.send('search', value),180)
}
watch(() => props.p.query, v => { if (document.activeElement?.tagName !== 'INPUT') search.value=v })
watch(search, v => { if (v !== props.p.query) query(v); else window.clearTimeout(debounce) })
function reveal() {
  const list = tracks.value
  const row = list?.querySelector<HTMLElement>('[aria-pressed="true"]')
  if (!row || !list) return
  const y = row.getBoundingClientRect().top - list.getBoundingClientRect().top
  if (y < 0 || y + row.offsetHeight > list.clientHeight)
    list.scrollTop += y - (list.clientHeight - row.offsetHeight) / 2
}
const resize = new ResizeObserver(reveal)
onMounted(() => resize.observe(tracks.value!))
onUnmounted(() => { resize.disconnect(); window.clearTimeout(debounce) })
watch([() => props.p.revision, () => props.p.index], reveal, { flush:'post' })
const modes = computed(() => [t('播放一次','Once'),t('顺序播放','In order'),t('列表循环','Repeat list'),t('随机播放','Shuffle')])
const filters = [1,2,3,4,5,6,7]
function choose(index:number) {
  if (index !== props.p.index) props.send('select',index)
}
</script>

<template>
  <div class="library">
    <article class="sleeve scroll">
      <div class="album">
        <div class="disc" :class="{ spinning:p.playing && !p.playing.paused && !song?.pose }"><i/></div>
        <Artwork :stage="p.stage" sleeve/>
      </div>
      <template v-if="song">
        <div class="row title">
          <h1>{{ title(song) }}</h1>
          <button :disabled="locked" :class="{lit:song.favorite}" :aria-pressed="song.favorite" :aria-label="source(5)" @click="send('Favorite')">
            <Heart :fill="song.favorite ? 'currentColor':'none'"/>
          </button>
          <button :disabled="locked" :class="{lit:song.listed}" :aria-pressed="song.listed" :aria-label="source(7)" @click="send('Add to playlist')">
            <ListCheck v-if="song.listed"/><ListPlus v-else/>
          </button>
        </div>
        <div class="row meta">
          <span v-if="artist(song)">{{ artist(song) }}</span>
          <span>{{ source(song.source) }}</span>
          <span v-if="song.tracks">{{ song.tracks }} {{ t('轨','tracks') }}</span>
          <Music2 v-if="song.music"/><Camera v-if="song.camera"/><Smile v-if="song.expression"/>
        </div>
        <Credits :credits="song.credits"/>
        <button class="text-action" @click="emit('open','song')"><SlidersHorizontal/>{{ t('曲目详情与单曲设置','Track details & settings') }}</button>
        <div v-if="p.group===7" class="row">
          <button :disabled="locked || p.index===1" @click="send('up')"><ArrowUp/>{{ t('上移','Up') }}</button>
          <button :disabled="locked || p.index===p.rows.length" @click="send('down')"><ArrowDown/>{{ t('下移','Down') }}</button>
        </div>
      </template>
    </article>
    <section class="catalog">
      <div class="row tools">
        <h2>{{ t('曲库','Library') }} <small>{{ p.rows.length }}</small></h2>
        <label class="search"><Search/><input v-model="search" type="search" :disabled="locked"
          :placeholder="t('搜索歌曲或动作','Find a song or pose')" :aria-label="t('搜索','Search')"></label>
        <button :disabled="locked" :aria-label="t('刷新曲库','Refresh library')" @click="send('refresh')"><RefreshCw :class="{spinning:p.importing}"/></button>
      </div>
      <div class="row filters">
        <button v-for="i in filters" :key="i" :disabled="locked" :aria-pressed="i===p.group"
          @click="send('source',i)">{{ source(i) }}</button>
      </div>
      <div ref="tracks" class="tracks scroll">
        <button v-for="(row,i) in p.rows" :key="row.name+row.source" class="track"
          :disabled="p.busy || p.importing || p.playing?.room || p.playing?.follow || (p.playing && p.track?.pose)"
          :aria-pressed="p.index===i+1"
          @click="choose(i+1)">
          <span class="number"><i v-if="p.index===i+1" class="bars" :class="{pulse:p.playing && !p.playing.paused}"><b/><b/><b/><b/></i><template v-else>{{ String(i+1).padStart(2,'0') }}</template></span>
          <i class="print" :class="'print'+(i%6)"/>
          <span class="name">{{ title(row) }}<small v-if="artist(row)">{{ artist(row) }}</small></span>
          <span class="format">{{ source(row.source) }}</span>
          <Check v-if="p.index===i+1" class="lit"/>
        </button>
        <div v-if="!p.rows.length" class="empty">
          <ListMusic/>
          {{ p.importing ? t('正在扫描曲库…','Scanning…') : !p.total ? t('将动作放入 Songs 目录后刷新','Add files to Songs and refresh') : t('没有匹配的曲目','No matches') }}
          <button v-if="search" :disabled="locked" @click="search=''">{{ t('清空搜索','Clear search') }}</button>
          <button v-else-if="p.group!==1" :disabled="locked" @click="send('source',1)">{{ t('查看全部','Show all') }}</button>
        </div>
      </div>
      <div class="row order">
        <details @focusout="!($event.currentTarget as HTMLElement).contains($event.relatedTarget as Node) && (($event.currentTarget as HTMLDetailsElement).open=false)">
          <summary><ListMusic/>{{ modes[p.settings.order-1] }}<ChevronDown/></summary>
          <div class="popup">
            <button v-for="(m,i) in modes" :key="m" :class="{lit:i+1===p.settings.order}" @click="send('global',i+1,'order'); ($event.currentTarget as HTMLElement).closest('details')!.open=false">{{ m }}</button>
          </div>
        </details>
        <button class="text-action" @click="emit('open','stage')">{{ p.stages[p.stage-1]?.name }}<ChevronDown/></button>
      </div>
    </section>
  </div>
</template>

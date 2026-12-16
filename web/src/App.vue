<script setup lang="ts">
import { computed } from 'vue'
import { AudioLines, Users, Music, Eclipse, Settings2, Radio, Palette, Languages, ArrowLeft, Check, X } from 'lucide-vue-next'
import { useStudio, t, title, language } from './player'
import Library from './Library.vue'
import Transport from './Transport.vue'
import Settings from './Settings.vue'
import Dancers from './Dancers.vue'
import Lobby from './Lobby.vue'
import Slider from './Slider.vue'

const { state:p, tab, virtual, send, error } = useStudio()
const nav = computed(() => [
  { id:'library', icon:Music, label:t('曲库','Library') },
  { id:'stage', icon:Eclipse, label:t('舞台','Stages') },
  { id:'dancers', icon:Users, label:t('舞者','Dancers') },
  ...(p.value?.link ? [{ id:'link', icon:Radio, label:t('联机','Link') }] : []),
  { id:'settings', icon:Settings2, label:t('设置','Settings') }
])
const lights = computed(() => ({stage_brightness:t('场景亮度','Scene'),effect_brightness:t('灯效亮度','Effects'),dancer_light:t('舞者补光','Dancers')}))
const axes = computed(() => ({x:t('左右','Side'),z:t('前后','Depth'),y:t('高度','Height')}))
</script>

<template>
  <main v-if="p" :class="{midnight:p.settings.midnight}" :lang="language==='zh' ? 'zh-CN' : 'en-US'">
    <header>
      <div class="row brand"><AudioLines/><span>{{ t('荒野舞蹈室','Wilds Dance Studio') }}</span></div>
      <nav>
        <button v-for="n in nav" :key="n.id" :aria-pressed="n.id===(tab==='song'?'library':tab)" @click="tab=n.id">
          <component :is="n.icon"/>{{ n.label }}
        </button>
      </nav>
      <div class="row preferences">
        <button class="language" :aria-label="t('Switch to English','切换到简体中文')"
          @click="send('global',t('en','zh'),'reff_language')">
          <Languages/>{{ t('EN','中') }}
        </button>
        <button class="theme" :aria-pressed="p.settings.midnight" :aria-label="t('切换主题','Change theme')"
          @click="send('global',!p.settings.midnight,'midnight')">
          <Palette/>{{ p.settings.midnight ? t('午夜唱片','Midnight') : t('跟随 REFF','REFF') }}
        </button>
      </div>
    </header>
    <div v-if="error" class="row alert" role="alert">{{ error }}<button :aria-label="t('关闭','Dismiss')" @click="error=''"><X/></button></div>
    <div v-if="p.pose && !p.playing?.recovery && !p.playing?.follow" class="row axes">
      <Slider v-for="(label,k) in axes" :key="k" :label="label" :min="-3" :max="3" :step=".01" unit="m"
        :value="p.pose[k]" @set="send('position',$event,k)"/>
      <button @click="send('position',0,'reset')">{{ t('重置位置','Reset position') }}</button>
    </div>
    <Library v-if="tab==='library'" :p="p" :send="send" @open="tab=$event"/>
    <div v-else :key="tab" class="workspace scroll">
      <template v-if="tab==='stage'">
        <div class="row headline">
          <h2>{{ p.stages[p.stage-1]?.name }}</h2>
          <span>{{ p.playing ? t('停止播放后可切换舞台','Stop playback to change stage') : p.stages[p.stage-1]?.description }}</span>
        </div>
        <div v-if="p.stage>2" class="row axes">
          <Slider v-for="(label,k) in lights" :key="k" :label="label" :min="0" :max="200" unit="%" :value="+p.settings[k]" @set="send('global',$event,k)"/>
          <button @click="send('global',100,'lights')">{{ t('重置灯光','Reset lights') }}</button>
        </div>
        <div class="gallery">
          <button v-for="(stage,i) in p.stages" :key="i" :disabled="p.busy || !!p.playing" :aria-pressed="p.stage===i+1" @click="send('stage',i+1)">
            <svg v-if="i===0" class="art location" viewBox="0 0 320 160" aria-hidden="true">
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
            <img v-else class="art" :src="'./covers/stage-'+(i+1)+'.jpg'" alt="">
            <span>{{ stage.name }}<Check v-if="p.stage===i+1"/></span>
          </button>
        </div>
      </template>
      <Dancers v-else-if="tab==='dancers'" :p="p" :send="send" v-model:virtual="virtual"/>
      <Lobby v-else-if="tab==='link'" :p="p" :send="send"/>
      <template v-else>
        <div v-if="tab==='song'" class="row headline">
          <button :aria-label="t('返回曲库','Library')" @click="tab='library'"><ArrowLeft/></button>
          <h2>{{ p.track ? title(p.track) : t('请先选择曲目','Select a track') }}</h2>
        </div>
        <Settings :p="p" :song="tab==='song'" :send="send"/>
      </template>
    </div>
    <Transport :p="p" :send="send"/>
  </main>
  <div v-else role="status" class="empty">{{ error || t('正在连接播放器…','Connecting to the player…') }}</div>
</template>

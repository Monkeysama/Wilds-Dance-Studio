<script setup lang="ts">
import { computed } from 'vue'
import { Palette, Languages, ArrowLeft, Check, X, RotateCcw, ChevronDown } from 'lucide-vue-next'
import { useStudio, t, title, language } from './player'
import Library from './Library.vue'
import StageArt from './StageArt.vue'
import StudioMark from './StudioMark.vue'
import Transport from './Transport.vue'
import Settings from './Settings.vue'
import Dancers from './Dancers.vue'
import Lobby from './Lobby.vue'
import Slider from './Slider.vue'

const { state:p, tab, virtual, send, error } = useStudio()
const nav = computed(() => [
  { id:'library', label:t('曲库','Library') },
  { id:'stage', label:t('舞台','Stages') },
  { id:'dancers', label:t('舞者','Dancers') },
  ...(p.value?.link ? [{ id:'link', label:t('联机','Link') }] : []),
  { id:'settings', label:t('设置','Settings') }
])
const lights = computed(() => ({stage_brightness:t('场景亮度','Scene'),effect_brightness:t('灯效亮度','Effects'),dancer_light:t('舞者补光','Dancers')}))
const portrait = computed(() => ({key_light:t('主光强度','Key light'),fill_light:t('柔光强度','Fill light'),rim_light:t('轮廓光强度','Rim light')}))
const axes = computed(() => ({x:t('左右','Side'),z:t('前后','Depth'),y:t('高度','Height')}))
</script>

<template>
  <main v-if="p" :class="{midnight:p.settings.midnight}" :lang="language==='zh' ? 'zh-CN' : 'en-US'">
    <header>
      <div class="row brand"><StudioMark class="logomark"/><span>{{ t('荒野舞蹈工作台','Wilds Dance Studio') }}</span></div>
      <nav>
        <button v-for="n in nav" :key="n.id" :aria-pressed="n.id===(tab==='song'?'library':tab)" @click="tab=n.id">
          {{ n.label }}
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
    <div v-if="p.pose && !p.playing?.recovery && !p.playing?.follow && !(tab==='dancers' && p.seats.length>1)" class="row axes">
      <strong v-if="p.seats.length>1">{{ t('整组','Group') }}</strong>
      <Slider v-for="(label,k) in axes" :key="k" :label="label" :min="-3" :max="3" :step=".01" unit="m"
        :value="p.pose[k]" :commit="value => send('position',value,k)"/>
      <button @click="send('position',0,'reset')">{{ t('重置位置','Reset position') }}</button>
    </div>
    <Library v-if="tab==='library'" :p="p" :send="send" @open="tab=$event"/>
    <div v-else :key="tab" :class="['workspace',tab,{scroll:tab!=='stage'}]">
      <template v-if="tab==='stage'">
        <section class="preview scroll">
          <StageArt :key="p.stage" :stage="p.stage"/>
          <div class="headline">
            <h2>{{ p.stages[p.stage-1]?.name }}</h2>
            <p>{{ p.stages[p.stage-1]?.description }}</p>
          </div>
          <p v-if="p.playing">{{ t('停止播放后可切换舞台','Stop playback to change stage') }}</p>
          <div v-if="p.stage>1" class="lighting">
            <button role="switch" :aria-checked="!!p.settings.fixed_camera" @click="send('global',!p.settings.fixed_camera,'fixed_camera')">{{ t('固定镜头','Fixed camera') }}<i/></button>
            <p v-if="p.settings.free_camera && (!p.settings.camera || p.settings.fixed_camera)">{{ t('自由相机已开启。移动键或左摇杆移动相机，鼠标或右摇杆转向。','Free camera is on. Move with WASD or the left stick and look with the mouse or right stick.') }}</p>
            <p v-else-if="p.settings.fixed_camera">{{ t('收起菜单后用鼠标或右摇杆转动视角，滚轮调距离。','Close the menu to orbit with the mouse or right stick. Scroll to zoom.') }}</p>
            <Slider v-for="(label,k) in lights" :key="k" :label="label" :min="0" :max="p.lightMax" unit="%" :value="+p.settings[k]" :commit="value => send('global',value,k)"/>
            <details>
              <summary>{{ t('高级人物布光','Advanced lighting') }}<ChevronDown/></summary>
              <Slider v-for="(label,k) in portrait" :key="k" :label="label" :min="0" :max="p.lightMax" unit="%" :value="+p.settings[k]" :commit="value => send('global',value,k)"/>
              <Slider :label="t('主光方向','Key direction')" :min="-90" :max="90" unit="°" :value="+p.settings.key_angle" :commit="value => send('global',value,'key_angle')"/>
              <Slider :label="t('主光高度','Key elevation')" :min="0" :max="75" unit="°" :value="+p.settings.key_height" :commit="value => send('global',value,'key_height')"/>
            </details>
            <button class="text-action" @click="send('global',100,'lights')"><RotateCcw/>{{ t('重置灯光','Reset lights') }}</button>
          </div>
        </section>
        <section class="options">
          <h2>{{ t('舞台','Stages') }}<small>{{ p.stages.length }}</small></h2>
          <div class="gallery scroll">
            <button v-for="(stage,i) in p.stages" :key="i" :disabled="p.busy || !!p.playing" :aria-pressed="p.stage===i+1" @click="send('stage',i+1)">
              <StageArt :stage="i+1"/>
              <span>{{ stage.name }}<Check v-if="p.stage===i+1"/></span>
            </button>
          </div>
        </section>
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

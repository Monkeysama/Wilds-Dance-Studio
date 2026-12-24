<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import { Check, ChevronDown } from 'lucide-vue-next'
import { t, type Player, type Command } from './player'
import Slider from './Slider.vue'
import Credits from './Credits.vue'
const props=defineProps<{ p:Player; send:Command; song:boolean }>()
const modes = computed(() => [t('仅原曲','Original only'),t('智能跟随','Smart follow'),t('混合跟随','Blend'),t('始终跟随','Always follow')])
const gaze = computed(() => [
  ['gaze_strength', t('跟随强度','Strength'),0,1,''],
  ['gaze_smooth', t('视线平滑','Smoothing'),0,.4,'s'],
  ['gaze_horizontal', t('水平满幅角','Horizontal'),10,50,'°'],
  ['gaze_vertical', t('垂直满幅角','Vertical'),8,40,'°'],
  ['gaze_lids', t('眼睑联动','Eyelids'),0,1,''],
  ['gaze_blend', t('跟随占比','Follow weight'),0,1,'']
] as const)
const axes = computed(() => [
  ['x',t('左右','Right'),-60,60,'cm'],['y',t('上下','Up'),-60,60,'cm'],['z',t('前后','Forward'),-100,100,'cm'],
  ['orbit',t('绕焦点','Orbit'),-180,180,'°'],['yaw',t('偏航','Yaw'),-35,35,'°'],['pitch',t('俯仰','Pitch'),-35,35,'°'],['roll',t('翻滚','Roll'),-45,45,'°'],
  ['fov',t('视野倍率','FOV scale'),.4,2,'×']
] as const)
function edit(key:string,value?:number|boolean) {
  const a=props.p.adjust
  return props.send('adjust',{id:a?.id,shot:a?.shot,value},key)
}
const actions = computed(() => ({
  play:t('播放','Play'),pause:t('暂停 / 继续','Pause / resume'),stop:t('停止','Stop'),next:t('下一首','Next')
}))
const kinds = ['mod','kbd','pad'] as const
const editing = shallowRef('')
const switches = computed(() => ({
  music:t('音乐','Music'), camera:t('镜头','Camera'),
  shared_volume:t('所有曲目共用音量','Use one volume for all songs'),
  free_camera:t('自由相机','Free camera'), expression:t('表情','Expression'),
  contacts:t('自动接触','Auto contacts'),loop:t('单曲循环','Repeat track'),
  hide_ui:t('舞蹈时隐藏游戏界面','Hide HUD during dances'),hide_pose_ui:t('姿势时隐藏游戏界面','Hide HUD during poses'),
  pose_orbit:t('姿势时允许转动视角','Orbit during poses'),hide_equipment:t('播放时隐藏装备','Hide equipment'),
  shortcuts:t('播放快捷键','Playback shortcuts')
}))
const delays = computed(() => ({music_delay:t('音乐延迟','Music delay'),camera_delay:t('镜头延迟','Camera delay'),expression_delay:t('表情延迟','Expression delay')}))
const fields = computed(() => ({motion:t('动作','Motion'), music:t('音乐','Music'), camera:t('镜头','Camera'), reference:t('参考骨架','Reference')}))
const coords = computed(() => ({first:t('起点','Start'),last:t('终点','End')}))
const songFlags = computed(() => ({pitch:t('变速保调','Keep pitch'),outro:t('音乐尾声','Outro'),background:t('背景','Background')}))
</script>

<template>
  <template v-if="!song">
    <section>
      <h2>{{ t('播放设置','Playback settings') }}</h2>
      <div class="row choices">
        <span>{{ t('速度','Speed') }}</span>
        <button v-for="n in [.25,.5,.75,1,1.25,1.5,2]" :key="n" :aria-pressed="p.settings.speed===n" @click="send('global',n,'speed')">{{ n }}×</button>
      </div>
      <div class="fields">
        <template v-for="(label,k) in switches" :key="k">
          <button role="switch" :aria-checked="!!p.settings[k]" @click="send('global',!p.settings[k],k)">{{ label }}<i/></button>
          <p v-if="k==='free_camera' && p.settings.free_camera">{{ t('关闭镜头或开启舞台固定镜头后生效。收起菜单，用移动键或左摇杆移动相机，鼠标或右摇杆转向，滚轮前后微调。','Turn off Camera or enable Fixed camera on a stage. Close the menu. Move with WASD or the left stick, look with the mouse or right stick, and scroll to move in or out.') }}</p>
        </template>
      </div>
      <div v-if="p.settings.shortcuts && p.bindings" class="bindings">
        <span/><small class="keyboard">{{ t('键盘','Keyboard') }}</small><small>{{ t('手柄','Controller') }}</small>
        <template v-for="(label,action) in actions" :key="action">
          <span>{{ label }}</span>
          <button v-for="kind in kinds" :key="kind" :aria-expanded="editing===kind+'_'+action"
            @click="editing=editing===kind+'_'+action?'':kind+'_'+action">{{ p.settings[kind+'_'+action] }}</button>
          <template v-for="kind in kinds" :key="'list'+kind">
            <div v-if="editing===kind+'_'+action" class="binding-options">
              <button v-for="name in p.bindings[kind]" :key="name" :aria-pressed="p.settings[editing]===name"
                @click="send('binding',name,editing); editing=''">{{ name }}</button>
            </div>
          </template>
        </template>
      </div>
      <p v-if="p.playing">{{ t('音乐、镜头、表情和自动接触在下次播放时生效。','Track switches take effect on the next play.') }}</p>
    </section>
    <section>
      <h2>{{ t('眼神跟随','Eye tracking') }}</h2>
      <div class="row choices">
        <button v-for="(label,i) in modes" :key="i" :aria-pressed="p.settings.gaze_mode===i+1" @click="send('global',i+1,'gaze_mode')">{{ label }}</button>
      </div>
      <p>{{ t('需启用表情，且模型支持眼球方向。智能跟随仅在原曲没有可用视线时生效。','Requires Expression and directional eye controls. Smart follow preserves the original gaze when available.') }}</p>
      <details class="tuning">
        <summary>{{ t('眼神与口型设置','Eye and mouth settings') }}<ChevronDown/></summary>
        <div class="fields">
          <template v-if="p.settings.gaze_mode!==1">
            <template v-for="[k,label,min,max,unit] in gaze" :key="k">
              <Slider v-if="k!=='gaze_blend' || p.settings.gaze_mode===3" :label="label" :min="min" :max="max" :step="unit==='°' ? 1 : .01" :unit="unit"
                :value="+p.settings[k]" :commit="v=>send('global',v,k)"/>
            </template>
          </template>
          <button role="switch" :aria-checked="!!p.settings.eye_poses" @click="send('global',!p.settings.eye_poses,'eye_poses')">{{ t('终末地专用眼型与眨眼融合','Endfield eye poses and blinks') }}<i/></button>
          <button role="switch" :aria-checked="!!p.settings.ef_mouth" @click="send('global',!p.settings.ef_mouth,'ef_mouth')">{{ t('终末地专用口型','Endfield vowels') }}<i/></button>
        </div>
      </details>
      <h3>{{ t('坡地补偿','Slope correction') }}</h3>
      <div class="fields">
        <button role="switch" :aria-checked="!!p.settings.terrain" @click="send('global',!p.settings.terrain,'terrain')">{{ t('原场景单人运镜','Solo camera at original location') }}<i/></button>
        <template v-if="p.settings.terrain">
          <Slider :label="t('补偿倍率','Gain')" :min="0" :max="1.5" :step=".01" unit="×" :value="+p.settings.terrain_gain" :commit="v=>send('global',v,'terrain_gain')"/>
          <Slider :label="t('补偿平滑','Damping')" :min="0" :max=".5" :step=".01" unit="s" :value="+p.settings.terrain_damping" :commit="v=>send('global',v,'terrain_damping')"/>
        </template>
      </div>
      <h3>{{ t('界面语言','Interface language') }}</h3>
      <div class="row choices">
        <button :aria-pressed="p.settings.reff_language==='auto'" @click="send('global','auto','reff_language')">{{ t('跟随 REFF','Follow REFF') }}</button>
        <button lang="zh-CN" :aria-pressed="p.settings.reff_language==='zh'" @click="send('global','zh','reff_language')">简体中文</button>
        <button lang="en" :aria-pressed="p.settings.reff_language==='en'" @click="send('global','en','reff_language')">English</button>
      </div>
      <h3>{{ t('播放器主题','Player theme') }}</h3>
      <div class="themes">
        <button v-for="night in [false,true]" :key="String(night)" :aria-pressed="p.settings.midnight===night"
          @click="send('global',night,'midnight')">
          <svg class="art swatch" :class="{midnight:night}" viewBox="0 0 204 110" aria-hidden="true">
            <rect width="88" height="110" fill="var(--surface)"/>
            <circle cx="40" cy="54" r="32" fill="#0b0b0e" stroke="#ffffff35"/>
            <circle v-for="r in [21,24,27,30]" :key="r" cx="40" cy="54" :r="r" fill="none" stroke="#ffffff14"/>
            <circle cx="40" cy="54" r="12" fill="currentColor"/>
            <circle cx="40" cy="54" r="2" fill="var(--bg)"/>
            <path d="M78 26V58L67 72" fill="none" stroke="#dedee3" stroke-width="2"/>
            <path d="M103 20H144M103 36H180M103 68H189M103 84H172" stroke="#ffffff45" stroke-width="4"/>
            <path d="M103 52H157" stroke="currentColor" stroke-width="4"/>
            <circle cx="184" cy="20" r="5" fill="currentColor"/>
          </svg>
          <span class="row">{{ night ? t('午夜唱片','Midnight Vinyl') : t('跟随 REFF','Follow REFF') }}<Check v-if="p.settings.midnight===night"/></span>
        </button>
      </div>
      <button v-if="p.canClean" class="text-action" :disabled="p.importing || p.busy || !!p.playing" @click="send('clean')">{{ t('清理未使用的动作缓存','Clean unused motion caches') }}</button>
      <p v-for="message in p.errors" :key="message">{{ message }}</p>
    </section>
  </template>
  <template v-else-if="p.track && p.song">
    <Credits :credits="p.track.credits"/>
    <dl>
      <template v-for="(label,k) in fields" :key="k">
        <template v-if="p.track[k]"><dt>{{ label }}</dt><dd>{{ p.track[k] }}</dd></template>
      </template>
    </dl>
    <p v-if="p.track.music && !p.audio">{{ t('未检测到 REFAudio','REFAudio unavailable') }}</p>
    <fieldset :disabled="p.busy || p.importing || p.playing?.room || p.playing?.follow || p.playing?.recovery">
      <div v-if="!p.track.pose" class="fields">
        <Slider :label="p.settings.shared_volume ? t('全局音量','Global volume') : t('音量','Volume')" :min="0" :max="100" unit="%" :value="p.song.volume" :commit="value => send('song',value,'volume')"/>
        <template v-if="!p.playing">
          <template v-for="(label,k) in songFlags" :key="k">
            <button v-if="k!=='background' || p.track.background" role="switch" :aria-checked="!!p.song[k]" @click="send('song',!p.song[k],k)">{{ label }}<i/></button>
          </template>
        </template>
      </div>
      <template v-if="p.track.camera || p.seats.length>1 || p.stage>1">
        <h3>{{ t('镜头','Camera') }}</h3>
        <div class="fields">
          <Slider :label="t('高度','Height')" :min="-.8" :max="1.2" :step=".01" unit="m" :value="+p.song.height" :commit="value => send('song',value,'height')"/>
          <Slider :label="t('距离','Distance')" :min=".65" :max="1.8" :step=".01" unit="×" :value="+p.song.distance" :commit="value => send('song',value,'distance')"/>
          <button role="switch" :aria-checked="!!p.song.avoid" @click="send('song',!p.song.avoid,'avoid')">{{ t('镜头避障','Collision avoidance') }}<i/></button>
          <button @click="send('song',0,'resetCamera')">{{ t('重置镜头','Reset camera') }}</button>
        </div>
        <div v-if="p.original && p.adjust" class="row choices">
          <span>{{ t('多人镜头','Group camera') }}</span>
          <button :aria-pressed="!!p.song.original_camera" @click="send('song',true,'original_camera')">{{ t('原始运镜','Original') }}</button>
          <button :aria-pressed="!p.song.original_camera" @click="send('song',false,'original_camera')">{{ t('全队取景','Frame group') }}</button>
        </div>
        <details v-if="p.track.camera" class="tuning">
          <summary>{{ t('运镜微调','Camera fine-tuning') }}<ChevronDown/></summary>
          <template v-if="p.adjust">
            <p>{{ p.adjust.model }} · {{ t('当前分镜','Shot') }} {{ p.adjust.at.toFixed(3) }} s · FOV {{ p.adjust.fov.toFixed(1) }}°
              <template v-if="p.adjust.terrain!=null"> · {{ t('坡地补偿','Terrain') }} {{ (p.adjust.terrain*100).toFixed(1) }} cm</template>
            </p>
            <div class="row choices">
              <button :aria-pressed="p.adjust.pin==null" @click="edit('whole')">{{ t('整首曲目','Whole song') }}</button>
              <button :aria-pressed="p.adjust.pin!=null" @click="edit('pin')">{{ t('锁定当前分镜','Pin current shot') }}</button>
              <span v-if="p.adjust.pin!=null">{{ t('锁定分镜','Pinned shot') }} {{ p.adjust.pin.toFixed(3) }} s
                <template v-if="p.adjust.pin!==p.adjust.at"> · {{ t('画面已切到其他分镜','Viewing another shot') }}</template>
              </span>
            </div>
            <div :key="p.adjust.id" class="fields">
              <button role="switch" :aria-checked="p.adjust.enabled" @click="edit('enabled',!p.adjust.enabled)">{{ t('应用微调','Apply edits') }}<i/></button>
              <button @click="edit('reset')">{{ t('重置本层','Reset layer') }}</button>
              <Slider v-for="[k,label,min,max,unit] in axes" :key="k" :label="label" :min="min" :max="max" :step="k==='fov' ? .01 : .1" :unit="unit" :value="p.adjust.values[k]" :commit="v=>edit(k,v)"/>
            </div>
          </template>
          <p v-else>{{ t('启用曲目运镜并播放后可微调，请关闭固定镜头。','Play with the song camera and turn off Fixed camera to adjust.') }}</p>
        </details>
      </template>
      <template v-if="!p.track.pose">
        <h3>{{ t('选段与校时','Timing and range') }}</h3>
        <p>{{ t('终点设为 0 时播放到末帧。正延迟让对应轨道晚些开始。','Use 0 for the end of the track. Positive delays start later.') }}</p>
        <div class="fields">
          <div v-for="(label,k) in coords" :key="k" class="row">
            <Slider :label="label" :min="0" :max="p.playing?.duration ?? Math.max(600,+p.song.first,+p.song.last)" :step=".001" unit="s" :value="+p.song[k]" :commit="value => send('song',value,k)"/>
            <button v-if="p.playing" @click="send('song',p.playing.time,k)">{{ t('取当前','Use now') }}</button>
          </div>
          <Slider v-for="(label,k) in delays" :key="k" :label="label" :min="-30" :max="30" :step=".001" unit="s" :value="+p.song[k]" :commit="value => send('song',value,k)"/>
          <button @click="send('song',0,'resetTiming')">{{ t('重置校时','Reset timing') }}</button>
        </div>
      </template>
    </fieldset>
  </template>
</template>

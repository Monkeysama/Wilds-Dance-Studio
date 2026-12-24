<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { Plus, Search, RefreshCw } from 'lucide-vue-next'
import { t, layouts, type Player, type Command } from './player'
import Slider from './Slider.vue'

const props=defineProps<{p: Player;send: Command}>()
const virtual=defineModel<boolean>('virtual',{required:true})
const query=shallowRef('')
const radius=shallowRef(30)
const kind=shallowRef('')
watch(virtual,()=>{query.value='';kind.value=''})
const slot=(seat:number)=>props.p.seats.find(s=>s.seat===seat)
const chosen=computed(()=>slot(props.p.seat))
const seats=computed(()=>props.p.playing && props.p.poseGroup ? props.p.seats.map(s=>s.seat) : [1,2,3,4,5,6])
const choosingPose=shallowRef(false)
const poseSearch=shallowRef('')
const showPoses=computed(()=>props.p.poseGroup && chosen.value && (props.p.playing || choosingPose.value))
const poseName=(id?:string)=>props.p.poses?.find(pose=>pose.id===id)?.name || t('跟随曲库','Follow library')
const poses=computed(()=>props.p.poses?.filter(pose=>pose.name.toLowerCase().includes(poseSearch.value.trim().toLowerCase())))
const rows=computed(()=>props.p.virtual===virtual.value ? props.p.people || [] : [])
const kinds=computed(()=>[...new Set(rows.value.map(r=>r.kind))])
const labels:Record<string,string>={'Hunter':'猎人','Human NPC':'人类 NPC',Palico:'随从猫','Felyne NPC':'猫型 NPC','Large monster':'大型怪物','Small monster':'小型怪物',Wildlife:'环境生物',Fish:'鱼类','Other NPC':'其他 NPC'}
const filtered=computed(()=>rows.value.filter(r=>
  (virtual.value || (r.distance ?? 0)<=radius.value) && (!kind.value || kind.value===r.kind) &&
  [r.name,r.code,r.number?.toString().padStart(3,'0')].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())))
</script>

<template>
  <section class="roster scroll">
    <div class="row headline">
      <h2>{{ t('出场阵容','Lineup') }} <small>{{ p.seats.length }} / 6</small></h2>
      <span v-if="p.playing && !p.poseGroup">{{ t('停止后可调整编队','Stop playback to edit the lineup') }}</span>
    </div>
    <fieldset :disabled="p.busy || (!!p.playing && !p.poseGroup)">
      <div class="seats">
        <button v-for="i in seats" :key="i" :aria-pressed="p.seat===i" @click="send('seat',i)">
          <small>{{ i }}</small><span v-if="slot(i)">{{ slot(i)?.name || t('猎人','Hunter') }}
            <span v-if="p.poseGroup" class="seat-pose">{{ poseName(slot(i)?.pose) }}</span>
          </span><Plus v-else/>
        </button>
      </div>
      <div v-if="!p.playing" class="row choices">
        <button v-if="chosen && p.poseGroup" :aria-pressed="choosingPose" @click="choosingPose=!choosingPose">{{ t('个人姿势','Seat pose') }}</button>
        <button v-if="!p.seats.some(r=>!r.name)" @click="send('hunter')">{{ t('添加猎人','Add hunter') }}</button>
        <button v-if="chosen" @click="send('remove')">{{ t('移除舞者','Remove') }}</button>
        <button v-if="chosen && p.seats.length>1" @click="send('solo')">{{ t('仅保留此舞者','Solo') }}</button>
        <button v-if="p.track?.tracks" :aria-pressed="p.unison" @click="send('unison',!p.unison)">{{ t('全员同舞','Unison') }}</button>
        <button v-if="chosen?.name && p.seats.length===1 && p.stage===1" :aria-pressed="!!p.settings.npc_at_hunter" @click="send('global',!p.settings.npc_at_hunter,'npc_at_hunter')">{{ t('在猎人位置表演','At hunter position') }}</button>
      </div>
      <div v-if="p.seats.length>1" class="row choices">
        <template v-if="!p.playing || !p.poseGroup">
          <button v-for="(name,i) in layouts()" :key="i" :aria-pressed="p.layout===i+1" @click="send('layout',i+1)">{{ name }}</button>
        </template>
        <Slider :label="p.poseGroup ? t('整组间距','Group spacing') : t('间距','Spacing')" :min=".6" :max="2.5" :step=".01" unit="×" :value="p.spacing" :commit="value => send('spacing',value)"/>
      </div>
      <div v-if="chosen && (chosen.name || p.seats.length>1)" :key="chosen.seat" class="row axes" :class="{personal:p.poseGroup}">
        <strong v-if="p.poseGroup">{{ t('席位 ','Seat ')+p.seat }} · {{ chosen.name || t('猎人','Hunter') }}</strong>
        <Slider :label="t('朝向','Facing')" :min="-180" :max="180" unit="°" :value="chosen.angle ?? 0" :commit="value => send('offset',value,'angle')"/>
        <template v-if="p.seats.length>1">
          <Slider :label="t('左右','Side')" :min="-12" :max="12" :step=".01" unit="m" :value="chosen.x ?? 0" :commit="value => send('offset',value,'x')"/>
          <Slider :label="t('前后','Depth')" :min="-12" :max="12" :step=".01" unit="m" :value="chosen.z ?? 0" :commit="value => send('offset',value,'z')"/>
          <Slider v-if="p.poseGroup" :label="t('高度','Height')" :min="-3" :max="3" :step=".01" unit="m" :value="chosen.y ?? 0" :commit="value => send('offset',value,'y')"/>
        </template>
        <button @click="send('offset',0,'reset')">{{ t('重置站位','Reset') }}</button>
      </div>
    </fieldset>
  </section>
  <fieldset v-if="showPoses" class="picker" :disabled="p.busy">
    <div class="row tools">
      <strong>{{ t('个人姿势','Seat pose') }} · {{ p.seat }}</strong>
      <label class="search"><Search/><input v-model="poseSearch" type="search" :placeholder="t('搜索姿势','Search poses')"></label>
    </div>
    <button class="list-item" :aria-pressed="!chosen?.pose" @click="send('seat_pose','')">
      <strong>{{ t('跟随曲库','Follow library') }}</strong><span>{{ p.track?.name }}</span>
    </button>
    <div class="results scroll">
      <p v-if="!poses?.length">{{ t('没有匹配的姿势','No matching poses') }}</p>
      <button v-for="pose in poses" :key="pose.id" class="list-item" :aria-pressed="chosen?.pose===pose.id" @click="send('seat_pose',pose.id)">
        {{ pose.name }}<span v-if="chosen?.pose===pose.id">{{ t('已指定','Assigned') }}</span>
      </button>
    </div>
  </fieldset>
  <fieldset v-else-if="!p.playing" class="picker" :disabled="p.busy">
    <div class="row tools">
      <button :aria-pressed="!virtual" @click="virtual=false">{{ t('附近舞者','Nearby') }}</button>
      <button :aria-pressed="virtual" @click="virtual=true">{{ t('召唤生物','Summon') }}</button>
      <label class="search"><Search/><input v-model="query" type="search" :placeholder="t('名称或编号','Name or ID')"></label>
      <button v-if="!virtual" :aria-label="t('刷新','Refresh')" @click="send('rescan')"><RefreshCw/></button>
    </div>
    <div v-if="!virtual" class="row choices">
      <button v-for="n in [5,10,20,30,50,100,Infinity]" :key="n" :aria-pressed="radius===n" @click="radius=n">{{ n===Infinity ? t('全部','All') : n+'m' }}</button>
    </div>
    <div class="row choices">
      <button :aria-pressed="!kind" @click="kind=''">{{ t('全部分类','All types') }}</button>
      <button v-for="k in kinds" :key="k" :aria-pressed="kind===k" @click="kind=k">{{ t(labels[k] || k,k) }}</button>
    </div>
    <div class="results scroll">
      <p v-if="!filtered.length">{{ p.scanError || t('没有匹配的舞者','No matching dancers') }}</p>
      <button v-for="r in filtered" :key="r.index" class="list-item" :disabled="!!r.reason || !!r.used" @click="send('assign',r.index)">
        <strong>{{ r.name }}</strong><small>{{ r.number?.toString().padStart(3,'0') }} {{ r.code }} {{ r.distance?.toFixed(1) }}{{ virtual ? '' : 'm' }} {{ r.addon ? t('扩展模组','Add-on') : '' }}</small>
        <span>{{ r.reason || (r.used ? t('席位 ','Seat ')+r.used : t('选入席位 ','Assign to ')+p.seat) }}</span>
      </button>
    </div>
  </fieldset>
</template>

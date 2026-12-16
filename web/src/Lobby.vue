<script setup lang="ts">
import { computed } from 'vue'
import { Radio } from 'lucide-vue-next'
import { t, title, layouts, type Player, type Command } from './player'
import Slider from './Slider.vue'
const props=defineProps<{ p:Player; send:Command }>()
const lobby=computed(()=>props.p.lobby)
const room=computed(()=>lobby.value?.room)
const edit=computed(()=>room.value?.phase==='open' && !props.p.playing)
function link(key:string, value?:unknown){return props.send('link',value,key)}
</script>

<template>
  <div v-if="lobby && !lobby.active" class="broadcast" aria-hidden="true">
    <svg class="art" viewBox="-240 -240 480 480">
      <circle v-for="i in 26" :key="i" :cx="(i-13)*3" cy="0" :r="38+i*6" fill="none" stroke="currentColor" :opacity="1-i/28"/>
    </svg>
    <Radio/>
  </div>
  <section>
    <h2>{{ t('同厅舞蹈','Lobby dances') }}</h2>
    <p v-if="lobby?.notice">{{ lobby.notice }}</p>
    <template v-if="lobby && !lobby.active">
      <p>{{ t('与同一大厅的猎人配对。开启后将通过 Steam 公开配对标记，并自动向同伴共享独舞进度。','Pair with hunters in this lobby. Enabling pairing advertises via Steam and shares solo playback with partners.') }}</p>
      <button class="primary" @click="link('open')">{{ t('开启配对','Pair') }}</button>
    </template>
  </section>
  <template v-if="lobby?.active">
    <div class="row choices">
      <button @click="link('close')">{{ t('关闭配对','Disconnect') }}</button>
      <button v-if="lobby.canCreate && !p.playing && p.track" class="primary" @click="link('create')">{{ t('建房','Create room') }} · {{ title(p.track) }}</button>
    </div>
    <template v-if="room">
      <h3>{{ room.title }}</h3>
      <div v-if="edit" class="row choices">
        <button v-for="(s,i) in p.stages" :key="i" :aria-pressed="room.stage===i+1" @click="link('plan',{stage:i+1})">{{ s.name }}</button>
      </div>
      <div v-if="edit" class="row choices">
        <button v-for="(name,i) in layouts()" :key="i" :aria-pressed="i+1===room.layout" @click="link('plan',{layout:i+1})">{{ name }}</button>
        <Slider :label="t('间距','Spacing')" :min=".5" :max="3" :step=".01" :value="room.spacing" :commit="value => link('plan',{spacing:value})"/>
      </div>
      <div v-for="(seat,i) in room.seats" :key="i" class="row choices">
        {{ i+1 }} · {{ seat.name }} · {{ seat.ready ? t('已准备','Ready') : t('待准备','Waiting') }}
        <button v-for="j in room.tracks" :key="j" :disabled="!edit" :aria-pressed="seat.track===j" @click="link('plan',{seat:i+1,track:j})">{{ t('动作轨','Track') }} {{ j }}</button>
      </div>
      <div class="row choices">
        <button v-if="edit" class="primary" @click="link('start')">{{ t('倒计时开播','Start in 3s') }}</button>
        <span v-if="room.seconds">{{ room.seconds.toFixed(1) }}s</span>
        <button @click="link('disband')">{{ t('解散房间','Disband') }}</button>
      </div>
    </template>
    <h3>{{ t('同伴','Partners') }}</h3>
    <p v-if="!lobby.peers?.length">{{ t('等待同伴开启配对…','Waiting for a partner…') }}</p>
    <div v-for="peer in lobby.peers" :key="peer.code">
      <div class="row choices">{{ peer.name }} · {{ peer.song || peer.phase }}
        <button v-if="peer.follow && !p.playing" @click="link('follow',peer.code)">{{ t('一键跟跳','Follow') }}</button>
        <button @click="link('remove',peer.code)">{{ t('移除','Remove') }}</button>
      </div>
      <template v-if="peer.invite">
        <h3>{{ peer.invite.title || t('缺少房间动作','Missing track') }} · {{ p.stages[peer.invite.stage-1]?.name }} · {{ layouts()[peer.invite.layout-1] }}</h3>
        <p v-for="(s,i) in peer.invite.seats" :key="i">{{ i+1 }} · {{ s.name }} · {{ t('动作轨','Track') }} {{ s.track }} · {{ s.ready ? t('已准备','Ready') : t('待准备','Waiting') }}</p>
        <div v-if="!peer.invite.started" class="row choices">
          <button :disabled="!peer.invite.canReady" @click="link('ready',peer.code)">{{ peer.invite.ready ? t('取消准备','Cancel') : t('入房准备','Ready') }}</button>
          <button @click="link('leave',peer.code)">{{ t('退出房间','Leave room') }}</button>
        </div>
      </template>
    </div>
    <h3 v-if="lobby.choices?.length">{{ t('手动互连','Manual pairing') }}</h3>
    <button v-for="c in lobby.choices" :key="c.code" class="list-item" @click="link('connect',c.code)">{{ c.name }} · {{ c.code }}<span>{{ t('连接','Connect') }}</span></button>
  </template>
</template>

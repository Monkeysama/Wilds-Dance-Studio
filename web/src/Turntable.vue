<script setup lang="ts">
import { computed } from 'vue'
import { source, type Player } from './player'
import StudioMark from './StudioMark.vue'

const props = defineProps<{ p: Player }>()
const live = computed(() => props.p.track?.pose ? undefined : props.p.playing)
const angle = computed(() => {
  const s = live.value
  return s ? 14 + 17 * Math.min(1, s.time / (s.duration || 1)) : 2
})
</script>

<template>
  <div class="turntable" :class="{ running:live && !live.paused && !live.recovery }" aria-hidden="true">
    <div class="platter">
      <div class="vinyl">
        <div class="label">
          <svg class="art" viewBox="0 0 180 180">
            <circle cx="90" cy="90" r="70" fill="none" stroke="currentColor" stroke-width="1.4"/>
            <StudioMark x="65" y="38" width="50" height="31"/>
            <path d="M27 90H63M117 90H153" stroke="currentColor" stroke-width="1.5"/>
            <circle cx="90" cy="90" r="14" fill="none" stroke="currentColor" stroke-width="2"/>
            <text v-if="p.track" x="91" y="128" class="label-source" text-anchor="middle">{{ source(p.track.source) }}</text>
            <path id="label-type" fill="none" d="M12 90A78 78 0 0 1 168 90"/>
            <path id="label-index" fill="none" d="M6 90A84 84 0 0 0 174 90"/>
            <text text-anchor="middle">
              <textPath href="#label-type" startOffset="50%">WILDS DANCE STUDIO</textPath>
              <textPath v-if="p.track && p.index" href="#label-index" startOffset="50%">{{ String(p.index).padStart(3,'0') }} / {{ String(p.rows.length).padStart(3,'0') }}</textPath>
            </text>
          </svg>
        </div>
        <i class="spindle"/>
      </div>
    </div>
    <svg class="art tonearm" viewBox="0 0 530 430">
      <defs>
        <linearGradient id="chrome">
          <stop stop-color="#56535a"/><stop offset=".12" stop-color="#a9a5a4"/><stop offset=".31" stop-color="#fcfaf5"/>
          <stop offset=".54" stop-color="#97989b"/><stop offset=".8" stop-color="#424349"/><stop offset="1" stop-color="#aaa7a1"/>
        </linearGradient>
        <linearGradient id="rubber" x2=".72" y2="1">
          <stop stop-color="#525357"/><stop offset=".45" stop-color="#222328"/><stop offset="1" stop-color="#090a0d"/>
        </linearGradient>
        <linearGradient id="brass" x2=".8" y2="1">
          <stop stop-color="#fff9ed"/><stop offset=".35" stop-color="#666369"/><stop offset=".76" stop-color="#c2c2bf"/><stop offset="1" stop-color="#44454b"/>
        </linearGradient>
      </defs>
      <g transform="translate(470 75)">
        <circle r="34" fill="#101116" stroke="#08090b" stroke-width="4"/>
        <circle r="30" fill="url(#rubber)" stroke="url(#brass)" stroke-width="2"/>
        <g class="pivot" :style="{transform:'rotate('+angle+'deg)'}">
          <rect x="-6" y="-59" width="12" height="210" fill="url(#chrome)"/>
          <rect x="-16" y="-60" width="32" height="29" rx="3" fill="url(#chrome)" stroke="#25252b"/>
          <path d="M-16 -54H16M-16 -50H16M-16 -46H16M-16 -42H16M-16 -38H16" stroke="#22222a" opacity=".65"/>
          <rect x="-5" y="53" width="10" height="108" fill="url(#chrome)"/>
          <rect x="-7" y="37" width="14" height="28" rx="2" fill="url(#rubber)" stroke="#151619"/>
          <path d="M-7 57H7M-7 60H7" stroke="#aaa9ab"/>
          <circle r="22" fill="url(#rubber)" stroke="#141516" stroke-width="2"/>
          <circle r="18" fill="none" stroke="url(#brass)" stroke-dasharray="1 3"/>
          <circle r="13" fill="url(#brass)" stroke="#101114"/>
          <circle r="9" fill="url(#rubber)" stroke="#35343a"/>
          <path d="M0 -9V-4" stroke="var(--accent)" stroke-width="2"/>
          <path d="M0 142V157Q0 175 -9 189L-23 211" fill="none" stroke="#37373b" stroke-width="10"/>
          <path d="M0 142V157Q0 175 -9 189L-23 211" fill="none" stroke="#a5a4a2" stroke-width="7"/>
          <path d="M-2 142V157Q-2 175 -11 189L-25 211" fill="none" stroke="#f5f0ea" stroke-width="2.4"/>
          <g transform="translate(-19 205) rotate(32)">
            <rect x="-7" y="-10" width="14" height="17" rx="2" fill="url(#chrome)"/>
            <rect x="-9" y="13" width="18" height="31" rx="2" fill="var(--accent)"/>
            <path d="M-7 1H7L12 21V39H-12V21Z" fill="url(#rubber)" stroke="#050609" stroke-width="1.5"/>
            <path d="M7 9L28 20L31 18" fill="none" stroke="#c0bcb6" stroke-width="3.5" stroke-linecap="round"/>
            <path d="M-7 3L-10 22V37M-6 2H6" stroke="#838283" fill="none"/>
            <circle cy="12" r="2" fill="url(#brass)"/><circle cy="24" r="2" fill="url(#brass)"/>
          </g>
        </g>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.turntable { position:relative; width:min(100%,58vh,610px); aspect-ratio:530/430; margin:auto; flex:none }
.platter { position:absolute; top:1%; left:2.25%; width:79.5%; aspect-ratio:1; border-radius:50%;
  background:conic-gradient(from 60deg,#0b0d12,#7c7d81 20%,#0a0b0f 40%,#4d5057 55%,#c3beb4 70%,#101115 90%);
  box-shadow:0 3px 0 #07080b,0 15px 22px -5px #000b,0 32px 50px -18px #000a }
.vinyl { position:absolute; inset:1.2%; border-radius:50%; border:2px solid #07080b;
  background:repeating-conic-gradient(from 40deg,#0c0d10,#16171a 7deg,#53535b 23deg,#1b1b1e 35deg,#090a0c 58deg,#15161a 100deg,#09090b 135deg,#333239 156deg,#0c0d10 180deg);
  box-shadow:inset 0 0 0 1px #56565b,inset 0 0 0 4px #111216 }
.vinyl::before,.vinyl::after { content:""; position:absolute; inset:2%; border-radius:50% }
.vinyl::before {
  background:repeating-radial-gradient(closest-side,#05060799 0 .6px,#ffffff10 .9px,#0003 1.7px,#05060770 2px),
    repeating-radial-gradient(closest-side,#0000 0 13%,#0008 13.4% 14.1%,#fff1 14.4%,#0000 15%);
}
.vinyl::after { inset:27%; background:conic-gradient(#0a0a0b,#222328 10%,#08090b 25%,#111113 50%,#262629 65%,#090a0b 75%,#0a0a0b);
  box-shadow:0 0 0 1px #000,0 0 0 2px #fff2,0 0 0 6px #0005 }
.label,.spindle { position:absolute; z-index:1; border-radius:50% }
.label { inset:30%; box-shadow:0 0 0 2px #040406; background:linear-gradient(135deg,#fff3,transparent 50%,#0002),var(--accent); animation:rotate-label 12s linear infinite paused }
.running .label { animation-play-state:running }
.label>svg { display:block; width:100%; color:#141318; fill:currentColor; font-size:10px; font-weight:800; letter-spacing:2px }
.label-source { font-size:14px; letter-spacing:3px; text-transform:uppercase }
.spindle { inset:48.2%; background:radial-gradient(circle at 34% 24%,white,#8f9095 48%,#38393f 65%,#b7b6b6); box-shadow:0 2px 3px 2px #000b }
.tonearm { position:absolute; inset:0; width:100%; filter:drop-shadow(3px 8px 4px #000b) }
.pivot { transition:transform .6s cubic-bezier(.22,.65,.26,1) }
@keyframes rotate-label { to { transform:rotate(1turn) } }
</style>

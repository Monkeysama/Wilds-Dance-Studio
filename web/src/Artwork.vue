<script setup lang="ts">
import { computed, useId } from 'vue'
const props = defineProps<{ stage: number; sleeve?: boolean }>()
const id = useId()
const colors = [
  ['#285788','#f6bb87','#fbf0d5','#162941'],
  ['#98b2bd','#fff0d1','#fffdf6','#536780'],
  ['#271751','#7170d5','#bcf4ff','#141233'],
  ['#54316b','#fd92ab','#fff1ce','#28183e'],
  ['#124c57','#f7c887','#ffebaa','#112e3d'],
  ['#0b193a','#395e99','#ffb86b','#0a1429'],
  ['#282659','#f37f78','#ffdda6','#17152e'],
  ['#653553','#ff9960','#ffedb1','#382335'],
  ['#9371c8','#ffb9c9','#ffefd7','#603e86'],
  ['#351947','#ea6243','#ffca71','#1e1231'],
  ['#763f76','#f8896d','#fff099','#4d2649'],
  ['#111f54','#507dbb','#d9feff','#111936']
]
const ink = computed(() => props.sleeve ? ['#20244e','#ff6754','#ffe5a9','#10172c'] : colors[props.stage-1])
const city = computed(() => props.sleeve || [5,7,9,10].includes(props.stage))
const arches = computed(() => !props.sleeve && [2,8,11,12].includes(props.stage))
const moon = computed(() => props.sleeve ? [186,141,67] : [
  [96,135,26],[176,136,45],[245,116,17],[200,150,43],[100,122,20],[191,167,88],
  [93,147,36],[158,183,44],[126,132,24],[216,128,39],[226,158,51],[137,126,29]
][props.stage-1])
</script>

<template>
  <svg class="art" viewBox="0 0 320 320" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <defs>
      <linearGradient :id="id+'sky'" x2="0" y2="1">
        <stop :stop-color="ink[0]"/><stop offset=".62" :stop-color="ink[1]"/>
        <stop offset=".76" :stop-color="ink[1]"/><stop offset="1" :stop-color="ink[3]"/>
      </linearGradient>
      <pattern :id="id+'windows'" width="6" height="7" patternUnits="userSpaceOnUse">
        <rect width="6" height="7" :fill="ink[3]"/><path d="M1 2h2" :stroke="ink[2]" stroke-opacity=".58"/>
      </pattern>
      <path :id="id+'star'" d="M0-9Q.3-.3 7 0Q.3.3 0 9Q-.3.3-7 0Q-.3-.3 0-9" :fill="ink[2]"/>
      <g :id="id+'pine'" :fill="ink[3]"><path d="M0 0l-6 25h3l-7 16h4l-7 15h26l-7-15h4L3 25h3Z"/></g>
      <g :id="id+'flower'">
        <ellipse v-for="n in 5" :key="n" cx="0" cy="4.5" rx="3.4" ry="5.6" :transform="'rotate('+72*n+')'"/>
        <circle r="2" :fill="ink[1]"/>
      </g>
      <g :id="id+'tower'" :fill="ink[3]">
        <path d="M-17 0v-68L0-98l17 30V0Z"/>
        <g v-for="i in 3" :key="i" :transform="'translate(0 '+(-i*19-6)+')'">
          <path d="M-29-13Q-13-12 0-30Q13-12 29-13L17-8H-17Z"/>
          <path d="M-10-5h4v6h-4zM-2-5h4v6h-4zM6-5h4v6H6z" :fill="ink[2]"/>
        </g>
      </g>
    </defs>
    <path d="M0 0h320v320H0z" :fill="'url(#'+id+'sky)'"/>
    <g :fill="ink[2]">
      <circle v-for="i in 54" :key="i" :cx="(i*149)%320" :cy="(i*i*47)%154" :r=".4+(i%4)*.18" opacity=".74"/>
      <circle :cx="moon[0]" :cy="moon[1]" :r="moon[2]"/>
      <circle :cx="moon[0]" :cy="moon[1]" :r="moon[2]+7" fill="none" :stroke="ink[2]" stroke-width=".6" opacity=".72"/>
      <circle v-if="stage===6 && !sleeve" cx="184" cy="162" r="85" :fill="ink[3]"/>
      <use v-for="i in 7" :key="'s'+i" :href="'#'+id+'star'" :x="(i*171+53)%307" :y="(i*339)%127+28"/>
      <path opacity=".62" d="M49 106l53-19-21 9ZM20 112l72-25-51 20ZM240 70l69-27-53 23Z"/>
    </g>
    <path :fill="ink[1]" d="M195 125l42-2 12-4 26-1 6-3 39 3v10zM0 144l50-3 27-6h29l25 3 38 1-49 4-66 3H0zM149 166l72-4 17-3 50 2-34 4z" opacity=".87"/>
    <path :fill="ink[0]" opacity=".48" d="M0 176l47-24 17 2 25-9 58 36 14-3 25 11 49-22 19 2 37-21 29 6v52H0Z"/>
    <path :fill="ink[3]" opacity=".63" d="M0 174l21-13 31 12 12-2 23 9 18 1 41 13 49-5 37-6 21-12 18 1 49-18v51H0Z"/>
    <g v-if="city" :fill="ink[3]">
      <rect v-for="i in 28" :key="i" :x="i*12-14" :y="202-(i*83)%27-Math.abs(14-i)*2"
        width="13" height="62" :fill="i%3 ? ink[3] : 'url(#'+id+'windows)'"/>
      <g v-if="stage===5 && !sleeve">
        <use :href="'#'+id+'tower'" transform="translate(49 192) scale(.79)"/>
        <use :href="'#'+id+'tower'" transform="translate(229 194) scale(1.16)"/>
        <use :href="'#'+id+'tower'" transform="translate(283 189) scale(.68)"/>
      </g>
      <g v-else-if="stage===10 && !sleeve">
        <path d="M0 210V161h18v-30l13-34 13 34v23h12v-34l19-51 18 51v43h17v-16l10-28 10 28v51h154v-72l13-33 14 33v85Z"/>
        <path v-for="n in 6" :key="n" :d="'M'+(62+n%3*10)+' '+(125+Math.floor(n/3)*20)+'v11'" :stroke="ink[2]" stroke-width="4"/>
        <path d="M144 117q10-2 19 7q6-13 17-14l-13 15-1 8-8-5Zm90 12q8-1 14 5q4-9 13-9l-12 15Z"/>
      </g>
      <path v-else d="M244 195v-18l5-9 6-26 1-24 2 24 6 26 5 9v18h-4l-8-17-9 17ZM35 171v-40h20v40M43 131v-12h2v12"/>
    </g>
    <path d="M0 201h320v82H0z" :fill="'url(#'+id+'sky)'"/>
    <g :fill="ink[2]" :transform="'translate('+(moon[0]-186)+' 0)'">
      <rect v-for="i in 24" :key="i" :x="150+(i*43)%52" :y="201+i*2.8" :width="(i*71)%58+4" :height="i%3*.8+.4" opacity=".77"/>
    </g>
    <g :fill="ink[3]">
      <path d="M0 200h320v4H0ZM0 213l90 14 40 12-74 5 91 12 20 18 43-18 21-7 89-22v93H0ZM0 225h320v4H0Z"/>
      <path v-if="stage===4" d="M45 228q115-98 230 0h-12q-103-72-206 0z"/>
      <path v-else d="M49 226h7v40h-7zM120 226h7v40h-7zM191 226h7v43h-7zM262 226h7v40h-7z"/>
      <g v-if="!city && !arches && stage===1">
        <use v-for="i in 11" :key="i" :href="'#'+id+'pine'" :x="i%2===0 ? i*6 : 320-i*6" :y="155+(i*7)%16"/>
      </g>
    </g>
    <g v-if="arches" fill="none" :stroke="ink[3]">
      <path d="M-9 261V105Q28 42 64 105V271M64 271V119C64 10 257 10 257 119V271M257 271V105Q292 42 330 105V271" stroke-width="13"/>
      <path d="M77 271V119C77 26 244 26 244 119V271M0 244h320M0 249h320" stroke-width="2"/>
      <path v-if="stage===11" d="M160 53v188M0 135h320" stroke-width="6"/>
    </g>
    <g v-if="sleeve || stage===7" :stroke="ink[3]" fill="none">
      <path d="M-8 65Q76 121 326 109M-8 74Q84 124 324 107M-5 96Q72 123 327 143M-8 59Q96 97 342 92" stroke-width="1.25"/>
      <path d="M38 257L58 61M259 254l8-164" stroke-width="5"/>
      <path d="M32 79l48 4M36 88l39 3M247 103l40 2M247 109l40 3" stroke-width="3.2"/>
      <path d="M42 78v-8m30 12v-8m179 28v-7m28 9v-7" stroke-width="3"/>
    </g>
    <g v-if="stage===3 && !sleeve">
      <path v-for="i in 14" :key="i" :d="'M'+(i*137%350)+' '+(i*49%100+83)+'l115-58'" :stroke="ink[2]" :stroke-width="i%3===1?1.6:.6"/>
      <rect v-for="i in 54" :key="'e'+i" :x="i*6-6" y="0" width="4" :height="10+Math.abs(Math.sin(i*.43))*33+13*Math.cos(i*1.8)" transform="translate(0 200) scale(1 -1)" fill="#7ff6ff" opacity=".78"/>
    </g>
    <g v-if="stage===6 || (sleeve && stage===3)" fill="none" :stroke="ink[2]" transform="rotate(-19 174 140)">
      <path v-for="i in 3" :key="i" :d="'M7 '+(151+i*3)+'q180 65 330 -12'" stroke-width="1.3"/>
      <circle cx="64" cy="156" r="18" :fill="ink[3]"/>
    </g>
    <g v-if="!sleeve && [4,8,12].includes(stage)">
      <path d="M-3 83Q20 106 78 101T162 67M26 96Q76 121 132 115M303 75Q284 123 220 100" fill="none" :stroke="ink[3]" stroke-width="5"/>
      <use v-for="i in 45" :key="i" :href="'#'+id+'flower'"
        :x="i*97%149+(i%3===1 ? 218 : 0)" :y="79+i*29%53" :fill="i%2===0 ? ink[2] : ink[1]"/>
      <path v-for="i in 20" :key="'p'+i" :d="'M'+(i*149%316)+' '+(127+i*17%85)+'q-6 0-8 6q7 0 8-6'" :fill="ink[2]"/>
    </g>
    <g v-if="stage===9 && !sleeve" fill="#ffdbbd" :stroke="ink[3]" stroke-width="2.5">
      <circle v-for="x in [124,197]" :key="x" :cx="x" cy="132" r="21"/>
      <ellipse cx="160" cy="167" rx="52" ry="46"/>
      <g :fill="ink[3]"><circle cx="138" cy="163" r="3"/><circle cx="182" cy="163" r="3"/><path d="M153 173q7-6 14 0l-7 7Z"/></g>
      <path d="M160 180q-7 10-12 2m12-2q7 10 12 2" fill="none"/>
      <path d="M159 208l-26-14v32l26-12 27 12v-32Z" fill="#ec638c"/>
    </g>
    <g v-if="(stage===2 || stage===11) && !sleeve" :stroke="ink[2]">
      <path v-for="i in 6" :key="i" :d="'M'+(i*47-7)+' 57v'+(44+i*57%65)" stroke-width="2"/>
      <circle v-for="i in 6" :key="'b'+i" :cx="i*47-7" :cy="101+i*57%65" r="7" :fill="ink[2]"/>
    </g>
    <g v-if="stage===5 || stage===9 || stage===10 || stage===7">
      <path d="M-4 74Q135 167 324 81" fill="none" :stroke="ink[3]" stroke-width="2"/>
      <ellipse v-for="i in 12" :key="i" :cx="i*26-10" :cy="89+40*Math.sin(i/13*Math.PI)" :rx="stage===7 ? 2.3 : 6" :ry="stage===7 ? 3 : 9" :fill="ink[2]"/>
    </g>
    <g v-if="sleeve" fill="#ffefcc">
      <path d="M18 19h27v3H18zm0 6h17v2H18zm246 0h36v2h-36z"/>
      <text x="17" y="290" font-size="29" font-style="italic" font-weight="900" letter-spacing="-1">WILDS</text>
      <text x="20" y="304" font-size="8.4" letter-spacing="2.4">DANCE STUDIO</text>
      <path v-for="i in 22" :key="i" :d="'M'+(244+i*2.6)+' 281v19'" :stroke-width="i%3+.45" stroke="#ffefcc"/>
    </g>
  </svg>
</template>

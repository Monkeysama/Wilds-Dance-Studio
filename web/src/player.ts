import { computed, onMounted, onUnmounted, shallowRef, watch } from 'vue'
import { createEmbeddedTransport, createReffClient, installInputFocusReporter, type ReffPluginLayout } from '../../.deps/reff/web/sdk'

type Language = 'zh' | 'en'
export const reffLanguage = shallowRef<Language>('zh')
const state = shallowRef<Player>()
// Switch the controls and the translated game data in the same render.
export const language = computed(() => state.value?.lang ?? reffLanguage.value)
export const t = (zh: string, en: string) => language.value === 'zh' ? zh : en
export const layouts = () => [t('横排','Row'),t('纵列','Column'),t('三角','Triangle'),t('环形','Circle')]
export const source = (i: number) => ['',t('全部','All'),'VMD','Unity',t('姿势','Poses'),
  t('收藏','Favorites'),t('最近','Recent'),t('播放列表','Playlist')][i]

export interface Row { name: string; source: number }
export interface Track extends Row {
  id: string
  music?: string; camera?: string; motion?: string; reference?: string
  pose: boolean; expression: boolean; background: boolean; tracks?: number
  credits?: { motion_author?: string; camera_author?: string; original_credit?: string }
  favorite: boolean; listed: boolean
}
export interface Room {
  title?: string; phase: string; stage: number; layout: number; spacing: number; tracks: number
  seats: { name: string; ready: boolean; track: number }[]
  seconds?: number; started?: boolean; ready?: boolean; canReady?: boolean
}
interface Partner { name: string; code: string; phase: string; song?: string; follow?: boolean; invite?: Room }
interface Person {
  index: number; name: string; code: string; kind: string; reason?: string; used?: number
  number?: number; distance?: number; addon?: boolean
}
interface Stage {name: string; description: string}
export interface Player {
  lang: Language
  revision: number; total: number; query: string; index: number; group: number
  track?: Track; stage: number; stages: Stage[]; lightMax: number; rows: Row[]
  busy: boolean; importing: boolean; status: string; audio: boolean; canClean: boolean
  playing?: {time:number; first:number; last:number; frame:number; frames:number; duration:number
    paused:boolean; recovery:boolean; follow:boolean; room:boolean}
  adjust?: {id:string; model:string; at:number; shot:number; fov:number; pin?:number; enabled:boolean
    values:Record<string,number>; terrain?:number}
  pose?: Record<string, number>
  bindings?: Record<'mod'|'kbd'|'pad',string[]>
  settings: Record<string, boolean|number|string> & { order:number; speed:number; midnight:boolean; reff_language:Language|'auto' }
  song?: Record<string, boolean|number> & {volume:number}
  seat: number; layout: number; spacing: number; distinct?: boolean; original?: boolean
  seats: {seat:number;kind?:string;name?:string;x?:number;y?:number;z?:number;angle?:number;pose?:string}[]
  poseGroup?: boolean; poses?: {id:string;name:string}[]
  people?: Person[]; scanError?: string; virtual?: boolean
  link: boolean; lobby?: {active:boolean; notice?:string; canCreate?:boolean; room?:Room
    peers?:Partner[]; choices?:Partner[]}
  errors?: string[]; warning?: string; hidden?: boolean
}
export type Command = (cmd: string, value?: unknown, key?: string) => Promise<void>

export function title(row: Row) {
  return row.name.replace(/^\[VMD\] /,'').replace(/^KPOP \d+ .*? - /,'')
}
export function artist(row: Row) {
  return row.name.match(/^KPOP \d+ (.*?) - /)?.[1]
}
export function time(seconds: number) {
  const n = Math.max(0, Math.floor(seconds))
  return Math.floor(n/60) + ':' + String(n%60).padStart(2,'0')
}

export function useStudio() {
  const client = createReffClient(createEmbeddedTransport())
  const dispose = installInputFocusReporter(client)
  const tab = shallowRef('library')
  const virtual = shallowRef(false)
  const error = shallowRef('')
  let stopped = false
  let timer = 0
  let queue = Promise.resolve()
  let waitingForPlay = false
  let disconnected = false
  function request(cmd?: string, value?: unknown, key?: string) {
    window.clearTimeout(timer)
    const view = { tab: tab.value, virtual: virtual.value }
    queue = queue.then(async () => {
      if (stopped) return
      const prev = state.value
      let delay = 850
      try {
        const next = await client.call<Player>(cmd ? 'monkeysama.wds.action' : 'monkeysama.wds.state', {
          cmd, value, key, lang: reffLanguage.value, ...view,
          language: disconnected ? undefined : prev?.lang,
          revision: prev?.revision, poseRevision: prev?.poses ? prev.revision : undefined
        })
        if (next.hidden) { waitingForPlay = false; return }
        next.rows = Array.isArray(next.rows) ? next.rows : next.rows ? [] : prev?.rows ?? []
        next.stages ??= prev?.stages ?? []
        if (!Array.isArray(next.seats)) next.seats = []
        if (next.poseGroup && !Array.isArray(next.poses)) next.poses = prev?.poses ?? []
        if (!Array.isArray(next.people)) next.people = []
        if (cmd || disconnected || prev?.lang !== next.lang) error.value = next.warning || ''
        disconnected = false
        state.value = next
        if (cmd === 'Play' || key === 'follow') waitingForPlay = next.busy || !!next.playing
        if (!next.busy && waitingForPlay) {
          waitingForPlay = false
          if (next.playing && !next.playing.recovery) await client.call('ui.close')
        }
        delay = next.busy ? 85 : next.playing && !next.playing.paused ? 180
          : tab.value === 'link' || next.importing ? 400 : 900
      } catch (e) {
        waitingForPlay = false
        disconnected = true
        const { code, message } = e as Error & { code?: string }
        error.value = code === 'HOST_DISCONNECTED' ? t('与 REFF 的连接已断开，正在重试…','Disconnected from REFF. Retrying…')
          : code === 'METHOD_NOT_FOUND' || code === 'NOT_READY' ? t('等待播放器脚本加载…','Waiting for the player script…')
          : message
      } finally {
        window.clearTimeout(timer)
        if (!stopped) timer = window.setTimeout(request, delay)
      }
    })
    return queue
  }
  watch([tab, virtual, reffLanguage], () => request())
  onMounted(async () => {
    try {
      const layout = await client.call<ReffPluginLayout>('ui.layout.get')
      if (layout.override !== 0) await client.call('ui.layout.set', { padding: 0 })
    } catch (cause) {
      console.warn('[WDS] REFF layout', cause)
    }
    request()
  })
  onUnmounted(() => {
    stopped = true
    window.clearTimeout(timer)
    dispose()
    client.dispose()
  })
  return { state, tab, virtual, error, send: request }
}

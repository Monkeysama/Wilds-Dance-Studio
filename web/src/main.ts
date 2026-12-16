import { createApp } from 'vue'
import { installReffUi } from '@reff/ui'
import { reffLanguage } from './player'
import App from './App.vue'
import './studio.css'

function preferences(event: Event) {
  reffLanguage.value = (event as CustomEvent).detail.language === 'en-US' ? 'en' : 'zh'
}
window.addEventListener('reff:preferences-changed', preferences)
const app = installReffUi(createApp(App))
app.mount('#app')
window.addEventListener('pagehide', () => {
  window.removeEventListener('reff:preferences-changed', preferences)
  app.unmount()
}, { once: true })

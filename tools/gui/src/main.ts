import { createApp } from 'vue'
import App from './ui/App.vue'
import { router } from './ui/router'
import { modelServiceKey } from './ui/keys'
import { makeModelService } from './application/ModelService'
import { makeHttpModelRepository } from './adapters/http/HttpModelRepository'
import './ui/diagram-types'
import './ui/styles/shared.css'
import { applyThemeChoice, readThemeChoice } from './ui/lib/themePreference'
import { installSameOriginRules } from './adapters/http/sameOriginRequests'
import { LOGIN_PATH } from './ui/composables/useAccess'

// Before anything requests: every state-changing request to this origin carries the request header, and
// a 401 from the API takes the reader to the login page with the address they were on.
installSameOriginRules(() => {
  if (window.location.pathname !== LOGIN_PATH) {
    const next = encodeURIComponent(window.location.pathname + window.location.search)
    window.location.assign(`${LOGIN_PATH}?next=${next}`)
  }
})

// Before the first paint, so a reader who chose a theme never sees the other one flash.
applyThemeChoice(readThemeChoice())

const app = createApp(App)
app.use(router)
app.provide(modelServiceKey, makeModelService(makeHttpModelRepository()))
app.mount('#app')

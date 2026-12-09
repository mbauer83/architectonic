import { createApp } from 'vue'
import App from './ui/App.vue'
import { router } from './ui/router'
import { modelServiceKey, reviewRepositoryKey } from './ui/keys'
import { makeModelService } from './application/ModelService'
import { makeHttpModelRepository } from './adapters/http/HttpModelRepository'
import { makeHttpReviewRepository } from './adapters/http/HttpReviewRepository'
import './ui/diagram-types'
import './ui/styles/shared.css'
import { applyThemeChoice, readThemeChoice } from './ui/lib/themePreference'
import { installSameOriginRules } from './adapters/http/sameOriginRequests'
import { LOGIN_PATH, noteRefusal } from './ui/composables/useAccess'
import { engagementBase, withoutEngagement } from './adapters/http/apiAddress'

// Before anything requests: every state-changing request to this origin carries the request header, and
// a 401 from the API takes the reader to the login page with the address they were on, and a refused
// action re-reads what the reader may do.
installSameOriginRules(() => {
  // Within the page's engagement: the login page is the router's, and so is where it returns to.
  const path = withoutEngagement(window.location.pathname)
  if (path !== LOGIN_PATH) {
    const next = encodeURIComponent(path + window.location.search)
    window.location.assign(`${engagementBase()}${LOGIN_PATH}?next=${next}&reason=ended`)
  }
}, noteRefusal)

// Before the first paint, so a reader who chose a theme never sees the other one flash.
applyThemeChoice(readThemeChoice())

const app = createApp(App)
app.use(router)
app.provide(modelServiceKey, makeModelService(makeHttpModelRepository()))
app.provide(reviewRepositoryKey, makeHttpReviewRepository())
app.mount('#app')

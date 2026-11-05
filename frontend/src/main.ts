import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import './design-system/tokens.css'
import './design-system/animations.css'
import './style.css'
import './knowledge.css'
import './premium.css'

createApp(App).use(router).mount('#app')

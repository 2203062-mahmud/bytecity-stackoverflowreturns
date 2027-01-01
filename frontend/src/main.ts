import { createApp } from 'vue'
import App from './App.vue'
import { createAppRouter } from './router'
import './styles/fonts.css'
import './styles/tokens.css'
import './styles/base.css'
import './styles/legacy.css'

createApp(App).use(createAppRouter()).mount('#app')

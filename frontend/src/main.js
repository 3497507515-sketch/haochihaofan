import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import { vReveal } from './reveal'

document.documentElement.classList.add('js')
createApp(App).directive('reveal', vReveal).mount('#app')

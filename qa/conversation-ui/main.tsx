import {StrictMode} from 'react'
import {createRoot} from 'react-dom/client'
import '../../src/index.css'
import '../../src/App.css'
import '../../src/Integration.css'
import './demo.css'
import {Demo} from './demo'

createRoot(document.getElementById('conversation-demo')!).render(<StrictMode><Demo/></StrictMode>)

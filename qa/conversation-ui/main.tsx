import {StrictMode} from 'react'
import {createRoot} from 'react-dom/client'
import '../../src/styles/index.css'
import '../../src/styles/app.css'
import '../../src/styles/integration.css'
import './demo.css'
import {Demo} from './demo'

createRoot(document.getElementById('conversation-demo')!).render(<StrictMode><Demo/></StrictMode>)

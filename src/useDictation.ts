import { useCallback, useEffect, useRef, useState } from 'react'

type Recognition = {
  lang: string
  continuous: boolean
  interimResults: boolean
  start(): void
  stop(): void
  abort(): void
  onstart(): void
  onend(): void
  onerror(event: {error:string}): void
  onresult(event: {results:ArrayLike<{0:{transcript:string}}> }): void
}
type Constructor = new () => Recognition
const browser = window as Window & {SpeechRecognition?:Constructor; webkitSpeechRecognition?:Constructor}
const Speech = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
const errors:Record<string,string> = {
  'not-allowed':'Разрешите доступ к микрофону для этого сайта в настройках браузера и системы.',
  'service-not-allowed':'Браузер заблокировал распознавание речи. Проверьте разрешения сайта.',
  'no-speech':'Речь не слышна. Проверьте микрофон и попробуйте ещё раз.',
  'audio-capture':'Микрофон недоступен. Проверьте выбранное устройство ввода.',
  'network':'Сервис распознавания недоступен. Проверьте подключение к сети.',
  'language-not-supported':'Этот браузер не поддерживает диктовку на русском языке.',
}
type Phase = 'idle' | 'starting' | 'listening' | 'stopping'

export function useDictation(busy:boolean,input:string, apply:(text:string)=>void) {
  const [phase,setPhase]=useState<Phase>('idle')
  const [message,setMessage]=useState('')
  const [preview,setPreview]=useState('')
  const session=useRef<Recognition | null>(null)
  const timer=useRef<number | undefined>(undefined)
  const active=phase!=='idle'

  const discard=useCallback(()=>{
    const rec=session.current
    session.current=null
    window.clearTimeout(timer.current)
    rec?.abort()
  },[])
  const cancel=useCallback(()=>{
    discard()
    setPhase('idle')
    setPreview('')
    setMessage('')
  },[discard])
  useEffect(()=>{
    if(busy && session.current)cancel()
  },[busy,cancel])
  useEffect(()=>{
    function hide(){if(document.hidden)cancel()}
    function escape(e:KeyboardEvent){if(e.key==='Escape')cancel()}
    document.addEventListener('visibilitychange',hide)
    window.addEventListener('keydown',escape)
    window.addEventListener('pagehide',cancel)
    return ()=>{
      document.removeEventListener('visibilitychange',hide)
      window.removeEventListener('keydown',escape)
      window.removeEventListener('pagehide',cancel)
      discard()
    }
  },[cancel,discard])

  function start(){
    if(!Speech || session.current)return
    if(input.length>=4000){setMessage('В сообщении уже 4000 символов. Сократите текст.');return}
    setMessage('')
    setPhase('starting')
    try{
      const rec=new Speech()
      session.current=rec
      rec.lang='ru-RU'
      rec.continuous=true
      rec.interimResults=true
      let draft=''
      let truncated=false
      rec.onstart=()=>{
        if(session.current===rec)setPhase('listening')
      }
      rec.onresult=({results})=>{
        if(session.current!==rec)return
        // Каждый ответ содержит и прошлые фразы, и текущую гипотезу.
        const words=Array.from(results,r=>r[0].transcript.trim()).filter(Boolean).join(' ')
        const full=words ? [input.trimEnd(),words].filter(Boolean).join(' ') : ''
        draft=full.slice(0,4000)
        truncated=full.length>4000
        setPreview(draft)
      }
      function finish(error?:string){
        if(session.current!==rec)return
        session.current=null
        window.clearTimeout(timer.current)
        setPhase('idle')
        setPreview('')
        if(draft)apply(draft)
        setMessage([error,truncated?'Текст обрезан до 4000 символов.':'',
          !error && !draft ? errors['no-speech'] : ''].filter(Boolean).join(' '))
      }
      rec.onerror=({error})=>finish(errors[error] || 'Диктовка прервалась. Попробуйте ещё раз.')
      rec.onend=()=>finish()
      rec.start()
    }catch{
      cancel()
      setMessage('Не получилось начать диктовку. Проверьте доступ к микрофону.')
    }
  }

  function stop(){
    const rec=session.current
    if(!rec)return
    setPhase('stopping')
    // Некоторые браузеры не присылают onend после остановки.
    const fallback=()=>{
      if(session.current!==rec)return
      rec.onend()
      rec.abort()
    }
    timer.current=window.setTimeout(fallback,3000)
    try{rec.stop()}catch{fallback()}
  }
  return {supported:!!Speech,phase,active,preview,message,start,stop,cancel}
}

// Only injected into the two opaque-origin review frames. Never stored in a site.
;(() => {
  const send = payload => parent.postMessage({channel:'compare', ...payload}, location.origin)
  const sheet = document.createElement('style')
  document.head.append(sheet)
  let nodes=[], active=0, expected=null, ticking=false
  const maxY = () => Math.max(0,document.documentElement.scrollHeight-innerHeight)
  function paint(enabled, right){
    sheet.textContent=enabled ? [
      '@keyframes reviewPulseBefore {',
      '  0%, 100% { outline-color:#6b0000; outline-width:4px; outline-offset:3px; box-shadow:0 0 0 4px rgba(107,0,0,.65), 0 0 10px 2px rgba(107,0,0,.55); }',
      '  50% { outline-color:#ff2424; outline-width:6px; outline-offset:5px; box-shadow:0 0 0 10px rgba(255,36,36,.65), 0 0 28px 8px rgba(255,36,36,.95); }',
      '}',
      '@keyframes reviewPulseAfter {',
      '  0%, 100% { outline-color:#064e3b; outline-width:4px; outline-offset:3px; box-shadow:0 0 0 4px rgba(6,78,59,.65), 0 0 10px 2px rgba(6,78,59,.55); }',
      '  50% { outline-color:#00ff66; outline-width:6px; outline-offset:5px; box-shadow:0 0 0 10px rgba(0,255,102,.65), 0 0 28px 8px rgba(0,255,102,.95); }',
      '}',
      'html body [data-review-mark]:not([data-review-current]) { outline:3px dashed '+(right?'#00cc55':'#cc1111')+'; outline-offset:4px; box-shadow:0 0 0 4px '+(right?'rgba(0,204,85,.35)':'rgba(204,17,17,.35)')+'; }',
      'html body [data-review-current] { outline-style:solid; outline-width:4px; outline-offset:3px; outline-color:'+(right?'#00ff66':'#ff2424')+'; animation:'+(right?'reviewPulseAfter':'reviewPulseBefore')+' 1.1s ease-in-out infinite; z-index:9999; }'
    ].join('\n') : ''
  }
  document.addEventListener('click', e => {
    const link = e.target && e.target.closest ? e.target.closest('a[href]') : null
    if (!link) return
    const raw = (link.getAttribute('href') || '').trim()
    if (!raw || raw.startsWith('#') || /^(mailto:|tel:|javascript:)/i.test(raw)) return
    let target, baseOrigin
    try {
      target = new URL(raw, location.href)
      baseOrigin = new URL(location.href).origin
    } catch { return }
    if (target.origin !== baseOrigin) return
    const match = target.pathname.match(/\/preview\/(?:live|staging)\/[^/]+\/(.*)$/)
    if (!match) return
    e.preventDefault()
    const qs = new URLSearchParams(target.search)
    qs.delete('compare')
    const query = qs.toString()
    const pageRef = match[1] + (query ? '?' + query : '') + (target.hash || '')
    send({navigate: pageRef})
  }, true)
  function focus(index, jump){
    for(const node of nodes)node.removeAttribute('data-review-current')
    active=index
    const node=nodes[index]
    if(!node)return
    node.setAttribute('data-review-current','')
    if(jump){
      node.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})
      expected=scrollY
    }
  }
  addEventListener('message', e=>{
    if(e.source!==parent || e.origin!==location.origin || e.data?.channel!=='compare')return
    const data=e.data
    if(data.action==='init'){
      nodes=[]
      for(const selector of data.selectors){
        for(const node of document.querySelectorAll(selector)){
          const mark=data.next ? node.nextElementSibling : node
          if(mark && !nodes.includes(mark))nodes.push(mark)
          if(nodes.length>=1500)break
        }
      }
      nodes.forEach(node=>node.setAttribute('data-review-mark',''))
      paint(data.enabled,data.right)
      focus(data.index,false)
      send({count:nodes.length})
    }else if(data.action==='highlight')paint(data.enabled,data.right)
    else if(data.action==='focus')focus(data.index,true)
    else if(data.action==='scroll' && Number.isFinite(data.ratio)){
      const y=Math.round(maxY()*Math.min(1,Math.max(0,data.ratio)))
      scrollTo({top:y,behavior:'instant'})
      expected=scrollY
    }
  })
  addEventListener('scroll',()=>{
    if(ticking)return
    ticking=true
    requestAnimationFrame(()=>{
      ticking=false
      if(expected!==null && Math.abs(scrollY-expected)<1){expected=null;return}
      expected=null
      if(maxY())send({ratio:scrollY/maxY()})
    })
  },{passive:true})
})()

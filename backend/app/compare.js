// Only injected into the two opaque-origin review frames. Never stored in a site.
;(() => {
  const send = payload => parent.postMessage({channel:'compare', ...payload}, location.origin)
  const sheet = document.createElement('style')
  document.head.append(sheet)
  let nodes=[], active=0, expected=null, ticking=false
  const maxY = () => Math.max(0,document.documentElement.scrollHeight-innerHeight)
  function paint(enabled, right){
    sheet.textContent=enabled ? [
      '[data-review-mark] {outline:2px dashed '+(right?'#068365':'#c05617')+' !important;outline-offset:2px!important}',
      '[data-review-current] {outline-style:solid!important;box-shadow:0 0 0 5px '+(right?'#27c79755':'#f18d4555')+' !important}'
    ].join('\n') : ''
  }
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

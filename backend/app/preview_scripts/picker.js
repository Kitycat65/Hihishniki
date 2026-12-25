// Only the temporary, sandboxed live preview receives this script.
;(() => {
  const send = payload => parent.postMessage({channel:'visual', ...payload}, location.origin)
  const sheet = document.createElement('style')
  const queuedStyle = document.createElement('style')
  const preview = document.createElement('style')
  sheet.textContent = `
    [data-pick] { cursor:crosshair !important; outline-offset:3px; }
    [data-scope] { outline:2px dashed #df7917; }
    [data-pick]:not([data-page-frame]):is(:hover, :focus-visible) { outline:2px dashed #e37009 !important; }
    [data-chosen]:not([data-page-frame]) { outline:2px solid #f58210 !important; }
    [data-queued]:not([data-page-frame]):not([data-chosen]) { outline:2px solid #16a34a !important; box-shadow:0 0 0 4px rgba(22,163,74,.22) !important; }
    [data-copy-chosen]:not([data-page-frame]) { outline:2px solid #f58210 !important; box-shadow:0 0 0 4px rgba(245,130,16,.24) !important; }
    [data-copy-hover]:not([data-page-frame]) { outline:3px solid #0ea5e9 !important; outline-offset:4px !important; box-shadow:0 0 0 6px rgba(14,165,233,.28) !important; }
    [data-move] [data-pick] { cursor:grab !important; touch-action:none; user-select:none; outline:1px dashed #d88a4088; }
    [data-move] [data-chosen] { outline:2px solid #f58210; }
    [data-move] [data-dragging] { outline:3px solid #f58210 !important; outline-offset:3px; box-shadow:0 4px 12px #ae530933; }
    [data-grabbing], [data-grabbing] [data-pick] { cursor:grabbing !important; }
    [data-insert-mode] [data-pick] { outline:2px dashed #22c55e88; cursor:cell !important; }
    [data-insert-mode] [data-chosen] { outline:3px solid #22c55e !important; box-shadow:0 0 0 4px rgba(34,197,94,.25) !important; }
    [data-inline-edit] { cursor:text !important; outline:2px solid #ff9d24 !important; outline-offset:4px !important; box-shadow:0 0 0 4px rgba(255,157,36,.28) !important; user-select:text !important; -webkit-user-select:text !important; }
    @media (prefers-reduced-motion:no-preference) {
      [data-pick] { transition:background-color .15s, color .15s, box-shadow .15s, outline-offset .15s }
      [data-pick]:hover { outline-offset:5px }
    }`
  document.head.append(sheet, queuedStyle, preview)
  // Measure the solid colours of the training pages after transitions settle.
  function luminance(rgb) {
    const [r,g,b] = rgb.match(/\d+/g).slice(0,3).map(n=>{
      const c=Number(n)/255
      return c<=0.04045 ? c/12.92 : ((c+0.055)/1.055)**2.4
    })
    return .2126*r + .7152*g + .0722*b
  }
  function hardToRead(node) {
    const style=getComputedStyle(node)
    let bg=style.backgroundColor
    for(let p=node.parentElement; p && bg==='rgba(0, 0, 0, 0)'; p=p.parentElement){
      bg=getComputedStyle(p).backgroundColor
    }
    const a=luminance(bg), b=luminance(style.color)
    const large=parseFloat(style.fontSize)>=(Number(style.fontWeight)>=700?18.67:24)
    return (Math.max(a,b)+.05)/(Math.min(a,b)+.05) < (large?3:4.5)
  }
  let timer
  const nodes = new Map()
  const allById = new Map()
  let restore = () => {}
  let restoreQueued = () => {}
  let lastQueuedKey = ''
  function buildImageStyle({align, width, offset_x, offset_y} = {}) {
    const parts = ['display:block', 'max-width:100%', 'height:auto']
    if (typeof width === 'number' && width >= 10 && width < 100) parts.push('width:' + width + '%')
    if (align === 'center') parts.push('margin-left:auto', 'margin-right:auto')
    else if (align === 'right') parts.push('margin-left:auto', 'margin-right:0')
    const ox = Number(offset_x) || 0, oy = Number(offset_y) || 0
    if (ox || oy) parts.push('position:relative', 'left:' + Math.round(ox) + 'px', 'top:' + Math.round(oy) + 'px')
    return parts.join(';')
  }
  function attachImageDrag(img, initX, initY) {
    img.style.cursor = 'grab'
    img.style.touchAction = 'none'
    img.draggable = false
    let dragging = null
    const onDown = e => {
      if (!e.isPrimary || e.button !== 0) return
      e.preventDefault()
      e.stopPropagation()
      dragging = { startX: e.clientX, startY: e.clientY, ox: Number(initX) || 0, oy: Number(initY) || 0, x: Number(initX) || 0, y: Number(initY) || 0 }
      img.style.cursor = 'grabbing'
      img.setPointerCapture(e.pointerId)
    }
    const onMove = e => {
      if (!dragging) return
      dragging.x = Math.max(-2000, Math.min(2000, Math.round(dragging.ox + (e.clientX - dragging.startX))))
      dragging.y = Math.max(-2000, Math.min(2000, Math.round(dragging.oy + (e.clientY - dragging.startY))))
      img.style.position = 'relative'
      img.style.left = dragging.x + 'px'
      img.style.top = dragging.y + 'px'
    }
    const onUp = e => {
      if (!dragging) return
      const { x, y } = dragging
      dragging = null
      img.style.cursor = 'grab'
      if (img.hasPointerCapture(e.pointerId)) img.releasePointerCapture(e.pointerId)
      send({ imageOffset: { x, y } })
    }
    img.addEventListener('pointerdown', onDown)
    img.addEventListener('pointermove', onMove)
    img.addEventListener('pointerup', onUp)
    img.addEventListener('pointercancel', onUp)
    return () => {
      img.removeEventListener('pointerdown', onDown)
      img.removeEventListener('pointermove', onMove)
      img.removeEventListener('pointerup', onUp)
      img.removeEventListener('pointercancel', onUp)
    }
  }
  function illustrate(matches, {operation,before,after,layout,placement,align,width,offset_x,offset_y,interactive}) {
    if (operation === 'block') {
      const section = document.createElement('section')
      section.style.overflowWrap = 'anywhere'
      const [title, ...lines] = after.split('\n')
      const heading = document.createElement('h2')
      heading.textContent = title
      section.append(heading)
      function add(parent,tag,text,bold=false){
        const node=document.createElement(tag)
        parent.append(node)
        if(bold)add(node,'strong',text)
        else if(text!==undefined)node.textContent=text
        return node
      }
      let container=section
      if(layout==='table'){
        const table=add(section,'table')
        table.style.cssText='width:100%;table-layout:fixed'
        container=add(table,'tbody')
      }else if(layout==='cards'){
        container=add(section,'div')
        container.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:1rem'
      }else if(layout==='list')container=add(section,'ul')
      for (const line of lines) {
        const bold=line.startsWith('* ')
        const text=bold?line.slice(2):line
        const parts=text.split('|')
        const a=(parts[0] || '').trim()
        const b=(parts[1] || '').trim()
        if(layout==='table'){
          const row=add(container,'tr')
          add(row,'th',a,bold).scope='row'
          add(row,'td',b,bold)
        }else if(layout==='cards' || layout==='faq'){
          const faq=layout==='faq'
          const item=add(container,faq?'details':'article')
          if(!faq)item.style.cssText='border:1px solid currentColor;border-radius:.75rem;padding:1rem'
          else item.open = true
          add(item,faq?'summary':'h3',a,bold)
          add(item,'p',b,bold)
        }else add(container,layout==='list'?'li':'p',text,bold)
      }
      matches[0].after(section)
      return () => section.remove()
    }
    if (operation === 'image') {
      const styleText = buildImageStyle({align, width, offset_x, offset_y})
      if (placement === 'replace' && matches[0]?.tagName === 'IMG') {
        const targetImg = matches[0]
        const prevSrc = targetImg.getAttribute('src')
        const prevStyle = targetImg.getAttribute('style')
        targetImg.src = after
        if ((align && align !== 'left') || (typeof width === 'number' && width < 100) || offset_x || offset_y) {
          targetImg.style.cssText = styleText
        }
        const detach = interactive ? attachImageDrag(targetImg, offset_x, offset_y) : null
        return () => {
          if (detach) detach()
          if (prevSrc === null) targetImg.removeAttribute('src'); else targetImg.setAttribute('src', prevSrc)
          if (prevStyle === null) targetImg.removeAttribute('style'); else targetImg.setAttribute('style', prevStyle)
        }
      }
      const photo = document.createElement('img')
      photo.src = after
      photo.alt = ''
      photo.style.cssText = styleText
      if (placement === 'before') matches[0].before(photo)
      else matches[0].after(photo)
      const detach = interactive ? attachImageDrag(photo, offset_x, offset_y) : null
      return () => {
        if (detach) detach()
        photo.remove()
      }
    }
    if (operation === 'filter') {
      const catalog = matches[0]
      const control = document.createElement('label')
      const checkbox = document.createElement('input')
      checkbox.type = 'checkbox'
      checkbox.checked = true
      checkbox.disabled = true
      control.append(checkbox, ' '+after)
      catalog.before(control)
      const lessonsList = typeof LESSONS !== 'undefined' && Array.isArray(LESSONS) ? LESSONS : []
      const paid = [...catalog.children].filter((_,i)=>lessonsList[i]?.price !== 0)
      const previous = paid.map(n=>n.style.display)
      paid.forEach(n=>n.style.display='none')
      return () => {
        control.remove()
        paid.forEach((n,i)=>n.style.display=previous[i])
      }
    }
    const previous = matches.map(n=>n.textContent)
    matches.forEach((n,i)=>n.textContent=previous[i].replace(before,()=>after))
    return () => matches.forEach((n,i)=>n.textContent=previous[i])
  }
  // Only the server's finite set of responsive layouts can be previewed.
  let drag, moving = false, original = false
  const PIXEL_RE = /^Слева (-?\d{1,4})px, сверху (-?\d{1,4})px$/
  const PERCENT_RE = /^Слева (\d{1,3}\.\d{2})%, сверху (\d{1,3}\.\d{2})%$/
  function anchorOf(node, move) {
    if (node.offsetParent && getComputedStyle(node).position === 'absolute') return node.offsetParent
    return (move?.free?.anchor && document.querySelector(move.free.anchor)) || document.body
  }
  function measureBounds(node, move) {
    const host = anchorOf(node, move)
    const hostRect = host.getBoundingClientRect()
    const originX = hostRect.left + host.clientLeft
    const originY = hostRect.top + host.clientTop
    const rect = node.getBoundingClientRect()
    const bodyRect = document.body.getBoundingClientRect()
    const pageRight = Math.max(bodyRect.right, innerWidth, document.documentElement.scrollWidth - scrollX)
    const pageBottom = Math.max(bodyRect.bottom, innerHeight, document.documentElement.scrollHeight - scrollY)
    const minX = Math.round(Math.min(bodyRect.left, 0) - originX)
    const maxX = Math.round(Math.max(minX, pageRight - originX - rect.width, hostRect.width - rect.width))
    const minY = Math.round(Math.min(bodyRect.top, 0) - originY)
    const maxY = Math.round(Math.max(minY, pageBottom - originY - rect.height, hostRect.height - rect.height))
    return { originX, originY, rect, minX, maxX, minY, maxY }
  }
  function buildMoveRule(move, value) {
    if (!move || typeof value !== 'string') return null
    const px = PIXEL_RE.exec(value)
    const pct = PERCENT_RE.exec(value)
    const choice = move.choices?.find(c=>c.value===value)
    if (!choice && !px && !pct) return null
    const saved = [move.free?.key ? document.querySelector('style[data-free="'+move.free.key+'"]') : null]
    if (choice && move.key) saved.push(document.querySelector('style[data-layout="'+move.key+'"]'))
    const css = px
      ? move.free.template.replaceAll('@x',px[1]).replaceAll('@y',px[2])
      : pct
        ? (move.free.percentTemplate || move.free.template).replaceAll('@x',pct[1]).replaceAll('@y',pct[2])
        : choice.css
    return { css, saved }
  }
  function place(move, value) {
    restore()
    restore = () => {}
    preview.textContent = ''
    const rule = buildMoveRule(move, value)
    if (!rule) return
    const prev = rule.saved.map(style => style ? style.disabled : false)
    for (const style of rule.saved) if (style) style.disabled = true
    restore = () => {rule.saved.forEach((style, i) => {if (style) style.disabled = prev[i]})}
    preview.textContent = rule.css
  }
  function freeDrag(x,y) {
    const {node,move,grabX,grabY} = drag
    if (!drag.floating) {
      place(move,'Слева 0px, сверху 0px')
      drag.floating = true
    }
    const b = measureBounds(node, move)
    const rawX = Math.round(x - b.originX - (grabX > b.rect.width ? b.rect.width / 2 : grabX))
    const rawY = Math.round(y - b.originY - (grabY > b.rect.height ? b.rect.height / 2 : grabY))
    const left = Math.min(b.maxX, Math.max(b.minX, rawX))
    const top = Math.min(b.maxY, Math.max(b.minY, rawY))
    const value = 'Слева ' + left + 'px, сверху ' + top + 'px'
    if (value!==drag.value) place(move,value)
    drag.value=value
    drag.bounds={minX:b.minX,maxX:b.maxX,minY:b.minY,maxY:b.maxY}
    badge.textContent=value
    badge.style.background='#382310'
    badge.style.left=Math.max(4,Math.min(innerWidth-badge.offsetWidth-5,x+14))+'px'
    badge.style.top=(y<50 ? y+22 : y-44)+'px'
  }
  function autoScroll(){
    if(!drag?.free || !drag.moved || drag.value===undefined)return
    const {lastX:x,lastY:y}=drag
    const dy=y<32 ? -12 : y>innerHeight-32 ? 12 : 0
    if(!dy || y<0 || y>=innerHeight)return
    const before=scrollY
    window.scrollBy(0,dy)
    if(before!==scrollY) {
      freeDrag(x,y)
      drag.raf=requestAnimationFrame(autoScroll)
    }
  }
  const guide = document.createElement('div')
  const badge = document.createElement('div')
  guide.style.cssText = 'position:fixed;pointer-events:none;z-index:10000;border:2px dashed #e87909;border-radius:10px;background:#ffb12b0a'
  badge.style.cssText = 'position:fixed;pointer-events:none;z-index:10001;padding:6px 12px;border-radius:8px;color:white;background:#382310;box-shadow:0 3px 12px #0003;font:600 13px/1.5 Arial;white-space:nowrap'
  function finish(commit) {
    if (!drag) return
    const {node, pointer, moved, value, id, bounds} = drag
    const draggedOriginal=drag.move.value
    cancelAnimationFrame(drag.raf)
    drag = null
    try { if (node.hasPointerCapture(pointer)) node.releasePointerCapture(pointer) } catch { /* ignore */ }
    guide.remove()
    badge.remove()
    node.removeAttribute('data-dragging')
    document.body.removeAttribute('data-grabbing')
    if (moved) {
      if (commit && value !== undefined) {
        const position = value===draggedOriginal ? '' : value
        selection = {...selection,id,position}
        send({id,position,bounds})
      }
      renderSelection()
    } else if (commit) send({id})
  }
  window.addEventListener('dragstart', e => {
    if (moving) e.preventDefault()
  }, true)
  window.addEventListener('pointerdown', e=>{
    if (!moving || original || !e.isPrimary || e.button !== 0 || drag) return
    const node = e.target.closest('[data-pick]')
    if (!node) return
    e.preventDefault()
    e.stopPropagation()
    try { node.focus({preventScroll:true}) } catch { /* ignore */ }
    const id = node.dataset.pick
    const entry = nodes.get(id)
    if (!entry || !entry.move) return
    const {move} = entry
    if(selection.free){
      const rect=node.getBoundingClientRect()
      drag={node,id,pointer:e.pointerId,x:e.clientX,y:e.clientY,move,free:true,
            grabX:e.clientX-rect.left,grabY:e.clientY-rect.top}
      try { node.setPointerCapture(e.pointerId) } catch { /* ignore */ }
      return
    }
    const peers = move.peers.map(s=>document.querySelector(s))
    if (peers.some(n=>!n || n.parentElement!==node.parentElement)) return
    const rects = peers.map(n=>n.getBoundingClientRect())
    const parentBox = node.parentElement.getBoundingClientRect()
    const top = Math.min(...rects.map(r=>r.top)), bottom = Math.max(...rects.map(r=>r.bottom))
    const {left,right} = parentBox
    const box = {left,right,width:right-left,top:Math.max(parentBox.top,top-18),bottom:Math.min(parentBox.bottom,bottom+18)}
    // Freeze the neighbours' centres so the drop target cannot oscillate during reflow.
    const stops = peers.filter(n=>n!==node).map(n=>n.getBoundingClientRect())
      .sort((a,b)=>Math.abs(a.top-b.top)>4?a.top-b.top:a.left-b.left)
    const start = selection.id===id && move.choices.find(c=>c.value===selection.position) || move
    drag = {node,id,start,pointer:e.pointerId,x:e.clientX,y:e.clientY,move,box,stops}
    try { node.setPointerCapture(e.pointerId) } catch { /* ignore */ }
  }, true)
  function updateDrag(e) {
    if (!drag || e.pointerId!==drag.pointer) return
    const {node,box,move,stops} = drag
    const {clientX:x,clientY:y} = e
    if (!drag.moved) {
      if (Math.hypot(x-drag.x,y-drag.y)<5) return
      drag.moved = true
      badge.textContent = ''
      node.dataset.dragging = ''
      document.body.dataset.grabbing = ''
      if (drag.free) document.body.append(badge)
      else {
        Object.assign(guide.style,{left:box.left+'px',top:box.top+'px',width:(box.right-box.left)+'px',height:(box.bottom-box.top)+'px'})
        document.body.append(guide,badge)
      }
    }
    if (drag.free){
      cancelAnimationFrame(drag.raf)
      drag.lastX=x
      drag.lastY=y
      if(x<0 || x>=innerWidth || y<0 || y>=innerHeight){
        drag.value=undefined
        badge.textContent='Вне страницы · отмена'
        return
      }
      freeDrag(x,y)
      drag.raf=requestAnimationFrame(autoScroll)
      return
    }
    const inside = x>=box.left && x<=box.right && y>=box.top && y<=box.bottom &&
      x>=0 && x<innerWidth && y>=0 && y<innerHeight
    const slot = !move.menu && Math.abs(y-drag.y)<10 ? drag.start.slot : stops.filter(r=>move.menu ?
      y>r.bottom || (y>=r.top && x>=r.left+r.width/2) : y>=r.top+r.height/2).length
    const fraction = (x-box.left)/box.width
    const align = move.menu || Math.abs(x-drag.x)<10 ? drag.start.align : fraction<1/3 ? 0 : fraction<2/3 ? 1 : 2
    const choice = move.choices.find(c=>c.slot===slot && c.align===align)
    const value = inside ? choice?.value || '' : undefined
    if (drag.value!==value || !badge.textContent) {
      place(move,value)
      drag.value = value
    }
    badge.textContent = inside ? value || 'Исходное место' : 'Вне блока · отмена'
    badge.style.background = inside ? '#382310' : '#87231a'
    badge.style.left = Math.max(4,Math.min(innerWidth-badge.offsetWidth-5,x+14))+'px'
    badge.style.top = (y<50 ? y+22 : y-44)+'px'
  }
  window.addEventListener('pointermove',updateDrag,true)
  window.addEventListener('pointerup', e=>{
    if (drag?.pointer===e.pointerId) {
      updateDrag(e)
      finish(true)
    }
  }, true)
  for (const type of ['pointercancel','blur']) {
    window.addEventListener(type, ()=>finish(false))
  }
  window.addEventListener('scroll',()=>{
    if(drag?.free && drag.moved && drag.value!==undefined)freeDrag(drag.lastX,drag.lastY)
    else if(drag && !drag.free)finish(false)
  })
  window.addEventListener('dragstart', e=>{if(moving)e.preventDefault()}, true)
  let inline = null
  const origText = new WeakMap()
  function rememberOrig(node) {
    if (!origText.has(node)) origText.set(node, node.textContent)
    return origText.get(node)
  }
  function clearInline() {
    if (!inline) return
    const {node, extras, onInput, onPaste} = inline
    node.removeEventListener('input', onInput)
    node.removeEventListener('paste', onPaste)
    node.removeAttribute('contenteditable')
    node.removeAttribute('data-inline-edit')
    if (origText.has(node)) node.textContent = origText.get(node)
    for (const ex of extras) if (origText.has(ex)) ex.textContent = origText.get(ex)
    inline = null
  }
  function syncInline(primary, extra, id, after) {
    rememberOrig(primary)
    for (const ex of extra) rememberOrig(ex)
    if (inline && inline.node === primary) {
      for (const prev of inline.extras) {
        if (!extra.includes(prev) && origText.has(prev)) prev.textContent = origText.get(prev)
      }
      inline.extras = extra
      inline.id = id
      if (document.activeElement !== primary && primary.textContent !== after) {
        primary.textContent = after
      }
      for (const ex of extra) ex.textContent = after
      return
    }
    clearInline()
    primary.dataset.inlineEdit = ''
    try { primary.contentEditable = 'plaintext-only' } catch { primary.contentEditable = 'true' }
    if (primary.contentEditable !== 'plaintext-only') primary.contentEditable = 'true'
    primary.textContent = after
    for (const ex of extra) ex.textContent = after
    const onInput = () => {
      const raw = (primary.textContent || '').replace(/[\r\n<>]/g, ' ').slice(0, 400)
      if (inline) for (const ex of inline.extras) ex.textContent = raw
      send({id: inline ? inline.id : id, caption: raw})
    }
    const onPaste = e => {
      e.preventDefault()
      const plain = (e.clipboardData && e.clipboardData.getData('text/plain') || '').replace(/[\r\n<>]/g, ' ').slice(0, 400)
      document.execCommand('insertText', false, plain)
    }
    primary.addEventListener('input', onInput)
    primary.addEventListener('paste', onPaste)
    inline = {node: primary, id, extras: extra, onInput, onPaste}
    if (document.activeElement !== primary) primary.focus({preventScroll: true})
  }
  const allTargets = new Map()
  window.addEventListener('contextmenu', e => {
    e.preventDefault()
    e.stopImmediatePropagation()
    let hit = e.target && e.target.closest ? e.target.closest('[data-pick]') : null
    let hitId = hit ? hit.dataset.pick : null
    if (!hitId && e.target && e.target.closest) {
      for (const [tid, entry] of allTargets.entries()) {
        if (entry.selector === 'body') continue
        if (entry.matches.some(m => m === e.target || m.contains(e.target))) {
          hitId = tid
          break
        }
      }
      if (!hitId) {
        for (const [tid, entry] of allTargets.entries()) {
          if (entry.selector === 'body') { hitId = tid; break }
        }
      }
    }
    if (hitId) {
      send({contextMenu: {id: hitId, x: e.clientX, y: e.clientY, vw: innerWidth, vh: innerHeight}})
    }
  }, true)
  function pick(e) {
    if (e.button === 2) {
      e.preventDefault()
      e.stopImmediatePropagation()
      return
    }
    if (inline && e.target && inline.node.contains(e.target)) {
      if (e.target.closest && e.target.closest('a, button, form')) e.preventDefault()
      return
    }
    e.preventDefault()
    e.stopImmediatePropagation()
    const node = e.target.closest('[data-pick]')
    if (moving && (original || e.type!=='keydown')) return
    if (node) send({id:node.dataset.pick})
  }
  for (const type of ['click','auxclick','submit']) window.addEventListener(type, pick, true)
  window.addEventListener('keydown', e => {
    if (inline && (document.activeElement === inline.node || (e.target && inline.node.contains(e.target)))) {
      if (e.key === 'Escape' || e.key === 'Enter') {
        e.preventDefault()
        inline.node.blur()
      }
      return
    }
    if (e.key === 'Escape' && drag) {
      e.preventDefault()
      finish(false)
      return
    }
    if (e.key === 'Escape') send({cancel:true})
    if (e.key === 'Enter' || e.key === ' ') pick(e)
  }, true)
  let selection = {}
  window.addEventListener('message', e => {
    if (e.source !== parent || e.origin !== location.origin || e.data?.channel !== 'visual') return
    if (
    drag &&
    !e.data.targets &&
    !e.data.original &&
    e.data.free === selection.free
  ) return
    finish(false)
    selection = e.data
    renderSelection(selection.scroll)
  })
  function applyQueuedPreview(items) {
    const cssParts = []
    const cleanups = []
    for (const item of items) {
      if (!item || !item.id || !item.effect) continue
      const entry = allById.get(item.id)
      if (!entry) continue
      const copyEntries = Array.isArray(item.copies)
        ? item.copies.map(key => allById.get(key)).filter(Boolean)
        : []
      if (item.effect === 'background' || item.effect === 'text' || item.effect === 'frame') {
        if (!/^#[a-f0-9]{6}$/i.test(item.after || '')) continue
        if (item.wholePage && entry.selector === 'body' && item.effect === 'frame') {
          document.body.setAttribute('data-page-frame', '')
          cssParts.push(':where(body) { outline: 3px solid ' + item.after + ' !important; outline-offset: -3px !important; }')
          continue
        }
        const css = {
          background: 'background-color: ' + item.after,
          text: 'color: ' + item.after,
          frame: 'box-shadow: 0 0 0 3px ' + item.after,
        }[item.effect]
        const allSelectors = [entry.selector, ...copyEntries.map(it => it.selector)]
        const selector = item.wholePage && entry.selector === 'body' && item.effect === 'text'
          ? 'body, body *'
          : allSelectors.join(', ')
        if (css) cssParts.push(':where(' + selector + ') { ' + css + ' !important; }')
        continue
      }
      if (item.effect === 'background-image') {
        try {
          const url = new URL(item.after, location.href)
          if (url.origin === location.origin) {
            const allSelectors = [entry.selector, ...copyEntries.map(it => it.selector)]
            cssParts.push(':where(' + allSelectors.join(', ') + ') { background-image: url(' + JSON.stringify(url.href)
              + ') !important; background-size: cover !important; background-position: center !important; background-repeat: no-repeat !important; }')
          }
        } catch { /* ignore invalid preview url */ }
        continue
      }
      if (item.effect === 'move') {
        const rule = buildMoveRule(entry.move, item.after)
        if (!rule) continue
        const prev = rule.saved.map(style => style ? style.disabled : false)
        for (const style of rule.saved) if (style) style.disabled = true
        cleanups.push(() => {rule.saved.forEach((style, i) => {if (style) style.disabled = prev[i]})})
        cssParts.push(rule.css)
        continue
      }
      if (item.effect === 'content') {
        const matched = [...entry.matches, ...copyEntries.flatMap(it => it.matches)]
        for (const n of matched) {
          rememberOrig(n)
          n.textContent = item.after
        }
        cleanups.push(() => {
          for (const n of matched) {
            if (origText.has(n)) n.textContent = origText.get(n)
          }
        })
        continue
      }
      if ((item.effect === 'block' || item.effect === 'image') && entry.matches[0]) {
        const undo = illustrate(entry.matches, {
          operation: item.effect,
          after: item.after,
          layout: item.layout,
          placement: item.placement,
          align: item.align,
          width: item.width,
          offset_x: item.offset_x,
          offset_y: item.offset_y,
        })
        if (typeof undo === 'function') cleanups.push(undo)
      }
    }
    queuedStyle.textContent = cssParts.join('\n')
    restoreQueued = () => {
      for (let i = cleanups.length - 1; i >= 0; i--) cleanups[i]()
    }
  }
  function renderSelection(scroll) {
    const {targets, id, effect, color, focus} = selection
    const nextQueued = !selection.original && Array.isArray(selection.queuedPreview) ? selection.queuedPreview : []
    const nextQueuedKey = nextQueued.length ? JSON.stringify(nextQueued) : ''
    const stayingInline = !targets && !selection.original && nextQueuedKey === lastQueuedKey &&
      selection.preview?.operation === 'content' &&
      inline && nodes.get(id)?.matches?.[0] === inline.node
    if (!stayingInline) {
      clearInline()
      restore()
      restore = () => {}
      restoreQueued()
      restoreQueued = () => {}
      queuedStyle.textContent = ''
      lastQueuedKey = ''
    } else {
      restore()
      restore = () => {}
    }
    if (targets) {
      moving = !!selection.moving
      const insertOnly = !!selection.insertOnly
      document.body.toggleAttribute('data-move',moving)
      document.body.toggleAttribute('data-insert-mode',insertOnly)
      nodes.clear()
      allTargets.clear()
      allById.clear()
      document.querySelectorAll('[data-pick]').forEach(n=>{
        n.removeAttribute('data-pick')
        n.removeAttribute('data-scope')
      })
      for (const t of targets) {
        let matches
        try {
          matches = [...document.querySelectorAll(t.selector)]
        } catch {
          continue
        }
        if (matches.length !== (t.count || 1)) continue
        const record = {matches, selector:t.selector, move:t.move}
        allById.set(t.id, record)
        if (!t.count) allTargets.set(t.id, record)
        if (moving && !t.move) continue
        if (insertOnly && !t.canInsert && !(selection.allowReplaceImage && t.canReplace)) continue
        nodes.set(t.id, record)
        if (focus || !t.count) for (const match of matches) {
          match.dataset.pick = t.id
          match.tabIndex = 0
          if (focus) match.dataset.scope = ''
        }
        if (focus) matches[0].scrollIntoView({block:'nearest'})
      }
      send({ready:[...nodes.keys()]})
    }
    original = !!selection.original
    clearTimeout(timer)
    send({lowContrast:false})
    preview.textContent = ''
    document.body.toggleAttribute('data-page-frame', nextQueued.some(
      it => it && it.wholePage && it.effect === 'frame' && allById.get(it.id)?.selector === 'body'
    ))
    if (!stayingInline && nextQueued.length) {
      applyQueuedPreview(nextQueued)
      lastQueuedKey = nextQueuedKey
    }
    document.querySelectorAll('[data-chosen]').forEach(n=>n.removeAttribute('data-chosen'))
    document.querySelectorAll('[data-queued]').forEach(n=>n.removeAttribute('data-queued'))
    document.querySelectorAll('[data-copy-chosen]').forEach(n=>n.removeAttribute('data-copy-chosen'))
    document.querySelectorAll('[data-copy-hover]').forEach(n=>n.removeAttribute('data-copy-hover'))
    if (Array.isArray(selection.queuedIds)) {
      for (const qid of selection.queuedIds) {
        const qEntry = allById.get(qid) || nodes.get(qid)
        if (qEntry && qEntry.selector !== 'body') qEntry.matches.forEach(n=>n.dataset.queued='')
      }
    }
    if (selection.hoverCopy) {
      const hoverEntry = nodes.get(selection.hoverCopy) || allById.get(selection.hoverCopy)
      if (hoverEntry) {
        hoverEntry.matches.forEach(n=>n.dataset.copyHover='')
        if (hoverEntry.matches[0]) hoverEntry.matches[0].scrollIntoView({block:'nearest',inline:'nearest'})
      }
    }
    const entry = nodes.get(id)
    if (!entry) return
    entry.matches.forEach(n=>n.dataset.chosen='')
    if (moving && !original) place(entry.move,selection.position)
    if (moving && entry.matches[0]) {
      const b = measureBounds(entry.matches[0], entry.move)
      send({bounds:{minX:b.minX,maxX:b.maxX,minY:b.minY,maxY:b.maxY}})
    }
    if (scroll) entry.matches[0].scrollIntoView({block:'nearest',inline:'nearest'})
    if (moving) return
    if (selection.preview) {
      if (selection.preview.operation === 'background-image') {
        const url = new URL(selection.preview.after, location.href)
        if (url.origin === location.origin) {
          const extraBg = Array.isArray(selection.copies)
            ? selection.copies.map(key => nodes.get(key)).filter(Boolean)
            : []
          extraBg.forEach(item => item.matches.forEach(n => { n.dataset.chosen = ''; n.dataset.copyChosen = '' }))
          const allSelectors = [entry.selector, ...extraBg.map(item => item.selector)]
          preview.textContent = ':where(' + allSelectors.join(', ') + ') { background-image: url(' + JSON.stringify(url.href)
            + ') !important; background-size: cover !important; background-position: center !important; background-repeat: no-repeat !important; }'
        }
        return
      }
      const extra=selection.preview.operation==='content' && Array.isArray(selection.copies)
        ? selection.copies.flatMap(key=>nodes.get(key)?.matches || []) : []
      extra.forEach(n=>{n.dataset.chosen='';n.dataset.copyChosen=''})
      if (selection.preview.operation==='content' && !original && entry.matches[0]) {
        syncInline(entry.matches[0], extra, id, selection.preview.after)
        return
      }
      restore = illustrate([...entry.matches,...extra], {...selection.preview, interactive: !original})
      return
    }
    const extraEntries = Array.isArray(selection.copies)
      ? selection.copies.map(key => nodes.get(key)).filter(Boolean)
      : []
    const extraMatches = extraEntries.flatMap(it => it.matches)
    extraMatches.forEach(n => { n.dataset.chosen = ''; n.dataset.copyChosen = '' })
    if (!/^#[a-f0-9]{6}$/i.test(color)) return
    if (selection.wholePage && entry.selector === 'body' && effect === 'frame') {
      document.body.setAttribute('data-page-frame', '')
      preview.textContent = ':where(body) { outline: 3px solid '+color+' !important; outline-offset: -3px !important; }'
      return
    }
    const css = {background:'background-color: '+color, text:'color: '+color,
      frame:'box-shadow: 0 0 0 3px '+color}[effect]
    if (effect !== 'frame') timer=setTimeout(()=>{
      const sample = selection.wholePage && effect === 'text'
        ? [...document.body.querySelectorAll('h1,h2,p,a,label,button')].slice(0,100) : [...entry.matches, ...extraMatches]
      send({lowContrast:sample.some(hardToRead)})
    },200)
    const allSelectors = [entry.selector, ...extraEntries.map(it => it.selector)]
    const selector = selection.wholePage && entry.selector === 'body' && effect === 'text' ? 'body, body *' : allSelectors.join(', ')
    if (css) preview.textContent = ':where('+selector+') { '+css+' !important; }'
  }
})()

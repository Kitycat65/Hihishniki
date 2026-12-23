// Runs only in the sandboxed measurement copy. No changes to the site.
window.addEventListener('load',async ()=>{
  await document.fonts.ready
  const root=document.documentElement
  const buttons=Array.from(document.querySelectorAll('.card a.button'),
    a=>({label:a.textContent.trim(),href:a.getAttribute('href')}))
  parent.postMessage({kind:'page-check',width:innerWidth,overflow:root.scrollWidth>root.clientWidth,buttons},location.origin)
})

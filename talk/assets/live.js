// The production directory contains only shops returned by the phone service.
const shops = [], categories = ['all']
function liveDirectory(){
  header.innerHTML = `<div class="brand-group">${btn('page:home','<img src="/shared/assets/logos/haru-logo.png" alt="">Callharu <b>TALK</b>','brand')}</div>
    <div></div><div class="tools">${btn('langs',languageLabel(lang)+icon('down',15),'lang',t('language'))}</div>`
  window.callharuRoles?.render()
  main.className='live-directory'
  main.innerHTML=`<section>
    <h1>${t('aiCall')}</h1>
    <div class="field">${icon('search',22)}<input id="query" type="search" aria-label="${t('find')}" placeholder="${t('find')}"></div>
    <div id="rows" aria-live="polite"></div>
    </section>`
  $('query').value=state.query
  $('query').oninput=()=>{state.query=$('query').value;refreshDirectory()}
  refreshDirectory()
}
function refreshDirectory(){
  $('rows').innerHTML='<div class="empty">'+icon('phone',32)+'<p>'+t('empty')+'</p></div>'
  window.callharuPhone?.render()
}

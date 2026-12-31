// Expand the two-line labels away from the busy map center without moving the pin tip.
function pinAnchor(x){
  if(!foreign()||x<30||x>70)return 50
  return x<50?63:37
}
function moveMap(){
  const map=$('map')
  if(!map)return
  const limX=map.clientWidth*(view.z-1)/2,limY=map.clientHeight*(view.z-1)/2
  view.x=Math.max(-limX,Math.min(view.x,limX))
  view.y=Math.max(-limY,Math.min(view.y,limY))
  $('paper').style.transform=`translate(${view.x}px,${view.y}px) scale(${view.z})`
  $('paper').style.setProperty('--inv',1/view.z)
  document.querySelector('[data-action=minus]').disabled=view.z<=1
  document.querySelector('[data-action=plus]').disabled=view.z>=2
}
function mapActions(){
  const map=$('map')
  let drag
  map.onpointerdown=e=>{
    if(e.target.closest('button')||view.z===1)return
    drag=[e.clientX-view.x,e.clientY-view.y]
    map.setPointerCapture(e.pointerId)
  }
  map.onpointermove=e=>{
    if(!drag)return
    view.x=e.clientX-drag[0];view.y=e.clientY-drag[1];moveMap()
  }
  map.onlostpointercapture=()=>{drag=null}
  moveMap()
}
window.addEventListener('resize',moveMap)

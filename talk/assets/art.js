// Inline UI icons and an illustrative street plan. No maps or image requests.
// Language names remain visible beside these decorative flags on every platform.
function languageFlag(locale){
  const repeat=(n,element)=>Array.from({length:n},(_,i)=>element(i)).join('')
  const star=(x,y,r,angle=0)=>`<path fill="#ffdf00" transform="translate(${x} ${y}) rotate(${angle}) scale(${r})" d="M0-1 .225-.31 .951-.309 .364.118 .588.809 0 .382 -.588.809 -.364.118 -.951-.309 -.225-.31Z"/>`
  const bars=pattern=>repeat(3,i=>`<path stroke="#151515" stroke-width="1" transform="translate(0 ${(i-1)*1.5})" d="${pattern[i]==='1'?'M-3 0h6':'M-3 0h2.75m.5 0H3'}"/>`)
  let art=''
  switch(locale){
    case 'ru':art='<path fill="#0039a6" d="M0 8h36v8H0z"/><path fill="#d52b1e" d="M0 16h36v8H0z"/>';break
    case 'id':art='<path fill="#e70011" d="M0 0h36v12H0z"/>';break
    case 'mn':art='<path fill="#da2032" d="M0 0h36v24H0z"/><path fill="#0066b3" d="M12 0h12v24H12z"/><circle fill="#ffd900" cx="6" cy="8" r="2"/><path fill="#ffd900" d="M2 11h1.5v9H2zM8.5 11H10v9H8.5zM4 11h4l-2 2zM4 18h4l-2 2z"/><circle fill="#ffd900" cx="6" cy="15.5" r="2"/>';break
    case 'ne':art='<path fill="#dc143c" stroke="#003893" d="M7 1l20 12H16l12 10H7z"/><circle fill="white" cx="12" cy="8" r="2"/><circle fill="white" cx="13" cy="18" r="2.5"/>';break
    case 'ko':
      art=`<g transform="translate(18 12)">
        <g transform="rotate(33.69)"><circle r="6" fill="#cd2e3a"/><path fill="#0047a0" d="M-6 0a3 3 0 0 0 6 0 3 3 0 0 1 6 0 6 6 0 0 1-12 0"/>
        <g transform="translate(-10.5 0) rotate(90)">${bars('111')}</g><g transform="translate(10.5 0) rotate(90)">${bars('000')}</g></g>
        <g transform="rotate(-33.69)"><g transform="translate(-10.5 0) rotate(90)">${bars('101')}</g><g transform="translate(10.5 0) rotate(90)">${bars('010')}</g></g></g>`
      break
    case 'en':
      art=repeat(7,i=>`<rect y="${48*i/13}" width="36" height="${24/13}" fill="#bc243b"/>`)+
        '<rect width="16" height="13" fill="#304579"/>'+repeat(9,y=>repeat(6-y%2,x=>`<circle cx="${(x+1)*2.6-1.1+(y%2)*1.3}" cy="${1.15+y*1.32}" r=".5" fill="white"/>`))
      break
    case 'ja':art='<circle cx="18" cy="12" r="7.2" fill="#bc002d"/>';break
    case 'zh-Hans':
      art='<path fill="#de2910" d="M0 0h36v24H0z"/>'+star(6,6,3.6)+star(12,2.4,1.2,-121)+star(14.4,4.8,1.2,-98)+star(14.4,8.4,1.2,-74)+star(12,10.8,1.2,-51)
      break
    case 'zh-Hant':
      art='<path fill="#ef1924" d="M0 0h36v24H0z"/><path fill="#072b87" d="M0 0h18v12H0z"/>'+
        repeat(12,i=>`<path fill="white" transform="rotate(${30*i} 9 6)" d="M9 1.3 8.32 3.4h1.36Z"/>`)+'<circle fill="white" cx="9" cy="6" r="2.2"/>'
      break
    case 'vi':art='<path fill="#da251d" d="M0 0h36v24H0z"/>'+star(18,12,7.2);break
    case 'th':art='<path fill="#a51931" d="M0 0h36v4H0zM0 20h36v4H0z"/><path fill="#2d2a4a" d="M0 8h36v8H0z"/>';break
  }
  return `<svg class="flag" aria-hidden="true" viewBox="0 0 36 24" width="24" height="16"><rect width="36" height="24" fill="white"/>${art}</svg>`
}
const paths = {
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.2Q12 12.5 12 14m0 3v.1',
  chat:'M8 19l-5 3 1-6a9 9 0 0 1 8-13c5 0 9 3.6 9 8.3S17 20 12 20q-2 0-4-1ZM8 10h8m-8 4h5',
  send:'M12 20V4M5 11l7-7 7 7',
  wave:'M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 10v4',
  home:'M4 10 12 3l8 7v10H4z M10 20v-6h4v6',
  pin:'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16M15 5v16',
  mine:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18m-12 5 2 2 4-4',
  log:'M3 12a9 9 0 1 0 2-5.7L3 9m0-5v5h5m4-2v5l3 2',
  world:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18m-9-9c-5 4-5 14 0 18 5-4 5-14 0-18',
  down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',back:'m15 6-6 6 6 6',
  search:'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM16 16l5 5',
  list:'M4 6h16M4 12h16M4 18h16', x:'m6 6 12 12M6 18 18 6', ok:'m4 12 5 5L20 6',
  plus:'M5 12h14M12 5v14',minus:'M5 12h14',sort:'M7 20V4L3 8M17 4v16l4-4',
  target:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 2v4m0 12v4M2 12h4m12 0h4M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  phone:'M5 3h3l2 5-2.4 2a14 14 0 0 0 6.4 6.4L16 14l5 2v3a2 2 0 0 1-2 2C11 21 3 13 3 5a2 2 0 0 1 2-2Z',
  callback:'M5 3h3l2 5-2.4 2a14 14 0 0 0 6.4 6.4L16 14l5 2v3a2 2 0 0 1-2 2C11 21 3 13 3 5a2 2 0 0 1 2-2ZM21 3l-7 7m0-6v6h6',
  mic:'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11v1a7 7 0 0 0 14 0v-1m-7 7v3',
  muted:'M3 3l18 18M9 5a3 3 0 0 1 6 1v5M9 10v2a3 3 0 0 0 4 3m-8-4v1a7 7 0 0 0 11 6m3-7v1l-.4 2M12 19v2',
  all:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  food:'M3 3v5a4 4 0 0 0 8 0V3m-4 0v18M20 3q-5 2-5 11h5m0-11v18',
  cafe:'M3 8h14v6q0 5-5 5H8q-5 0-5-5ZM17 9h2a3 3 0 0 1 0 6h-2M6 3v1m4-1v1m4-1v1',
  hair:'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 8l13 12M8 16 21 4',
  clinic:'M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z',
  park:'M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3M10 17V7h3a3 3 0 0 1 0 6h-3',
  walk:'M14 4a1 1 0 1 0 0 .1M5 12l2-4 5-1 4 5h4M12 7l-2 7 5 2 2 5M10 14l-2 4-4 3'
}
function icon(key,size=20){
  return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+(key==='wave'?2.6:1.85)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[key]+'"/></svg>'
}
const colors = {blue:'#3481e4',purple:'#9461d9',red:'#e7604a',green:'#309578',mint:'#10a6a4',brown:'#986442',orange:'#ee873c'}
function storefront(s){
  const c=colors[s.color],roof=s.cat==='park'||s.cat==='clinic'
  const stripes=Array.from({length:9},(_,i)=>'<path d="M'+(14+i*8)+' 37h8l2 12q-5 8-10 0z" fill="'+(i%2?'#fff5df':c)+'"/>').join('')
  const tree='<rect width="3" x="-1.5" y="0" height="23" fill="#99613f"/><ellipse cy="-2" rx="9" ry="14" fill="#42976a"/><ellipse cx="-3" cy="-5" rx="6" ry="10" fill="#79bc75"/>'
  return `<svg class="storefront" aria-hidden="true" viewBox="0 0 100 100">
   <rect width="100" height="100" fill="${c}" opacity=".16"/>
   <circle cx="80" cy="20" r="10" fill="#fff5c8"/>
   <path fill="white" opacity=".88" d="M0 17q4-6 10-5c4-9 16-8 19 1 4-2 10 1 11 4Z"/>
   <path fill="${c}" opacity=".18" d="M0 36h21v46H0zM83 27h17v55H83z"/>
   <rect y="82" width="100" height="18" fill="#c4bfb1" opacity=".48"/>
   <path fill="#fff7e8" d="M15 23h70v60H15z"/>
   <path fill="#c19876" opacity=".38" d="M13 22h74v4H13zM15 46h70v11H15z"/>
   <path fill="#2c4759" d="M21 50h32v28H21zM58 50h20v33H58z"/>
   <path fill="#547482" d="M23 53h28v18H23zM60 53h16v28H60z"/>
   <path fill="none" stroke="#a6cad5" stroke-width="3" opacity=".42" d="M24 69l12-16m-6 17 12-16m19 17 12-16"/>
   <path stroke="#293945" stroke-width="2" d="M37 51v21m22-1h18"/>
   <path fill="#ffe098" d="M26 60q4-10 8 0zm14 0q4-10 8 0z"/>
   <rect x="20" width="34" y="72" height="6" fill="${c}"/>
   ${roof?`<rect x="12" width="76" height="12" y="37" rx="2" fill="${c}"/>`:stripes}
   <circle cx="50" cy="28" r="12" fill="#fff"/>
   <path transform="translate(42 20) scale(.67)" stroke="${c}" fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" d="${paths[s.cat]}"/>
   <g transform="translate(10 62)">${tree}</g><g transform="translate(90 65) scale(.85)">${tree}</g>
   <path fill="#b47753" d="M4 77h13l-2 10H6zm80 1h12l-2 9h-8Z"/>
   <path fill="#dcb582" d="M45 67h13l3 19H42z"/><path fill="#384c4b" d="M47 69h9l1 13H45z"/>
   <path stroke="white" d="M48 73h6m-6 3h5"/>
  </svg>`
}

// Deterministic blocks keep the same positions while filtering and zooming.
function streetPlan(area){
  let seed=85
  const rand=()=>((seed=seed*16807%2147483647)/2147483647)
  let blocks='',trees=''
  for(let i=-8;i<=8;i++){
    for(let j=-9;j<=9;j++){
      let x=i*94+(i<0? -23:23), y=j*82+(j<0?-19:19)
      const park=(i===-4&&j===-2)||(i===3&&j===0)||(i===-2&&j===2)||(i===1&&j===-4)||(i===-6&&j===0)
      if(park){
        blocks+=`<rect x="${x-1}" y="${y-1}" width="91" height="79" rx="5" fill="#c6e9c1"/><path d="M${x+3} ${y+46}q42-48 84-10" stroke="#eff7dc" stroke-width="4" fill="none"/>`
        for(let t=0;t<10;t++) trees+=`<circle cx="${x+7+rand()*74}" cy="${y+8+rand()*61}" r="4" fill="#a7daab"/>`
        continue
      }
      let w=30+Math.round(rand()*22)
      for(const [dx,ww] of [[0,w],[w+5,83-w]]){
        let h=22+Math.round(rand()*28)
        for(const [dy,hh] of [[0,h],[h+4,72-h]]){
          const f=['#eceff1','#e9ebed','#eeeff0','#e6e9ee','#f5efe4','#e2e7ed'][Math.floor(rand()*6)]
          blocks+=`<rect x="${x+dx}" y="${y+dy}" width="${ww}" height="${hh}" rx="3" fill="${f}"/>`
        }
      }
    }
  }
  return `<svg class="plan" aria-hidden="true" viewBox="0 0 1000 820" preserveAspectRatio="none">
    <rect width="1000" height="820" fill="#fafbfa"/>
    <g transform="translate(498 425) rotate(-16)">
    ${blocks}${trees}
    <g fill="none" stroke-linecap="round">
     <path stroke="#dfdfe2" stroke-width="22" d="M-820-187h1520M-820 184h1520M-309-650V650M305-650V650"/>
     <path stroke="#fff" stroke-width="19" d="M-820-187h1520M-820 184h1520M-309-650V650M305-650V650"/>
     <path stroke="#d8d9db" stroke-width="39" d="M-820 0H800 M0-750V750"/>
     <path stroke="#fff" stroke-width="36" d="M-820 0H800 M0-750V750"/>
     <path stroke="#ffe8ad" stroke-width="21" d="M-820 0H800M0-750V750"/>
     <path stroke="#fff" stroke-width="2" stroke-dasharray="11 8" d="M-820 0H800M0-750V750"/>
     <path stroke="#6fc495" stroke-width="5" d="M-820 13H800"/>
     ${area?'':'<path stroke="#e6959f" stroke-width="4" d="M-13-700V700"/>'}
     <path stroke="#a0d5f1" stroke-width="46" d="M-970 400q570-300 710-24T420 446T910 395"/>
     <path stroke="#d1efd0" stroke-width="12" d="M-970 368q570-300 710-24T420 414T910 363"/>
    </g></g></svg>`
}

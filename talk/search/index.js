function results(){
  const query=normalize(state.query)
  return shops.filter(s=>s.area===state.area && (!(foreign()||state.onlyAI)||available(s)) && (!state.onlyOpen||!s.closed)
    && (state.cat==='all'||state.cat===s.cat) && (!query||[...s.names,...s.addresses,copy[s.cat]].some(v=>normalize(v).includes(query))))
    .sort((a,b)=>(state.sort?Number(b.ai)-Number(a.ai):0)||a.dist-b.dist)
}

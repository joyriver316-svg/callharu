function labels(){
  const g=state.area===0
  const names=[
    [49,56,g?'강남역':'역삼역','station'],[29,43,g?'강남대로':'논현로','vertical'],[72,47,'테헤란로','road'],
    [18,69,g?'서초대로':'테헤란로','road'],[68,10,g?'역삼동':'역삼1동','hood'],[12,40,g?'서초동':'역삼동','hood'],
    [13,53,g?'서초초등학교':'역삼초등학교','landmark'],[85,16,g?'국기원':'역삼공원','green'],
    [84,78,g?'역삼문화센터':'역삼중학교','landmark'],[52,19,g?'강남대로 98길':'논현로 97길','road'],
    [43,86,g?'서초2동':'역삼2동','hood'],[67,84,g?'역삼로':'도곡로','road'],
    [47,49,'','me'],[19,84,'','parkDot'],[78,62,'','parkDot'],[14,48,'','parkDot']
  ]
  return names.map(([x,y,name,cls])=>`<span class="mapLabel ${cls}" style="left:${x}%;top:${y}%" ${cls==='me'?'title="'+t('current')+'"':''}>${name}</span>`).join('')
}

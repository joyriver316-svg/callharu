const shopInfo=(s,showAddress=true)=>`<div class="summary">${storefront(s)}<div>${flag(s)}<h3>${namePair(s)}</h3>${t(s.cat)}${showAddress?(foreign()?streetPair(s):' · '+s.street):''}</div></div>`

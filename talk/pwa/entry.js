// A standalone TALK link opens the caller view at the app's single installation origin.
// Keep relative-file mockups and the phone API independent.
(() => {
  const target = {'talk-dev.callharu.kr':'dev.callharu.kr', 'talk.callharu.kr':'callharu.kr'}[location.hostname]
  if (target && window.top === window.self) {
    location.replace('https://' + target + '/' + location.search + location.hash)
  }
})()

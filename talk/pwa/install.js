(() => {
  'use strict'
  if (!window.isSecureContext || location.protocol === 'file:' || window.top !== window.self ||
      location.pathname === '/leads') return
  const manifest = document.querySelector('link[rel="manifest"]')
  if (!manifest) return
  const dev = ['dev.callharu.kr','localhost','127.0.0.1','[::1]'].includes(location.hostname)
  const variant = dev ? '-dev' : ''
  const repeatOnVisit = location.hostname === 'dev.callharu.kr'
  const id = 'callharu.pwa.callharu'
  const icon = '/pwa/haru' + variant + '-180.png'
  const url = manifest.href
  document.querySelector('link[rel="apple-touch-icon"]').href = icon
  if (dev) document.querySelector('link[rel="icon"]')?.setAttribute('href', icon)
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js', {scope:'/',updateViaCache:'none'}).catch(() => {})
  }
  const standalone = matchMedia('(display-mode: standalone), (display-mode: minimal-ui), (display-mode: window-controls-overlay)')
  // Android links can open an ordinary Chrome tab as well as an installed app.
  const running = () => navigator.standalone === true || standalone.matches ||
    (!repeatOnVisit && document.referrer.startsWith('android-app://'))
  const read = () => { try { return localStorage.getItem(id) } catch { return null } }
  const save = value => { try { localStorage.setItem(id,value) } catch {} }
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  const mobile = ios || /Android/.test(navigator.userAgent)
  const copy = {
    ko: ['앱으로 설치할까요?', '홈 화면에서 바로 열 수 있어요.', '앱 아이콘으로 바로 열 수 있어요.', '앱 설치', '설치 방법', '나중에', '확인',
      'Safari에서 공유 버튼을 누르고 ‘홈 화면에 추가’를 선택하세요. ‘웹 앱으로 열기’가 보이면 켜고 ‘추가’를 누르세요.',
      'Chrome에서 오른쪽 위 ⋮ 메뉴를 열고 ‘홈 화면에 추가’ 또는 ‘앱 설치’를 선택하세요.',
      '주소창의 설치 아이콘을 누르거나 브라우저 메뉴에서 ‘앱 설치’를 선택하세요. 설치 항목이 없으면 Chrome이나 Edge에서 열어 주세요.'],
    en: ['Install the app?', 'Open it directly from your home screen.', 'Open it directly from your desktop.', 'Install app', 'How to install', 'Not now', 'Got it',
      'In Safari, tap Share, then Add to Home Screen. Turn on Open as Web App if shown, then tap Add.',
      'In Chrome, open the ⋮ menu and choose Add to Home screen or Install app.',
      'Use the install icon in the address bar or choose Install app in the browser menu. Try Chrome or Edge if needed.'],
    ja: ['アプリをインストールしますか？', 'ホーム画面からすぐに開けます。', 'デスクトップからすぐに開けます。', 'インストール', '追加方法', '後で', '閉じる',
      'Safariの共有から「ホーム画面に追加」を選択します。「Webアプリとして開く」があればオンにして「追加」をタップします。','Chromeの ⋮ から「ホーム画面に追加」または「アプリをインストール」を選択します。','アドレスバーのインストールアイコンか、Chrome・Edgeのメニューからインストールします。'],
    'zh-Hans': ['要安装应用吗？','从主屏幕快速打开。','从桌面快速打开。','安装应用','安装方法','以后再说','知道了',
      '在 Safari 中轻点共享，选择“添加到主屏幕”。如有“作为网页 App 打开”，请启用，然后轻点“添加”。','打开 Chrome 的 ⋮ 菜单，选择“添加到主屏幕”或“安装应用”。','选择地址栏中的安装图标，或在 Chrome 或 Edge 菜单中安装此应用。'],
    'zh-Hant': ['要安裝應用程式嗎？','從主畫面快速開啟。','從桌面快速開啟。','安裝應用程式','安裝方式','稍後','知道了',
      '在 Safari 點選分享，選擇「加入主畫面」。若有「以網頁 App 開啟」，請啟用，然後點選「新增」。','開啟 Chrome 的 ⋮ 選單，選擇「加入主畫面」或「安裝應用程式」。','使用網址列的安裝圖示，或從 Chrome 或 Edge 選單安裝。'],
    vi: ['Cài ứng dụng?', 'Mở nhanh từ màn hình chính.', 'Mở nhanh từ màn hình máy tính.', 'Cài ứng dụng', 'Cách cài', 'Để sau', 'Đã hiểu',
      'Trong Safari, nhấn Chia sẻ rồi chọn Thêm vào Màn hình chính. Bật Mở dưới dạng ứng dụng web nếu có, rồi nhấn Thêm.','Trong trình đơn ⋮ của Chrome, chọn Thêm vào màn hình chính hoặc Cài đặt ứng dụng.','Dùng biểu tượng cài đặt trên thanh địa chỉ hoặc trình đơn của Chrome hay Edge.'],
    th: ['ติดตั้งแอปไหม', 'เปิดได้ทันทีจากหน้าจอโฮม', 'เปิดได้ทันทีจากเดสก์ท็อป', 'ติดตั้งแอป', 'วิธีติดตั้ง', 'ไว้ทีหลัง', 'เข้าใจแล้ว',
      'ใน Safari แตะแชร์ แล้วเลือกเพิ่มไปยังหน้าจอโฮม เปิดตัวเลือกเปิดเป็นเว็บแอปหากมี แล้วแตะเพิ่ม','เปิดเมนู ⋮ ใน Chrome เลือกเพิ่มลงในหน้าจอหลักหรือติดตั้งแอป','ใช้ไอคอนติดตั้งในแถบที่อยู่หรือติดตั้งจากเมนูของ Chrome หรือ Edge']
  }
  const words = () => copy[document.documentElement.lang] || copy.en
  let promptEvent, panel, instructions = false, timer
  let installed = running() || read() === 'installed'
  let checkedInstallation = false, offeredThisVisit = false
  let installedHere = false
  function hide() {
    clearTimeout(timer)
    panel?.remove()
    panel = null
    instructions = false
  }
  function done() {
    installedHere = true
    installed = true
    save('installed')
    promptEvent = null
    hide()
  }
  function dismiss() {
    save('later')
    hide()
  }
  function render() {
    if (!panel) return
    const t = words()
    const name = t === copy.ko ? '콜하루' : 'Callharu'
    panel.querySelector('strong').textContent = instructions ? name + ' · ' + t[4] :
      t === copy.ko ? name + '를 ' + t[0] : name + ' · ' + t[0]
    panel.querySelector('p').textContent = instructions ? t[ios ? 7 : mobile ? 8 : 9] : t[mobile ? 1 : 2]
    panel.querySelector('#haru-later').textContent = t[5]
    panel.querySelector('#haru-later').hidden = instructions
    panel.querySelector('#haru-get').textContent = instructions ? t[6] : promptEvent ? t[3] : t[4]
    panel.querySelector('#haru-get').disabled = false
  }
  async function install() {
    if (instructions) return dismiss()
    if (!promptEvent) {
      instructions = true
      render()
      return
    }
    const pending = promptEvent
    promptEvent = null
    panel.querySelector('#haru-get').disabled = true
    try {
      // Must run synchronously inside this click. Each prompt may be used only once.
      await pending.prompt()
      const result = await pending.userChoice
      if (result.outcome === 'accepted') done()
      else if (!installed) dismiss()
    } catch {
      instructions = true
      render()
    }
  }
  function open() {
    clearTimeout(timer)
    if (installed || running() || panel) return
    panel = document.createElement('aside')
    panel.id = 'haru-install'
    panel.setAttribute('aria-labelledby', 'haru-install-title')
    panel.innerHTML = '<img alt="" width="52" height="52"><div aria-live="polite"><strong id="haru-install-title"></strong><p></p></div><div class="haru-buttons"><button type="button" id="haru-later"></button><button type="button" id="haru-get"></button></div>'
    panel.querySelector('img').src = icon
    panel.querySelector('#haru-get').onclick = install
    panel.querySelector('#haru-later').onclick = dismiss
    render()
    document.body.append(panel)
    offeredThisVisit = true
    save('shown')
  }
  window.callharuInstall = {
    label: () => installed || running() ? '' : words()[3],
    open
  }
  window.addEventListener('appinstalled', done)
  window.addEventListener('beforeinstallprompt', e => {
    if (running()) return
    e.preventDefault()
    // A new install offer after uninstall supersedes an old installed marker.
    if (installed) {
      installedHere = false
      installed = false
      save('later')
      if (repeatOnVisit && checkedInstallation && !offeredThisVisit) offer()
    }
    promptEvent = e
    instructions = false
    render()
  })
  window.addEventListener('storage', e => {
    if (e.key === id && e.newValue) {
      if (repeatOnVisit && e.newValue !== 'installed') return
      installed = e.newValue === 'installed'
      hide()
    }
  })
  document.addEventListener('keydown', e => {
    if (panel && e.key === 'Escape') dismiss()
  })
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']})
  const css = document.createElement('link')
  css.rel = 'stylesheet'
  css.href = '/pwa/install.css'
  document.head.append(css)
  async function firstVisit() {
    if (running()) return done()
    if (navigator.getInstalledRelatedApps) {
      try {
        const related = await navigator.getInstalledRelatedApps()
        if (related.some(a => a.platform === 'webapp' &&
            ((a.url && new URL(a.url,location.href).href === url) ||
             (repeatOnVisit && a.id === location.origin + '/')))) return done()
        // Uninstalling a PWA can leave its localStorage intact.
        if (repeatOnVisit && !installedHere && installed) {
          installed = false
          save('later')
        }
      } catch {}
    }
    checkedInstallation = true
    if (!installed && (repeatOnVisit || !read())) timer = setTimeout(offer,900)
  }
  function offer() {
    if (installed || (repeatOnVisit ? offeredThisVisit : read())) return
    if (document.hidden || document.querySelector('dialog[open]') ||
        document.activeElement?.matches('input,textarea,select,[contenteditable=true]')) {
      timer = setTimeout(offer,1500)
    } else open()
  }
  if (document.readyState === 'complete' || (repeatOnVisit && document.body)) firstVisit()
  else window.addEventListener('load',firstVisit,{once:true})
})()

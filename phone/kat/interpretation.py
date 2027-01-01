"""Localize telephone announcements. Only public, predefined prompts may be cached."""
import http.client

from phone.inbound import demo_shops, inbound_phone as phone, talk_calls
from phone.kat import kat_gate
from voice.providers import openai_voice as provider

LANGS = ('en', 'ja', 'zh-Hans', 'zh-Hant', 'vi', 'th')
UNAVAILABLE = '일시적인 오류로 상담을 계속할 수 없습니다. 잠시 후 다시 전화해 주세요.'
PROVIDER_ERRORS = (OSError, http.client.HTTPException, RuntimeError, ValueError, KeyError, IndexError, TypeError)
# Match the store names shown to the caller in TALK. These are never used to select a project.
NAMES = {
    '9801': 'Haru Hair Gangnam|ハルヘア江南店|Haru 美发江南店|Haru 美髮江南店|Salon Haru Gangnam|ฮารุแฮร์ สาขาคังนัม',
    '9802': 'Sodam Korean Kitchen|韓国料理ソダム|Sodam 韩餐厅|Sodam 韓式餐廳|Quán Hàn Sodam|ร้านอาหารเกาหลีโซดัม',
    '9803': 'Café Ove|カフェ・オーブ|Ove 咖啡馆|Ove 咖啡館|Cà phê Ove|คาเฟ่โอฟ',
    '9804': 'Gangnam Station Public Parking|江南駅公営駐車場|江南站公共停车场|江南站公有停車場|Bãi đỗ xe công cộng ga Gangnam|ที่จอดรถสาธารณะสถานีคังนัม',
    '9805': 'Miso Clinic|ミソクリニック|微笑诊所|微笑診所|Phòng khám Miso|คลินิกมิโซ',
    '9806': 'Brick Coffee|ブリックコーヒー|布里克咖啡|布里克咖啡|Cà phê Brick|บริกคอฟฟี่',
    '9807': 'Daon Salon|ダオンサロン|Daon 美发沙龙|Daon 髮廊|Salon Daon|ดาอนซาลอน',
    '9808': 'Wood Kitchen|ウッドキッチン|伍德餐厅|伍德餐廳|Bếp Wood|วูดคิทเชน',
    '9809': 'Oneul Coffee Yeoksam|オヌルコーヒー駅三店|今日咖啡驿三店|今日咖啡驛三店|Cà phê Oneul Yeoksam|โอนึลคอฟฟี่ สาขาย็อกซัม',
    '9810': 'Onyu Clinic|オンユクリニック|Onyu 诊所|Onyu 診所|Phòng khám Onyu|คลินิกอนยู',
    '9811': 'Yeoksam Center Parking|駅三センター駐車場|驿三中心停车场|驛三中心停車場|Bãi xe trung tâm Yeoksam|ที่จอดรถย็อกซัมเซ็นเตอร์',
    '9812': 'Cozy Table|コージーテーブル|舒适餐厅|舒適餐廳|Nhà hàng Cozy Table|โคซี่เทเบิล',
    '9813': 'Bonnie Hair|ボニーヘア|邦妮美发|邦妮美髮|Salon Bonnie|บอนนี่แฮร์',
}
INTRO = (
    'Hello, this is {name}, a Callharu demo store. How may I help you?',
    'こんにちは。コールハルのテスト店舗、{name}です。ご用件をお聞かせください。',
    '您好，这里是 Callharu 的模拟商户，{name}。请问需要什么帮助？',
    '您好，這裡是 Callharu 的模擬店家，{name}。請問需要什麼協助？',
    'Xin chào, đây là {name}, cửa hàng mô phỏng của Callharu. Tôi có thể giúp gì cho bạn?',
    'สวัสดีค่ะ ที่นี่ {name} ร้านจำลองของคอลฮารุ มีอะไรให้ช่วยไหมคะ',
)
NOTICES = {
    phone.RECORDED: (
        'This call is recorded and saved for review.', 'この通話は録音され、相談記録として保存されます。',
        '本次通话将录音并保存为咨询记录。', '本次通話將錄音並保存為諮詢紀錄。',
        'Cuộc gọi này được ghi âm và lưu lại làm hồ sơ tư vấn.', 'สายนี้จะถูกบันทึกเสียงและเก็บเป็นประวัติการสนทนา'),
    phone.WRITTEN: (
        'A written transcript will be saved.', '会話の内容はテキストで保存されます。',
        '咨询内容将以文字形式保存。', '諮詢內容將以文字形式保存。',
        'Nội dung cuộc gọi sẽ được lưu dưới dạng văn bản.', 'การสนทนาจะถูกบันทึกเป็นข้อความ'),
    phone.NOTICE: (
        'You are speaking with an AI assistant. A staff member may join. Please do not share personal information.',
        'AIが応対し、担当者が参加する場合があります。個人情報はお話しにならないでください。',
        '由人工智能为您服务，工作人员可能加入。请勿透露个人信息。',
        '由人工智慧為您服務，工作人員可能加入。請勿透露個人資料。',
        'Trợ lý AI đang trả lời và nhân viên có thể tham gia. Vui lòng không cung cấp thông tin cá nhân.',
        'ผู้ช่วยเอไอกำลังให้บริการและพนักงานอาจเข้าร่วมด้วย กรุณาอย่าแจ้งข้อมูลส่วนตัว'),
    phone.RETRY: (
        'Sorry, I missed that. Could you say that again?', 'すみません、もう一度お願いいたします。',
        '抱歉，没听清楚，请再说一遍。', '抱歉，沒聽清楚，請再說一次。',
        'Xin lỗi, tôi chưa nghe rõ. Bạn có thể nói lại không?', 'ขอโทษค่ะ กรุณาพูดอีกครั้งได้ไหมคะ'),
    phone.DEFER: (
        'I can’t connect you to a staff member right now. I’ll leave a request for the team to review this conversation.',
        '今は担当者におつなぎできません。内容の確認を担当者に依頼します。',
        '现在无法接通工作人员，我会留下记录，请工作人员核实。', '目前無法接通服務人員，我會留下紀錄請人員確認。',
        'Hiện chưa thể kết nối với nhân viên. Tôi sẽ để lại yêu cầu để nhân viên xem xét.',
        'ตอนนี้ยังไม่สามารถโอนสายให้พนักงานได้ จะฝากเรื่องให้พนักงานตรวจสอบค่ะ'),
    kat_gate.TEXT['talk_busy']: (
        'All lines are busy. Please try again later.', 'ただいま混み合っています。しばらくしてからおかけ直しください。',
        '目前所有线路繁忙，请稍后再拨。', '目前所有線路忙碌中，請稍後再撥。',
        'Tất cả các đường dây đều bận. Vui lòng gọi lại sau.', 'ขณะนี้ทุกสายไม่ว่าง กรุณาโทรใหม่ภายหลังค่ะ'),
    UNAVAILABLE: (
        'I’m sorry, I can’t continue this call right now. Please call again later.',
        '一時的な不具合で通話を続けられません。恐れ入りますが、後ほどおかけ直しください。',
        '抱歉，服务暂时出现故障，请稍后再拨。', '抱歉，服務暫時發生異常，請稍後再撥。',
        'Xin lỗi, dịch vụ tạm thời bị gián đoạn. Vui lòng gọi lại sau.',
        'ขออภัยค่ะ ระบบขัดข้องชั่วคราว กรุณาโทรใหม่ภายหลังค่ะ'),
}


# Exact matches only. A new store script must never play an earlier welcome.
STORE_SCRIPTS = {
    '안녕하세요. 반갑습니다. 측정미용실입니다. 무엇을 도와 드릴까요?': (
        'Hello, thank you for calling Cheukjeong Hair Salon. How can I help you?',
        'こんにちは。チュクチョン美容室です。ご用件をお聞かせください。',
        '您好，这里是测定美发店，请问有什么可以帮您？', '您好，這裡是測定髮廊，請問有什麼可以幫您？',
        'Xin chào, đây là tiệm tóc Cheukjeong. Tôi có thể giúp gì cho bạn?',
        'สวัสดีค่ะ ที่นี่ร้านทำผมชึกจอง ยินดีให้บริการค่ะ มีอะไรให้ช่วยไหมคะ'),
    '측정 미용실을 이용해 주셔서 감사합니다. 좋은 하루 되십시요': (
        'Thank you for calling Cheukjeong Hair Salon. Have a great day.',
        'チュクチョン美容室にお電話いただきありがとうございました。よい一日をお過ごしください。',
        '感谢您致电测定美发店。祝您今天愉快。', '感謝您致電測定髮廊，祝您有美好的一天。',
        'Cảm ơn bạn đã gọi cho tiệm tóc Cheukjeong. Chúc bạn một ngày tốt lành.',
        'ขอบคุณที่ใช้บริการร้านทำผมชึกจอง ขอให้เป็นวันที่ดีนะคะ'),
}

# Spoken addresses use the same local name as the TALK card and the same house number.
STREETS = {
    '강남대로': 'Gangnam-daero|カンナム大路|江南大路|江南大路|Gangnam-daero|คังนัมแดโร',
    '테헤란로': 'Teheran-ro|テヘラン路|德黑兰路|德黑蘭路|Teheran-ro|เทเฮรันโร',
    '서초대로': 'Seocho-daero|ソチョ大路|瑞草大路|瑞草大路|Seocho-daero|ซอโชแดโร',
    '역삼로': 'Yeoksam-ro|ヨクサム路|驿三路|驛三路|Yeoksam-ro|ยอกซัมโร',
    '논현로': 'Nonhyeon-ro|ノンヒョン路|论岘路|論峴路|Nonhyeon-ro|นนฮยอนโร',
}


def opening_hours(start, end, language):
    """Read fixture times explicitly. Some voices pronounce 10:00 as 10 or 12:20."""
    if end == '24:00':
        return ('We are open twenty-four hours a day, every day.', '毎日、二十四時間営業しています。',
                '我们每天二十四小时营业。', '我們每天二十四小時營業。',
                'Chúng tôi mở cửa hai mươi bốn giờ mỗi ngày.', 'เปิดให้บริการทุกวัน ตลอดยี่สิบสี่ชั่วโมงค่ะ')[LANGS.index(language)]

    def spoken(value):
        hour, minutes = map(int, value.split(':'))
        if language == 'vi':
            word = ('mười hai', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín', 'mười', 'mười một')
            period = 'sáng' if hour < 12 else 'chiều' if hour < 18 else 'tối'
            return f"{word[hour % 12]} giờ{' rưỡi' if minutes else ''} {period}"
        if language == 'th':
            word = {8:'แปด', 9:'เก้า', 10:'สิบ', 11:'สิบเอ็ด', 18:'สิบแปด', 19:'สิบเก้า',
                    20:'ยี่สิบ', 21:'ยี่สิบเอ็ด', 22:'ยี่สิบสอง'}
            return word[hour] + 'นาฬิกา' + ('สามสิบนาที' if minutes else '')
        if language == 'en':
            word = ('twelve', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven')
            return word[hour % 12] + (' thirty' if minutes else '') + (' a.m.' if hour < 12 else ' p.m.')
        if language == 'ja':
            return f"{hour}時" + ('半' if minutes else '')
        return f"{hour}" + ('点' if language == 'zh-Hans' else '點') + ('半' if minutes else '')

    first, last = spoken(start), spoken(end)
    return (f'We open at {first} and close at {last}', f'営業時間は{first}から{last}までです。',
            f'营业时间是{first}到{last}。', f'營業時間是{first}到{last}。',
            f'Chúng tôi mở cửa lúc {first}, và đóng cửa lúc {last}.',
            f'เปิดให้บริการเวลา{first} และปิดเวลา{last}ค่ะ')[LANGS.index(language)]


def reviewed(text, language, project):
    idx = LANGS.index(language)
    if text in STORE_SCRIPTS:
        return STORE_SCRIPTS[text][idx]
    if not project or not demo_shops.development():
        return ''
    for store in demo_shops.STORES:
        code, company, _, street = store[:4]
        if project.get('projectName') != demo_shops.PREFIX + code or project.get('company') != company:
            continue
        hours, location = demo_shops.facts(store)[:2]
        if text == '네. 적용 기준을 안내드립니다. ' + hours:
            return opening_hours(store[4], store[5], language)
        if text != '네. 적용 기준을 안내드립니다. ' + location:
            return ''
        name = NAMES[code].split('|')[idx]
        road, *lane, number = street.split()
        if road not in STREETS:
            return ''
        address = STREETS[road].split('|')[idx]
        district = ('Seocho-gu|ソチョ区|瑞草区|瑞草區|Seocho-gu|เขตซอโช' if road == '서초대로'
                    else 'Gangnam-gu|カンナム区|江南区|江南區|Gangnam-gu|เขตคังนัม').split('|')[idx]
        if lane:
            address += ' ' + lane[0].removesuffix('길') + ('-gil','キル','街','街','-gil','กิล')[idx]
        return (f'{name} is at {number} {address}, {district}, Seoul.',
                f'{name}の住所はソウル市{district}{address}、{number}番地です。',
                f'{name}的地址是首尔市{district}{address}{number}号。',
                f'{name}的地址是首爾市{district}{address}{number}號。',
                f'Địa chỉ của {name} là số {number} đường {address}, {district}, Seoul.',
                f'{name} อยู่ที่เลขที่ {number} ถนน{address} {district} กรุงโซลค่ะ')[idx]
    return ''


def source(text):
    # A Korean politeness formula literally becomes "application criteria" in English.
    return text.removeprefix('네. 적용 기준을 안내드립니다. ')


class SpeechUnavailable(RuntimeError):
    pass


def localized(text, language, project=None):
    """Return text and whether it is a standard public announcement."""
    index = LANGS.index(language)
    if text in NOTICES:
        return NOTICES[text][index], True
    override = reviewed(text, language, project)
    if override:
        return override, True
    if project:
        greeting = project.get('greeting', '')
        for kind in (phone.RECORDED, phone.WRITTEN):
            if text != greeting and text != f'{greeting} {kind} {phone.NOTICE}':
                continue
            code = project.get('projectName', '').removeprefix(demo_shops.PREFIX)
            standard = f"안녕하세요. 콜하루 가상 매장 {project.get('company')}입니다. 무엇을 도와드릴까요?"
            demo = (demo_shops.development() and code in NAMES and greeting == standard
                    and project.get('projectName') == demo_shops.PREFIX + code
                    and any(s[:2] == (code, project.get('company')) for s in demo_shops.STORES))
            if demo:
                welcome = INTRO[index].format(name=NAMES[code].split('|')[index])
            else:
                welcome = provider.interpret(greeting, 'Korean', talk_calls.LANGUAGES[language])
            if text == greeting:
                return welcome, demo
            return ' '.join((welcome, NOTICES[kind][index], NOTICES[phone.NOTICE][index])), demo
    return provider.interpret(source(text), 'Korean', talk_calls.LANGUAGES[language]), False


def audio(text, language, project=None):
    """Generate a dynamic reply. Fixed prompts are resolved by the telephone before this step."""
    try:
        translated, _ = localized(text, language, project)
        return provider.speak(translated, language=language)
    except PROVIDER_ERRORS as exc:
        raise SpeechUnavailable('TALK speech unavailable') from exc

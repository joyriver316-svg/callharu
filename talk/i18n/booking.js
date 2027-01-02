// One row per message in locales order. API identifiers and submitted values stay canonical.
const bookingText = new Map(`
예약하기|Book|予約する|立即预约|立即預約|Đặt lịch|จองเลย|Забронировать|Pesan|Захиалах|बुक गर्नुहोस्
내 예약|My bookings|予約一覧|我的预约|我的預約|Lịch hẹn của tôi|การจองของฉัน|Мои брони|Pesanan saya|Миний захиалга|मेरा बुकिङ
연습 예약입니다. 실제 방문 예약이 아닙니다.|Practice only. No real booking.|体験用です。実際の予約ではありません。|仅供体验，不会实际预约。|僅供體驗，不會實際預約。|Đặt thử, không phải lịch hẹn thật.|ทดลองจองเท่านั้น ไม่ใช่การจองจริง|Учебная бронь, не настоящая.|Simulasi, bukan reservasi nyata.|Туршилтын захиалга, бодит биш.|यो अभ्यास हो, वास्तविक बुकिङ होइन।
서비스|Service|サービス|服务|服務|Dịch vụ|บริการ|Услуга|Layanan|Үйлчилгээ|सेवा
담당자|Staff|担当者|服务人员|服務人員|Nhân viên|พนักงาน|Специалист|Staf|Ажилтан|कर्मचारी
방문일|Date|来店日|到店日期|到店日期|Ngày đến|วันที่|Дата|Tanggal|Огноо|मिति
시간 선택|Select time|時間を選択|选择时间|選擇時間|Chọn giờ|เลือกเวลา|Выберите время|Pilih waktu|Цаг сонгох|समय छान्नुहोस्
선택|Select|選択|选择|選擇|Chọn|เลือก|Выберите|Pilih|Сонгох|छान्नुहोस्
예약자 이름|Name|お名前|姓名|姓名|Họ tên|ชื่อผู้จอง|Имя|Nama|Нэр|नाम
이메일 또는 한국 휴대폰 번호|Email or Korean mobile number|メールまたは韓国の携帯番号|邮箱或韩国手机号|電子郵件或韓國手機號碼|Email hoặc số di động Hàn Quốc|อีเมลหรือเบอร์มือถือเกาหลี|Эл. почта или корейский мобильный|Email atau nomor ponsel Korea|Имэйл эсвэл Солонгосын гар утас|इमेल वा कोरियाली मोबाइल नम्बर
한국 시간 기준|Korea time|韓国時間|韩国时间|韓國時間|Giờ Hàn Quốc|เวลาเกาหลี|Время Кореи|Waktu Korea|Солонгосын цаг|कोरियाली समय
이름과 연락처는 예약 관리에 사용됩니다.|Name and contact are used to manage your booking.|氏名と連絡先は予約管理に使用します。|姓名和联系方式用于管理预约。|姓名和聯絡方式用於管理預約。|Tên và liên hệ dùng để quản lý lịch hẹn.|ใช้ชื่อและข้อมูลติดต่อเพื่อจัดการการจอง|Имя и контакты нужны для управления бронью.|Nama dan kontak digunakan untuk mengelola pesanan.|Нэр, холбоо барих мэдээллийг захиалгад ашиглана.|नाम र सम्पर्क बुकिङ व्यवस्थापनका लागि प्रयोग हुन्छ।
예약 내용 확인|Review booking|予約内容を確認|核对预约|核對預約|Kiểm tra lịch hẹn|ตรวจสอบการจอง|Проверить бронь|Periksa pesanan|Захиалга шалгах|बुकिङ जाँच्नुहोस्
수정|Edit|修正|修改|修改|Sửa|แก้ไข|Изменить|Ubah|Засах|सच्याउनुहोस्
예약 확정|Confirmed|予約確定|预约成功|預約成功|Đã xác nhận|ยืนยันแล้ว|Подтверждено|Dikonfirmasi|Баталгаажсан|पुष्टि भयो
확정하기|Confirm booking|予約を確定|确认预约|確認預約|Xác nhận đặt lịch|ยืนยันการจอง|Подтвердить бронь|Konfirmasi pesanan|Захиалга батлах|बुकिङ पुष्टि गर्नुहोस्
승인 대기|Pending approval|承認待ち|等待批准|等待核准|Chờ duyệt|รออนุมัติ|На рассмотрении|Menunggu persetujuan|Зөвшөөрөл хүлээж байна|स्वीकृति पर्खँदै
예약 변경|Reschedule|日時変更|更改时间|變更時間|Đổi lịch|เปลี่ยนเวลา|Перенести|Ubah jadwal|Цаг өөрчлөх|समय बदल्नुहोस्
예약 취소|Cancelled|キャンセル済み|已取消|已取消|Đã hủy|ยกเลิกแล้ว|Отменено|Dibatalkan|Цуцлагдсан|रद्द भयो
취소하기|Cancel booking|予約をキャンセル|取消预约|取消預約|Hủy lịch|ยกเลิกการจอง|Отменить бронь|Batalkan pesanan|Захиалга цуцлах|बुकिङ रद्द गर्नुहोस्
변경 확정|Confirm change|変更を確定|确认更改|確認變更|Xác nhận đổi|ยืนยันการเปลี่ยน|Подтвердить перенос|Konfirmasi perubahan|Өөрчлөлтийг батлах|परिवर्तन पुष्टि गर्नुहोस्
취소 확정|Confirm cancellation|キャンセルを確定|确认取消|確認取消|Xác nhận hủy|ยืนยันการยกเลิก|Да, отменить|Ya, batalkan|Цуцлахыг батлах|रद्द पुष्टि गर्नुहोस्
새 방문일|New date|変更後の日付|新日期|新日期|Ngày mới|วันที่ใหม่|Новая дата|Tanggal baru|Шинэ огноо|नयाँ मिति
새 방문 시간|New time|変更後の時間|新时间|新時間|Giờ mới|เวลาใหม่|Новое время|Waktu baru|Шинэ цаг|नयाँ समय
이 예약을 취소할까요? 취소하면 되돌릴 수 없어요.|Cancel this booking? This cannot be undone.|予約をキャンセルしますか？元に戻せません。|取消预约？此操作无法撤销。|取消預約？此操作無法復原。|Hủy lịch? Không thể hoàn tác.|ยกเลิกการจองนี้หรือไม่ ไม่สามารถย้อนกลับได้|Отменить бронь? Отмену нельзя отменить.|Batalkan pesanan? Tindakan ini tidak bisa dibatalkan.|Захиалгыг цуцлах уу? Сэргээх боломжгүй.|बुकिङ रद्द गर्ने? यो उल्टाउन सकिँदैन।
확인하면 새 시간으로 바로 변경됩니다.|The new time takes effect immediately.|確定するとすぐに変更されます。|确认后立即更改。|確認後立即變更。|Đổi giờ ngay sau khi xác nhận.|เปลี่ยนเวลาทันทีเมื่อยืนยัน|Время изменится сразу после подтверждения.|Jadwal langsung berubah setelah dikonfirmasi.|Баталмагц цаг өөрчлөгдөнө.|पुष्टि गरेपछि समय तुरुन्तै बदलिन्छ।
변경 승인 대기|Reschedule pending|変更承認待ち|更改待批准|變更待核准|Chờ duyệt đổi lịch|รออนุมัติเปลี่ยนเวลา|Перенос на рассмотрении|Perubahan tertunda|Өөрчлөлт хүлээгдэж байна|परिवर्तन स्वीकृति पर्खँदै
취소 승인 대기|Cancellation pending|キャンセル承認待ち|取消待批准|取消待核准|Chờ duyệt hủy|รออนุมัติยกเลิก|Отмена на рассмотрении|Pembatalan tertunda|Цуцлалт хүлээгдэж байна|रद्द स्वीकृति पर्खँदै
예약 거절|Declined|予約不可|已拒绝|已拒絕|Bị từ chối|ปฏิเสธแล้ว|Отклонено|Ditolak|Татгалзсан|अस्वीकृत
방문 완료|Completed|来店済み|已完成|已完成|Hoàn thành|เสร็จสิ้น|Завершено|Selesai|Дууссан|सम्पन्न
미방문|No-show|未来店|未到店|未到店|Không đến|ไม่มาตามนัด|Неявка|Tidak hadir|Ирээгүй|अनुपस्थित
연습|Demo|体験|体验|體驗|Thử|ทดลอง|Демо|Simulasi|Туршилт|अभ्यास
예약 시 입력한 연락처로 인증하세요.|Verify using the contact you booked with.|予約時の連絡先で認証してください。|请使用预约时的联系方式验证。|請使用預約時的聯絡方式驗證。|Xác minh bằng thông tin liên hệ khi đặt lịch.|ยืนยันด้วยข้อมูลติดต่อที่ใช้จอง|Укажите контакт, использованный при бронировании.|Verifikasi dengan kontak saat memesan.|Захиалга өгсөн холбоо барих мэдээллээ оруулна уу.|बुकिङ गर्दाको सम्पर्क प्रयोग गर्नुहोस्।
인증번호 받기|Send code|認証コードを送信|发送验证码|傳送驗證碼|Gửi mã|ส่งรหัส|Получить код|Kirim kode|Код авах|कोड पठाउनुहोस्
인증번호 6자리|6-digit code|6桁の認証コード|6位验证码|6位驗證碼|Mã 6 chữ số|รหัส 6 หลัก|Код из 6 цифр|Kode 6 digit|6 оронтой код|६ अङ्कको कोड
예약 확인|View bookings|予約を表示|查看预约|查看預約|Xem lịch hẹn|ดูการจอง|Посмотреть брони|Lihat pesanan|Захиалга харах|बुकिङ हेर्नुहोस्
연락처 변경 · 재전송|Edit contact or resend|連絡先変更・再送|更改联系方式或重发|變更聯絡方式或重傳|Đổi liên hệ hoặc gửi lại|แก้ไขข้อมูลหรือส่งอีกครั้ง|Изменить контакт или отправить снова|Ubah kontak atau kirim ulang|Мэдээлэл засах эсвэл дахин илгээх|सम्पर्क फेर्नुहोस् वा पुनः पठाउनुहोस्
개발용 인증번호|Test code|テストコード|测试验证码|測試驗證碼|Mã thử|รหัสทดสอบ|Тестовый код|Kode uji|Туршилтын код|परीक्षण कोड
3분 안에 인증번호를 입력하세요.|Enter the code within 3 minutes.|3分以内に入力してください。|请在3分钟内输入验证码。|請在3分鐘內輸入驗證碼。|Nhập mã trong 3 phút.|กรอกรหัสภายใน 3 นาที|Введите код в течение 3 минут.|Masukkan kode dalam 3 menit.|3 минутын дотор кодоо оруулна уу.|३ मिनेटभित्र कोड हाल्नुहोस्।
잠시만 기다려 주세요.|Please wait…|お待ちください。|请稍候…|請稍候…|Vui lòng chờ…|โปรดรอสักครู่|Подождите…|Harap tunggu…|Түр хүлээнэ үү…|कृपया पर्खनुहोस्…
다른 날짜를 선택해 주세요.|No openings. Try another day.|空きがありません。別の日を選んでください。|没有空位，请选择其他日期。|沒有空位，請選其他日期。|Hết chỗ. Chọn ngày khác.|ไม่มีเวลาว่าง โปรดเลือกวันอื่น|Нет мест. Выберите другой день.|Penuh. Pilih tanggal lain.|Сул цаг алга. Өөр өдөр сонгоно уу.|खाली छैन। अर्को मिति छान्नुहोस्।
입력 내용을 확인해 주세요.|Check your entries.|入力内容をご確認ください。|请检查输入内容。|請檢查輸入內容。|Kiểm tra thông tin.|ตรวจสอบข้อมูล|Проверьте введённые данные.|Periksa isian Anda.|Оруулсан мэдээллээ шалгана уу.|विवरण जाँच्नुहोस्।
잠시 후 다시 시도해 주세요.|Please try again later.|しばらくしてから再試行してください。|请稍后重试。|請稍後再試。|Vui lòng thử lại sau.|โปรดลองอีกครั้งภายหลัง|Попробуйте позже.|Coba lagi nanti.|Дараа дахин оролдоно уу.|केही बेरपछि फेरि प्रयास गर्नुहोस्।
인증번호를 다시 확인해 주세요.|Check the code or request a new one.|コードを確認するか再送してください。|请检查或重新获取验证码。|請檢查或重新取得驗證碼。|Kiểm tra mã hoặc yêu cầu mã mới.|ตรวจรหัสหรือขอรหัสใหม่|Проверьте код или запросите новый.|Periksa kode atau minta yang baru.|Кодоо шалгах эсвэл шинээр авна уу.|कोड जाँच्नुहोस् वा नयाँ माग्नुहोस्।
다시 인증해 주세요.|Verify again.|再認証してください。|请重新验证。|請重新驗證。|Vui lòng xác minh lại.|โปรดยืนยันอีกครั้ง|Пройдите проверку снова.|Verifikasi ulang.|Дахин баталгаажуулна уу.|फेरि प्रमाणित गर्नुहोस्।
예약 상태나 시간이 변경되었습니다. 다시 확인해 주세요.|Booking or availability changed. Please check again.|予約状況が変わりました。再確認してください。|预约或可用时间已变更，请重新确认。|預約或可用時間已變更，請重新確認。|Lịch đã thay đổi. Vui lòng kiểm tra lại.|ข้อมูลการจองเปลี่ยนแล้ว โปรดตรวจสอบอีกครั้ง|Данные брони изменились. Проверьте ещё раз.|Jadwal berubah. Periksa kembali.|Захиалгын төлөв өөрчлөгдсөн. Дахин шалгана уу.|बुकिङ बदलिएको छ। फेरि जाँच्नुहोस्।
커트|Haircut|カット|剪发|剪髮|Cắt tóc|ตัดผม|Стрижка|Potong rambut|Үс засалт|कपाल काट्ने
식사|Dining|食事|用餐|用餐|Dùng bữa|รับประทานอาหาร|Обед|Makan|Хоол|भोजन
진료|Consultation|診察|看诊|看診|Khám bệnh|ตรวจรักษา|Приём врача|Konsultasi|Үзлэг|परामर्श
좌석|Seat|座席|座位|座位|Chỗ ngồi|ที่นั่ง|Место|Kursi|Суудал|सिट
주차|Parking|駐車|停车|停車|Đỗ xe|ที่จอดรถ|Парковка|Parkir|Зогсоол|पार्किङ
방문|Visit|訪問|到访|到訪|Ghé thăm|เข้ารับบริการ|Визит|Kunjungan|Уулзалт|भेट
테이블|Table|テーブル|餐桌|餐桌|Bàn|โต๊ะ|Стол|Meja|Ширээ|टेबल
기본|Standard|通常|标准|標準|Tiêu chuẩn|มาตรฐาน|Стандарт|Standar|Энгийн|सामान्य
긴 머리|Long hair|ロング|长发|長髮|Tóc dài|ผมยาว|Длинные волосы|Rambut panjang|Урт үс|लामो कपाल
모발 길이|Hair length|髪の長さ|头发长度|頭髮長度|Độ dài tóc|ความยาวผม|Длина волос|Panjang rambut|Үсний урт|कपालको लम्बाइ
방문 인원|Guests|人数|人数|人數|Số khách|จำนวนคน|Гостей|Jumlah tamu|Хүний тоо|पाहुना संख्या
좌석 요청|Seating|座席希望|座位偏好|座位偏好|Chỗ ngồi|เลือกที่นั่ง|Тип места|Tempat duduk|Суудлын хүсэлт|सिट अनुरोध
일반|Regular|通常|普通|一般|Thường|ทั่วไป|Обычное|Biasa|Ердийн|साधारण
유아 의자|High chair|子供用椅子|儿童椅|兒童椅|Ghế trẻ em|เก้าอี้เด็ก|Детский стул|Kursi bayi|Хүүхдийн сандал|बाल कुर्सी
룸 요청|Private room|個室希望|包间|包廂|Phòng riêng|ห้องส่วนตัว|Отдельный зал|Ruang pribadi|Тусдаа өрөө|निजी कोठा
진료 구분|Visit type|受診区分|就诊类型|就診類型|Loại khám|ประเภทการตรวจ|Вид приёма|Jenis kunjungan|Үзлэгийн төрөл|भेटको प्रकार
초진|First visit|初診|初诊|初診|Khám lần đầu|ครั้งแรก|Первичный|Pertama|Анхны үзлэг|पहिलो भेट
재진|Follow-up|再診|复诊|複診|Tái khám|ติดตามผล|Повторный|Lanjutan|Давтан үзлэг|पुनः भेट
기존 젤 제거|Gel removal|ジェルオフ|卸甲|卸甲|Tháo gel|ล้างเจล|Снятие геля|Lepas gel|Гель арилгах|जेल हटाउने
제거 없음|No removal|オフなし|不卸甲|不卸甲|Không tháo|ไม่ล้าง|Без снятия|Tidak perlu|Арилгахгүй|नहटाउने
젤 제거|Remove gel|オフあり|卸甲|卸甲|Tháo gel|ล้างเจล|Снять гель|Hapus gel|Арилгах|हटाउने
상담 기억하기|Remember chat|相談を記憶|记住咨询|記住諮詢|Ghi nhớ trò chuyện|จดจำแชต|Запомнить чат|Ingat obrolan|Чат санах|च्याट सम्झनुहोस्
기억 안내|Save two topics, the date and the last two phone digits encrypted on this device for 180 inactive days. Avoid shared devices.|話題2件、日付、電話番号の末尾2桁を端末に暗号化保存します。180日間未使用で失効。共有端末では使用しないでください。|在此设备加密保存两个话题、日期和手机号末两位。180天未使用即失效。请勿在共享设备使用。|此裝置會加密儲存兩個話題、日期和手機末兩碼。180天未使用即失效。請勿在共用裝置使用。|Lưu mã hóa 2 chủ đề, ngày và 2 số cuối trên máy. Hết hạn sau 180 ngày không dùng. Tránh máy dùng chung.|เก็บ 2 หัวข้อ วันที่ และเลขท้าย 2 หลักแบบเข้ารหัสในเครื่อง หมดอายุเมื่อไม่ใช้ 180 วัน หลีกเลี่ยงเครื่องที่ใช้ร่วมกัน|Две темы, дата и две последние цифры телефона хранятся на устройстве в зашифрованном виде до 180 дней бездействия. Не для общих устройств.|Dua topik, tanggal dan dua digit akhir disimpan terenkripsi di perangkat sampai 180 hari tanpa aktivitas. Hindari perangkat bersama.|Хоёр сэдэв, огноо, утасны сүүлийн 2 цифрийг төхөөрөмжид шифрлэнэ. 180 хоног ашиглахгүй бол хүчингүй. Хамтын төхөөрөмжид бүү хэрэглэ.|दुई विषय, मिति र अन्तिम दुई अङ्क उपकरणमा सुरक्षित हुन्छन्। १८० दिन नचलाए म्याद सकिन्छ। साझा उपकरणमा प्रयोग नगर्नुहोस्।
새로 시작하면 이전 기억이 삭제됩니다.|Starting over deletes the previous summary.|新しく始めると前の記録は消えます。|重新开始会删除之前的摘要。|重新開始會刪除先前摘要。|Bắt đầu lại sẽ xóa ghi nhớ cũ.|เริ่มใหม่จะลบข้อมูลเดิม|Новый чат удалит прошлое резюме.|Obrolan baru menghapus ringkasan lama.|Шинээр эхэлбэл өмнөх мэдээлэл устна.|नयाँ सुरु गरे पुरानो सारांश मेटिनेछ।
이전 상담|Previous chat|前回の相談|上次咨询|上次諮詢|Trò chuyện trước|แชตก่อนหน้า|Прошлый чат|Obrolan sebelumnya|Өмнөх чат|अघिल्लो च्याट
새로 상담하기|Start new chat|新しく相談|开始新咨询|開始新諮詢|Bắt đầu mới|เริ่มแชตใหม่|Новый чат|Obrolan baru|Шинэ чат|नयाँ च्याट
이어서 상담하기|Continue chat|相談を続ける|继续咨询|繼續諮詢|Tiếp tục|แชตต่อ|Продолжить|Lanjutkan|Үргэлжлүүлэх|जारी राख्नुहोस्
기억 삭제|Forget chat|記憶を削除|删除记录|刪除紀錄|Xóa ghi nhớ|ลบความจำ|Забыть чат|Lupakan obrolan|Санах ой цэвэрлэх|च्याट बिर्सनुहोस्
한국 휴대폰 번호|Korean mobile number|韓国の携帯番号|韩国手机号|韓國手機號碼|Số di động Hàn Quốc|เบอร์มือถือเกาหลี|Корейский мобильный|Nomor ponsel Korea|Солонгосын гар утас|कोरियाली मोबाइल नम्बर
가격|Price|料金|价格|價格|Giá|ราคา|Цена|Harga|Үнэ|मूल्य
예약 방법|How to book|予約方法|预约方法|預約方法|Cách đặt|วิธีจอง|Как забронировать|Cara memesan|Захиалах арга|बुक गर्ने तरिका
`.trim().split('\n').map(line=>{const row=line.split('|');return [row[0],row]}))
const B=key=>bookingText.get(key)?.[lang]??key
const contactLabel=()=>B('이메일 또는 한국 휴대폰 번호')
const chatOnly=()=>['ru','id','mn','ne'].includes(locales[lang])
function bookingError(error,op){
  if(!lang && error.status)return error.message
  if(error.status===422)return B(op==='mine'||op==='verify'?'인증번호를 다시 확인해 주세요.':'입력 내용을 확인해 주세요.')
  if(error.status===403)return B('다시 인증해 주세요.')
  if(error.status===409)return B('예약 상태나 시간이 변경되었습니다. 다시 확인해 주세요.')
  return B('잠시 후 다시 시도해 주세요.')
}
function validateBooking(form){
  form.noValidate=true
  form.addEventListener('submit',e=>{
    const field=form.querySelector(':invalid')
    if(!field)return
    e.preventDefault()
    e.stopImmediatePropagation()
    field.setCustomValidity(B('입력 내용을 확인해 주세요.'))
    field.reportValidity()
    field.setCustomValidity('')
  },true)
}

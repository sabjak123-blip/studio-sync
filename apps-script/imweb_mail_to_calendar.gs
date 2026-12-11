/**
 * 아임웹 예약 알림 메일 → 구글 캘린더 자동 등록
 *
 * 동작: 5분마다 Gmail에서 아임웹 예약 메일을 찾아
 *   - 예약 접수/완료 메일 → '아임웹 예약' 캘린더에 일정 생성
 *   - 예약 취소 메일     → 같은 예약번호 일정 삭제
 * 캘린더 일정에는 개인정보를 넣지 않는다(상품명·시간·예약번호만).
 *
 * 설치: README의 "3. 아임웹 메일 자동 등록" 참고
 */

const CONFIG = {
  CALENDAR_NAME: '아임웹 예약',
  // 아임웹 메일을 찾는 조건. 실제 발신 주소를 보고 맞추세요.
  SEARCH: '(from:imweb.me OR from:imweb) newer_than:30d',
  DONE_LABEL: 'imweb-synced',
  CHECK_LABEL: 'imweb-확인필요',   // 읽지 못한 메일은 이 라벨로 표시
  // '취소요청' 단계에서는 시간을 풀지 않고, 취소가 확정된 메일에서만 삭제
  CANCEL_WORDS: ['취소완료', '취소 완료', '취소되었', '취소처리'],
  BOOK_WORDS: ['예약'],
};

function syncImwebMails() {
  const cal = getCalendar_();
  const done = getLabel_(CONFIG.DONE_LABEL);
  const check = getLabel_(CONFIG.CHECK_LABEL);
  const threads = GmailApp.search(`${CONFIG.SEARCH} -label:${CONFIG.DONE_LABEL} -label:${CONFIG.CHECK_LABEL}`, 0, 50);

  threads.forEach(thread => {
    let ok = true;
    thread.getMessages().forEach(msg => {
      const subject = msg.getSubject();
      if (!CONFIG.BOOK_WORDS.some(w => subject.includes(w) || msg.getPlainBody().includes(w))) return;
      const info = parseImwebMail(subject, msg.getPlainBody());
      if (!info) { ok = false; return; }
      if (info.cancel) deleteBooking_(cal, info);
      else upsertBooking_(cal, info);
    });
    thread.addLabel(ok ? done : check);
  });
}

/** 메일 제목·본문에서 예약 정보 추출. 실패하면 null */
function parseImwebMail(subject, body) {
  const text = (subject + '\n' + body).replace(/\r/g, '');
  const cancel = CONFIG.CANCEL_WORDS.some(w => subject.includes(w));

  const no = (text.match(/예약\s*번호\s*[:：]?\s*(\d{10,20})/) || text.match(/\b(20\d{10,18})\b/) || [])[1];

  // 이용일: '이용기간/이용일/예약일' 라벨 뒤의 날짜를 우선 사용
  const dateM = text.match(/(?:이용\s*기간|이용\s*일(?:자)?|예약\s*일(?:자)?|이용\s*날짜)\s*[:：]?\s*(20\d{2})[-./년\s]+(\d{1,2})[-./월\s]+(\d{1,2})/);
  if (!no || !dateM) return null;
  const [y, mo, d] = [dateM[1], dateM[2], dateM[3]].map(Number);

  const startM = text.match(/시작\s*시간\s*[:：]?\s*(\d{1,2})\s*[:시]\s*(\d{2})?/);
  const endM = text.match(/종료\s*시간\s*[:：]?\s*(\d{1,2})\s*[:시]\s*(\d{2})?/);

  // 상품명: 공간 키워드가 들어간 첫 줄
  const product = (text.split('\n').map(s => s.trim())
    .find(s => /1F|B1|1층|지하|전체|파티|대관/i.test(s) && s.length < 60) || '대관').replace(/\s+/g, ' ');

  let start, end, allDay = false;
  if (startM && endM) {
    start = new Date(y, mo - 1, d, +startM[1], +(startM[2] || 0));
    end = new Date(y, mo - 1, d, +endM[1], +(endM[2] || 0));
    if (end <= start) end.setDate(end.getDate() + 1); // 자정 넘김
  } else {
    // 시간이 없으면 안전하게 하루 전체를 막는다
    start = new Date(y, mo - 1, d); end = new Date(y, mo - 1, d + 1); allDay = true;
  }
  return { no, cancel, product, start, end, allDay };
}

function upsertBooking_(cal, info) {
  const tag = `imweb#${info.no}`;
  findByTag_(cal, info, tag).forEach(e => e.deleteEvent()); // 변경 시 다시 만듦
  const title = `아임웹 · ${info.product}`;
  const ev = info.allDay
    ? cal.createAllDayEvent(title, info.start, { description: tag })
    : cal.createEvent(title, info.start, info.end, { description: tag });
  ev.setTransparency(CalendarApp.EventTransparency.OPAQUE);
}

function deleteBooking_(cal, info) {
  findByTag_(cal, info, `imweb#${info.no}`).forEach(e => e.deleteEvent());
}

function findByTag_(cal, info, tag) {
  const from = new Date(info.start); from.setDate(from.getDate() - 1);
  const to = new Date(info.end); to.setDate(to.getDate() + 1);
  return cal.getEvents(from, to).filter(e => (e.getDescription() || '').includes(tag));
}

function getCalendar_() {
  const found = CalendarApp.getCalendarsByName(CONFIG.CALENDAR_NAME);
  if (found.length) return found[0];
  return CalendarApp.createCalendar(CONFIG.CALENDAR_NAME, { timeZone: 'Asia/Seoul' });
}

function getLabel_(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

/** 처음 한 번 실행: 5분마다 자동 실행 등록 */
function installTrigger() {
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'syncImwebMails')
    .forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('syncImwebMails').timeBased().everyMinutes(5).create();
  getCalendar_();
}

/** 메일 형식 확인용: 실제 메일 본문을 붙여 넣고 실행 → 로그에서 결과 확인 */
function testParse() {
  const subject = '[Afterwork Studio] 예약이 완료되었습니다';
  const body = `예약번호 : 202612090263679
객실/자리 : 1F&B1 인원무제한
이용기간 : 2026-12-20 1일
시작시간 : 14:30
종료시간 : 16:30`;
  Logger.log(JSON.stringify(parseImwebMail(subject, body)));
}

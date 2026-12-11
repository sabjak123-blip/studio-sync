# 스튜디오 예약 통합 동기화

스페이스클라우드·아워플레이스·아임웹 예약을 15분마다 모아서

- 고객용 **예약 현황 달력**(아임웹에 삽입, 카카오·네이버 채널 링크용)
- 아워플레이스 **자동 차단용 iCal 파일**

을 만들어 GitHub Pages에 올립니다. 비용은 들지 않습니다.

```
스페이스클라우드 iCal ×4 ─┐
아워플레이스 iCal ────────┼─▶ GitHub Actions(15분마다) ─▶ GitHub Pages
아임웹 메일 → 구글캘린더 ─┘        공간 겹침 계산            ├ index.html  고객용 달력
                                   개인정보 제거             ├ busy.json   달력 데이터
                                                             └ <토큰>/hourplace-*.ics  아워플레이스 차단용
```

## 공간 겹침 규칙

| 예약 상품 | 쓰는 공간 | 같은 시간에 못 받는 상품 |
|---|---|---|
| 전체대관(1F&B1) | 1층 + 지하 | 전부 |
| 1층 | 1층 | 전체대관 |
| 지하 / 파티룸(지하) | 지하 | 전체대관, 지하, 파티룸 |

아워플레이스·아임웹 일정은 제목에서 공간을 읽습니다(1F·1층 → 1층 / B1·지하·파티 → 지하 / 전체·1F&B1 → 둘 다).
**공간을 알 수 없으면 안전하게 전체를 막습니다.**

---

## 1. GitHub 저장소 만들기 (10분)

1. GitHub에서 **New repository** → 이름 예: `studio-sync` → **Public** 선택
   (무료 계정은 Public이어야 Pages를 쓸 수 있습니다. 예약 주소는 아래 Secrets에 따로 넣어서 공개되지 않습니다.)
2. 이 폴더의 파일을 모두 업로드합니다 (`.github` 폴더 포함).
3. `site/index.html` 맨 아래쪽 `BOOK_LINKS`에 홈페이지 예약 주소와 카카오 채널 주소를 넣습니다.

## 2. 예약 주소를 Secrets에 등록

저장소 **Settings → Secrets and variables → Actions → New repository secret**에서 하나씩 추가합니다.

| 이름 | 넣을 값 |
|---|---|
| `SC_ALL_ICS` | 스페이스클라우드 전체대관 iCal 주소 (product_id=110281) |
| `SC_1F_ICS` | 스페이스클라우드 1층 (product_id=109905) |
| `SC_B1_ICS` | 스페이스클라우드 지하1층 (product_id=110280) |
| `SC_PARTY_ICS` | 스페이스클라우드 파티룸(지하) (product_id=111112) |
| `HP_ALL_ICS` | 아워플레이스 전체 일정 iCal 주소 |
| `IMWEB_ICS` | 3번에서 만드는 구글 캘린더의 **비공개 iCal 주소** |
| `FEED_TOKEN` | 아무도 추측 못 할 영문·숫자 20자 정도 (예: `k7Qm2xR9pT4vW8nL3sY6`) |

> iCal 주소는 그 자체가 열쇠입니다. 코드 파일에 직접 적지 마세요.

## 3. 아임웹 메일 자동 등록 (구글 Apps Script)

1. **아임웹 관리자 → 알림 설정**에서 예약 접수·예약 완료·예약 취소 시 관리자 메일 발송을 켭니다.
2. 메일을 네이버로 받는다면 **네이버 메일 → 환경설정 → 자동전달**로 Gmail 주소에 전달합니다.
3. [script.google.com](https://script.google.com) → 새 프로젝트 → `apps-script/imweb_mail_to_calendar.gs` 내용을 붙여넣기
4. **프로젝트 설정(톱니바퀴) → 시간대: (GMT+09:00) 서울**
5. 실제 아임웹 메일 본문을 `testParse()` 안에 붙여넣고 실행 → 로그에 날짜·시간이 맞게 나오는지 확인
   (안 맞으면 메일 본문을 보내주시면 규칙을 맞춰 드립니다)
6. `installTrigger()` 1번 실행 → 권한 허용 → 이제 5분마다 자동 실행
7. 구글 캘린더 → **'아임웹 예약' 캘린더 설정 → 비공개 주소(iCal 형식)** 복사 → Secrets의 `IMWEB_ICS`에 등록

읽지 못한 메일은 Gmail에 `imweb-확인필요` 라벨이 붙습니다. 그 메일만 직접 확인하면 됩니다.
취소는 **취소 확정 메일**에서만 일정을 지웁니다(취소요청 단계에서는 계속 막아둠).

## 4. 실행·배포

1. 저장소 **Settings → Pages → Source: GitHub Actions**
2. **Actions → 예약 동기화 → Run workflow**
3. 완료되면 달력 주소: `https://<아이디>.github.io/studio-sync/`

이후에는 15분마다 자동으로 돌아갑니다(GitHub 사정으로 몇 분 늦어질 수 있음).
**한 채널이라도 읽기에 실패하면 새로 배포하지 않고 이전 달력을 유지합니다.** (일부만 반영된 차단 파일이 나가 중복예약이 생기는 것을 막기 위함) 실패 시 GitHub가 메일로 알려줍니다.

## 5. 각 채널에 연결

**아임웹 홈페이지** — 코드 위젯(HTML)에 붙여넣기
```html
<iframe src="https://<아이디>.github.io/studio-sync/?embed=1" style="width:100%;height:820px;border:0" loading="lazy"></iframe>
```

**아워플레이스** — 캘린더 연동 → 외부 캘린더 가져오기
- 옵션별로 등록할 수 있으면: 전체 → `hourplace-all.ics`, 1층 → `hourplace-1f.ics`, 지하 → `hourplace-b1.ics`
- 장소 하나에만 등록된다면: `hourplace-all.ics`
- 주소: `https://<아이디>.github.io/studio-sync/<FEED_TOKEN>/hourplace-all.ics`
- 아워플레이스 자기 예약은 이 파일에서 빠져 있어서 중복으로 막히지 않습니다.

**카카오톡 채널 / 네이버 톡톡** — 채널 홈 버튼·자동응답에 달력 주소를 "예약 현황 보기"로 연결

**스페이스클라우드** — 외부 일정 가져오기를 지원하지 않아 차단만 자동화되지 않습니다.
다른 채널 예약 시간은 호스트센터에서 막거나, 채널매니저(예: 공간히어로)에 `all.ics`를 연결하는 방안을 검토하세요.

## 참고

- `busy.json`에는 시간과 공간(1층/지하)만 있고 이름·연락처·채널명은 없습니다.
- GitHub는 60일 동안 활동이 없으면 자동 실행을 멈추므로, `keepalive.yml`이 매달 1일 작은 기록을 남깁니다.
- 직접 입력용 구글 캘린더를 추가로 쓰려면 그 비공개 iCal 주소를 `MANUAL_ICS` Secret으로 넣으면 됩니다(제목에 1층/지하/전체 표기).

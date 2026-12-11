# 배포 안내 — 사주 서재

이 폴더(`saju-public/`) 하나로 사이트가 완성됩니다.
프로그래머가 아니어도 따라 할 수 있게 순서대로 적었습니다. **비용은 0원**입니다.

---

## 0. 먼저 알아 둘 것

- 이 사이트는 **파이썬 표준 라이브러리만** 씁니다. 설치할 패키지가 없습니다.
- 입력한 생년월일은 **어디에도 저장하지 않습니다.** 계산에만 쓰고 버립니다.
- 무료 운영 모드(기본)는 API 키가 필요 없습니다. AI로 문장을 다듬고 싶을 때만 6장의 선택 설정을 하세요.

폴더 구조:

```
saju-public/
├─ public/            화면(HTML·CSS·JS) — 첫 화면, 입력 폼, 결과 화면
├─ engine.py          만세력 계산 엔진 (기존 saju-ai/engine.py를 그대로 복사)
├─ interpret_public.py  계산 결과를 상담 글로 옮기는 해석기 (기본 모드)
├─ site_api.py        입력 검증 + 리포트 응답
├─ server.py          로컬 실행 서버
├─ api/index.py       Vercel 서버리스 진입점
├─ vercel.json        Vercel 배포 설정
├─ tests/             자동 테스트
├─ tools/verify_browser.py  실제 브라우저 검증 스크립트
└─ screens/           검증 스크린샷
```

---

## 1. 내 컴퓨터에서 먼저 열어 보기 (1분)

### macOS / Linux

터미널을 열고 이 폴더로 이동한 뒤:

```bash
cd saju-public
python3 server.py
```

`사주 서재가 열렸습니다 → http://127.0.0.1:8000` 이라는 문구가 나오면,
브라우저 주소창에 `http://127.0.0.1:8000` 을 입력합니다.

### Windows

1. 이 폴더에서 `Shift` + 마우스 오른쪽 클릭 → **여기서 PowerShell 창 열기**
2. 아래 입력:

```powershell
python server.py
```

파이썬이 없다면 <https://www.python.org/downloads/> 에서 설치하세요.
(설치할 때 **Add Python to PATH** 를 꼭 체크)

서버를 끄려면 터미널에서 `Ctrl + C` 를 누릅니다.

---

## 2. Vercel에 올리기 (무료)

Vercel은 개인 프로젝트를 무료(Hobby)로 호스팅해 주는 서비스입니다.
아래 **둘 중 편한 방법 하나**만 하면 됩니다.

### 방법 A — GitHub에 올린 뒤 Vercel에서 불러오기 (추천)

1. <https://github.com> 가입 → 오른쪽 위 `+` → **New repository**
2. 이름을 `saju-seojae` 로 정하고 **Private** 선택 → **Create repository**
3. 만들어진 화면에서 **uploading an existing file** 링크 클릭
4. `saju-public` 폴더 **안의 파일과 폴더를 전부** 끌어다 놓기
   - `public`, `api`, `data`, `tests`, `tools`, `screens`, `engine.py`, `interpret_public.py`,
     `site_api.py`, `server.py`, `vercel.json`, `requirements.txt`, `.gitignore`
   - ⚠️ `saju-public` 폴더 자체를 넣지 말고, **그 안의 내용**을 넣습니다.
5. **Commit changes** 클릭
6. <https://vercel.com> 에서 GitHub 계정으로 가입 → **Add New… → Project**
7. 방금 만든 `saju-seojae` 저장소 → **Import**
8. 설정 화면에서 아래처럼 두고 **Deploy**:
   - Framework Preset: **Other**
   - Build Command: **비워 둠**
   - Output Directory: **비워 둠**
   - Install Command: **비워 둠**
   - Root Directory: **비워 둠** (저장소 최상단에 파일을 올렸다면)
9. 1~2분 뒤 `https://saju-seojae.vercel.app` 같은 주소가 나옵니다. 그 주소가 사이트 주소입니다.

> 저장소에 `saju-public` 폴더째 올린 경우에는 8번에서 **Root Directory** 를 `saju-public` 로 지정하세요.

### 방법 B — 컴퓨터에서 바로 올리기 (GitHub 없이)

Node.js가 설치되어 있다면 터미널에서:

```bash
cd saju-public
npx vercel
```

질문이 나오면:
- Set up and deploy? **Y**
- Which scope? 본인 계정 선택
- Link to existing project? **N**
- Project name? `saju-seojae` (원하는 이름)
- In which directory is your code located? **./**
- Want to modify these settings? **N**

배포가 끝나면 주소가 출력됩니다. 이후 수정한 내용을 다시 올릴 때는 `npx vercel --prod` 만 입력하면 됩니다.

---

## 3. 배포가 되었는지 확인하기

1. 받은 주소를 휴대폰으로 엽니다(스레드 인앱 브라우저로도 확인).
2. 세 가지 리포트를 각각 한 번씩:
   - 카드 선택 → 이름(선택) → 성별 → 양력 → 생년월일 → **무료로 사주 보기**
   - 결과 화면에서 `PDF로 저장`, `사이트 링크 복사`, **다른 주제로 이어 보기** 가 동작하는지
3. 주소 뒤에 `/api/health` 를 붙여 접속했을 때 아래 같은 문구가 보이면 서버도 정상입니다.

```json
{"ok": true, "service": "사주 서재", ...}
```

---

## 4. 내 도메인 연결하기 (선택)

Vercel 프로젝트 → **Settings → Domains** → `Add` → 가진 도메인 입력 →
안내되는 DNS 레코드(A 또는 CNAME)를 도메인 구매처(가비아·후이즈·Cloudflare 등)에 추가합니다.
반영까지 10분~몇 시간 걸릴 수 있습니다.

---

## 5. 무료로 계속 운영하기

- Vercel **Hobby(무료)** 플랜은 개인 프로젝트에 충분합니다. 카드 등록 없이 시작할 수 있습니다.
- 이 사이트의 요청 하나는 계산이 가볍습니다(수십 밀리초). 무료 한도 안에서 일상적인 방문은 넉넉합니다.
- 무료 한도를 넘으면 Vercel이 알려 줍니다. 그때는 유료 전환이 아니라
  **다른 무료 호스팅(Render, Railway 무료 티어, Cloudflare Workers 등)** 으로 옮겨도 됩니다.
  `server.py` 가 표준 라이브러리 서버라 어디서든 그대로 실행됩니다.
- 방문 통계가 필요하면 Vercel → **Analytics** (무료 범위) 또는 Google Analytics를 붙이면 됩니다.

---

## 6. (선택) AI 모드 — Gemini 무료 등급으로 장문 심층 풀이

기본 모드는 API 키 없이도 3,700~5,700자 리포트를 만듭니다.
AI 모드를 켜면 Gemini가 원국·지장간·격국·용신·오행·십성·합충·신살·대운·2027 세운/월운을 모두 근거로
6챕터를 챕터당 1,600~2,300자의 장문으로 다시 씁니다(전체 9,000~13,000자).
**키가 없거나 오류가 나면 실패한 챕터만 기본 문장으로 돌아가므로 사이트가 멈추지 않습니다.**

1. <https://aistudio.google.com/apikey> 에서 Google 계정으로 로그인 → **Create API key**
2. 키를 복사합니다. (이 키는 절대 `public/` 폴더나 화면 코드에 넣지 마세요)
3. Vercel 프로젝트 → **Settings → Environment Variables** → 추가:
   - Name: `GEMINI_API_KEY`
   - Value: 복사한 키
   - Environments: **Production, Preview, Development** 모두 체크
4. **Deployments** 탭 → 가장 최근 배포 → `…` → **Redeploy**
5. `/api/health` 에서 `"ai_mode": true` 로 바뀌었는지 확인

환경변수(모두 선택):

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `GEMINI_MODEL` | `gemini-3.6-flash` | 첫 모델. 실패하면 코드에 내장된 체인(3.6 → 3.5 → 3.5-lite)을 순서대로 시도 |
| `GEMINI_CHAPTERS_PER_CALL` | `2` | 호출 한 번에 쓸 챕터 수. `1`로 두면 챕터마다 따로 호출(품질 최대, 무료 한도 6배 소모) |
| `GEMINI_TIMEOUT` | `16` | Gemini에 쓸 전체 시간(초). Vercel maxDuration 30초 안에서 동작 |
| `GEMINI_COOLDOWN` | `300` | 429(무료 한도 소진)를 확인한 모델을 이 시간(초) 동안 다시 호출하지 않음 |
| `GEMINI_MAX_OUTPUT_TOKENS` | `32768` | 챕터 2개를 잘리지 않게 받기 위한 출력 토큰 상한(한국어는 글자당 토큰이 많다) |

> 2026-12 기준 `gemini-2.0-flash`/`2.5-flash`/`2.5-flash-lite`는 신규 사용자에게 404로 막혀 있어 체인에서 뺐습니다.
> 무료 등급은 **모델당 하루 20회** 수준이라 한 리포트가 2~3회를 씁니다.
> 한도에 걸리면 그 챕터만 기본 모드로 처리되고, **429는 모델별로 5분간 기억해 다음 요청은 그 모델을 건너뛰므로
> 한도 소진 후 응답은 1초 안에 기본 모드로 끝납니다**(예전에는 22초까지 대기).

---

## 7. 문제가 생겼을 때

| 증상 | 원인과 해결 |
| --- | --- |
| 화면은 나오는데 버튼을 누르면 오류 | `/api/health` 가 열리는지 확인. 열리지 않으면 `api/index.py` 가 배포되었는지 확인 |
| `404: NOT_FOUND` | Root Directory 설정이 틀렸을 가능성. 저장소 최상단에 `public/` 이 있는지 확인 |
| `500` 오류 | Vercel → Deployments → Functions → Logs 에서 `[error]` 확인 |
| 음력 날짜에서 "윤달 확인" 안내 | 실제로 그 해에 윤달이 없거나 날짜가 없는 경우입니다. 윤달 체크를 해제해 보세요 |
| 한글이 깨져 보임 | 브라우저 인코딩 문제입니다. 파일을 UTF-8로 저장했는지 확인 |
| AI 모드인데 글이 그대로 | 키 오류·한도 초과입니다. 로그에 `[gemini] chapters ... fallback` 이 찍힙니다 |

로그는 Vercel 대시보드 → **Deployments → Functions → Logs** 에서 볼 수 있습니다.

---

## 8. 내용을 고치고 다시 올리기

- 문장·해석을 바꾸려면 `interpret_public.py` 의 해당 문단을 수정합니다.
- 화면 문구는 `public/index.html`, 색·글꼴은 `public/styles.css`, 동작은 `public/app.js` 입니다.
- 수정 후 **①내 컴퓨터에서 확인(1장) → ②다시 배포**:
  - GitHub 방법: 수정한 파일을 GitHub에 다시 업로드(Commit)하면 Vercel이 자동으로 다시 배포합니다.
  - CLI 방법: `npx vercel --prod`
- 배포 전에 자동 테스트를 돌리면 실수를 줄일 수 있습니다:

```bash
python3 -m unittest discover -s tests -v
python3 tools/verify_browser.py
```

---

## 9. 운영 원칙 (권장)

- 리포트 하단의 "참고 자료이며 미래를 확정하지 않습니다" 문구는 지우지 마세요.
- 의료·법률·투자·결혼 시기의 확정적 예언으로 읽힐 표현을 넣지 마세요.
- 입력값을 저장하거나 광고·결제를 붙이려면, 그 전에 개인정보 처리방침을 먼저 마련해야 합니다.

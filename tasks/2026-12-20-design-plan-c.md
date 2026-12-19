# 작업 지시서: 디자인 개선 C안 (내비게이션 구조 개편 + 전 페이지 통합 다크 모드)

- **작성일**: 2026-12-20
- **기준 브랜치**: `design/plan-b-tokens-a11y` (`c0fe21a`)
- **작업 브랜치**: `design/plan-c-nav-darkmode` (별도 브랜치 작업, 자동 merge 금지)
- **목적**:
  1. 기존에 `app.css`(`body.theme-dark`, 모바일 전용)·`memes.css`(`prefers-color-scheme: dark`)로 갈라져 있고 나머지 17개 페이지는 미지원이던 다크 모드를 **전 페이지 공통 `auto` / `light` / `dark` 테마 시스템**으로 통합한다.
  2. 최대 19개 테두리 버튼이 2~3줄로 감겨 세로 공간을 많이 차지하던 상단 메뉴를 **조용한 고스트 탭 + `YeYe홈 ▾` 3×3 드롭다운(데스크톱) / 바텀 시트(모바일)** 구조로 개편한다.

---

## 1. 작업 원칙 및 제약

1. **기존 `localStorage` 키 호환**: [app-feed.js](file:///e:/git/board_scraper/app/static/app-feed.js)가 이미 사용 중인 `localStorage.theme` (`'auto' | 'light' | 'dark'`)을 그대로 재사용한다.
2. **기존 DOM·접근성 규약 유지**:
   - 모든 메뉴 링크에 `data-nav="<key>"`, 현재 페이지에 `aria-current="page"` 유지.
   - `YeYe홈 ▾` 트리거에 `aria-expanded`, `aria-controls`, `aria-haspopup="menu"` 적용.
   - `Escape` 키 및 바깥 클릭 시 드롭다운/바텀 시트가 닫힌다.
   - `YeYe홈` 앱 내부(`html.in-app`)에서는 기존처럼 `.site-top`을 숨긴다.
   - 비밀 메뉴(`동영상`, 대시보드 제목 5탭 공개) 동작과 `data-badge` 새 글 수 표시는 그대로 유지한다.
3. **기존 E2E 영향 고지**:
   - `tests/e2e_nav.py`는 기존 평면 19칸 한 줄/두 줄 그리드 구조를 검증하므로, 본 개편을 `main`에 병합할 때 사용자 확인 후 `e2e_nav.py`를 드롭다운/바텀 시트 구조에 맞춰 갱신한다(임의로 테스트를 훼손하지 않는다).
4. **WCAG 2.1 AA 대비 기준 (다크 모드 포함)**:
   - 다크 표면(`#181B21`) 위 `--text` `#E8EAED`, `--muted` `#9BA3B0` (6.52:1), `--faint` `#868E9B` (5.22:1), `--read-text` `#838B98` (4.99:1) 모두 4.5:1 이상 유지.

---

## 2. 통합 다크 모드 설계

### 2.1 테마 상태 및 전환 (`app/static/nav.js`)
- `THEME_KEY = 'theme'`, 값: `'auto' | 'light' | 'dark'` (기본값 `'auto'`).
- `applyTheme()`:
  - OS `prefers-color-scheme: dark` 감지와 `localStorage.theme` 조합으로 `dark` 여부 결정 (데스크톱·모바일 **모두** 적용).
  - `document.documentElement.classList.toggle('theme-dark', dark)` 및 `document.body.classList.toggle('theme-dark', dark)` (CSS 호환성 보장).
  - `document.documentElement.dataset.theme = dark ? 'dark' : 'light'` 및 `dataset.themePref = pref`.
  - `<meta name="theme-color">`를 다크 `#181B21` / 라이트 `#F4F5F7` (`index.html` `#FFFFFF`)로 동기화.
  - 커스텀 이벤트 `site-theme-change`를 `window`에 발생시켜 페이지별 버튼/UI가 즉시 동기화되도록 한다.
- `window.siteNav.setTheme(pref)`, `window.siteNav.cycleTheme()`, `window.siteNav.getTheme()` 공개.
- **상단 바 테마 전환 버튼**:
  - `.site-top-row .site-top-tools`에 아이콘 버튼(`.site-theme-btn`) 자동 삽입 (`auto` 모니터 · `light` 해 · `dark` 달 SVG, `title`/`aria-label`로 현재 모드 안내).
  - `index.html`(`.topbar-actions`)에도 동일 버튼(`.site-theme-btn`)을 연결하고, [app-feed.js](file:///e:/git/board_scraper/app/static/app-feed.js)의 `applyTheme()`/`setTheme()`이 `window.siteNav`와 동일한 키·클래스로 동기화되도록 수정(데스크톱에서도 다크 모드 허용).

### 2.2 공통 다크 토큰 (`app/static/tokens.css`)
- `html.theme-dark, body.theme-dark`에 공통 어두운 토큰 선언(`color-scheme: dark`):
  - `--bg: #0F1115`, `--surface: #181B21`, `--surface-muted: #1F232B`, `--soft: #252A33`
  - `--border: #2C313A`, `--border-soft: #262A32`, `--border-strong: #3A404A`, `--divider: #262A32`
  - `--text: #E8EAED`, `--text-body: #D6D9DE`, `--text-2: #C3C7CE`, `--text-3: #A4AAB4`
  - `--muted: #9BA3B0`, `--faint: #868E9B`, `--read-text: #838B98`
  - `--accent: #6EA2FF`, `--accent-ink: #93B8FF`, `--accent-weak: #1C2740`
  - `--ok: #34D399`, `--bad: #F87171`, `--warn: #FB923C`, `--orange: #F59E6B`, `--orange-weak: #2D1E15`
  - `--ev: #34D399`, `--ev-weak: #132C24`
  - `--brand: #E8EAED`, `--brand-soft: #3B3112`, `--brand-line: #EAB308`, `--pop: #FACC15`
  - `--green: #34D399`, `--green-bg: #132C24`, `--green-line: #2E8B6E`, `--green-text: #8DE2C5`
  - `--amber: #F5B563`, `--amber-bg: #2D2312`, `--blue: #93C5FD`, `--blue-bg: #172A45`
  - `--up: #F87171`, `--down: #60A5FA`, `--up-bg: #3A1D20`, `--down-bg: #172A45`, `--hl: #1A2438`
- **주요 고정 배경/컴포넌트 다크 보정** (`tokens.css` 및 `memes.css`·`tabbar.css`·`ev.html`·`sudoku.css`):
  - `body`, `input`, `select`, `textarea`, `button`: 변수 기반으로 자연스럽게 전환.
  - `.tabbar`: `#181B21` 배경, `#2C313A` 상단 선, 활성 탭 `#FFFFFF`, 비활성 `#9BA3B0`.
  - `memes.css`: 기존 `@media (prefers-color-scheme: dark)` 자동 고정 규칙을 `html.theme-dark` / `body.theme-dark` 기반으로 전환해 사용자가 `'light'`를 고르면 OS가 다크여도 밝게 보이도록 개선.
  - `ev.html`: 다크 모드에서 `--bg`/`--card`/`--ink`/`--sub`/`--line`/`--ev-soft`/`--ice-soft` 및 `.summary`·`input`·`button` 가독성 보정.
  - `sudoku.css`: 다크 모드에서 눈부심 없는 어두운 종이/슬레이트 톤(`--paper: #1C1E22`, `--paper-2: #24272D`, `--desk: #111317`, `--ink: #E8EAED`, `--pen: #8AB4FF`).
  - `ledger.css` / `yeye.css` / `cards.css` / `duty.css` / `dashboard.css`: 밝은 파스텔 고정 배경(`.inbox`, `.inbox-card`, `.cal .day.hol`, `.card-icon.*`, `.disc-box`, `.setup`, `.chip-rate`)의 다크 대비 보정.

---

## 3. 내비게이션 리디자인 (`app/static/nav.js` · `app/static/nav.css`)

### 3.1 데스크톱 (`> 820px`)
- 기본(비활성) 탭은 **테두리 없는 고스트 스타일**(`background: transparent; border-color: transparent;`), hover 시에만 은은한 `--soft` 바탕 표시.
- 현재 페이지(`.is-current`)만 **강조 알약(solid pill)** (`background: var(--accent, #185FA5)` / `color: #FFFFFF`)으로 명확한 시각적 기준점 제공.
- `YeYe홈` 묶음(2개 이상 보일 때):
  - 기존 9개 버튼을 상단 바에 펼쳐 놓던 대신 **`YeYe홈 ▾` 드롭다운 버튼**(`.site-nav-group-toggle`) 1개로 축소 → 상단 메뉴 폭 약 40~45% 절감.
  - 현재 페이지가 `YeYe홈` 앱 안이면 버튼에 **`YeYe홈 · 가계부 ▾`**처럼 현재 탭 이름을 함께 보여 주고 활성화 톤(`is-current-group`) 적용.
  - 클릭 시 바로 아래 **3×3 격자 팝오버**(`.site-nav-popover`)가 열리며, 각 앱 아이콘·이름·배지를 큼직하고 보기 좋게 배치.

### 3.2 모바일 (`<= 820px`)
- 상단 바에는 일반(핵심) 메뉴만 **컴팩트 1줄**(`flex` 가로 스크롤 또는 최대 8칸 슬림 그리드) + **`YeYe홈 ▾` 버튼**을 배치해 세로 점유 높이를 대폭 줄인다.
- `YeYe홈 ▾` 클릭 시 화면 아래에서 부드럽게 올라오는 **모바일 바텀 시트**(`.site-nav-popover` + 배경 딤 `.site-nav-backdrop`)로 3×3 큰 터치 타일(`min-height: 68px`) 제공.
- 드래그 대신 상단 핸들 + 닫기 버튼 + 바깥 터치 + `Esc` 키로 즉시 닫힘.

---

## 4. 시안 파일
- `mockups/design-plan-c.html`:
  - **라이트 / 다크 / 시스템** 실시간 전환 미리보기
  - **Before vs After** 상단 바 비교 (19칸 밀집 → 고스트 탭 + `YeYe홈 ▾` 3×3 드롭다운)
  - **모바일(390px)** 상단 바 높이 비교 & 인터랙티브 `YeYe홈` 바텀 시트 미리보기

---

## 5. 검증 계획
1. 정적 검증 스크립트:
   - 라이트 + 다크 모드 주요 텍스트/배경 WCAG AA 대비 >= 4.5:1 확인
   - `nav.js` / `app-feed.js` 문법 체크 (`node --check` 가능 시 실행, 아니면 Python/Playwright·Selenium 콘솔 에러 확인)
   - `app/static/memes.css`에 강제 `@media (prefers-color-scheme: dark)` 오버라이드가 남지 않았는지 확인
2. 실제 브라우저(Headless Chrome):
   - `test_web_requests.py`, `e2e_ev_presets.py`, `e2e_memes.py` 실행 통과
   - 임시 Selenium 검증: `/`, `/board/`, `/memes/`, `/ledger/`, `/duty/`, `/ev/`, `/games/sudoku/`에서 `theme-btn`으로 라이트/다크 전환 정상 동작, `YeYe홈 ▾` 팝오버/바텀 시트 열기·닫기(`Escape`·바깥 클릭)·현재 페이지 표시 확인, 가로 스크롤(`scrollWidth <= innerWidth`) 없음 확인
3. `git diff --stat` 검토 및 `design/plan-c-nav-darkmode` 브랜치 커밋 (`CLAUDE.md` 제외).

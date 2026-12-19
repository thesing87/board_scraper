# 작업 지시서: 디자인 개선 B안 (공통 토큰 정돈 + 가독성·접근성·모바일 UX 개선)

- **작성일**: 2026-12-20
- **기준 브랜치**: `main` (`98c0755`)
- **작업 브랜치**: `design/plan-b-tokens-a11y` (별도 브랜치 작업, 자동 merge 금지)
- **목적**: 전체 웹 페이지(`app/static/*`)와 Android 앱(`android/ledger-notify/`)의 디자인 토큰을 단일화하고, WCAG 2.1 AA 명도 대비·최소 글자 크기·터치 타깃·키보드 포커스·모션 감소·브랜드 색 일관성을 개선한다.
- **범위 제외 (C안 대상)**: 상단 내비게이션 구조 개편(드롭다운/더보기/사이드 레일), 전 페이지 다크 모드 통합은 이 작업에서 하지 않는다.

---

## 1. 작업 원칙 및 제약

1. **기존 레이아웃·기능 보존**: 기존 `tests/e2e_nav.py`, `tests/test_*.py` 통과를 유지한다.
   - `tests/e2e_nav.py`는 `820px` 미만에서 `.site-nav.is-compact` 적용을 검증하므로, `nav.css` 모바일 전환점도 `max-width: 820px`로 통일한다.
   - `tests/e2e_nav.py`는 모든 페이지에서 `.site-nav [data-nav=ev]`의 `height`·`fontSize`·`borderRadius`·`width`가 동일해야 한다.
2. **스도쿠(`sudoku.css`) 테마 보존**: 감성 종이 테마(`#FBF8F1`, `#FFFDF8`, `#E2D9C7`, `#1F4E9C`)는 의도된 디자인이므로 덮어쓰지 않고 `tokens.css` 뒤에서 페이지별 `:root`로 오버라이드한다.
3. **기존 다크 모드 보존**:
   - `app.css`의 `body.theme-dark`와 `memes.css`의 `@media (prefers-color-scheme: dark)`는 유지한다.
   - 단, `memes.css` 다크 모드의 `--faint` 대비와 `nav.css` `.site-nav-group` 다크 모드 가독성, `.feature-denied`의 라이트 페이지 오작동은 보정한다.
4. **정적 파일 등록 필수**: `app/web_server.py`의 `STATIC_FILES` 딕셔너리에 새 정적 CSS(`/tokens.css`)를 반드시 등록한다.
5. **보안/CSP 준수**: 외부 CDN 폰트 링크는 추가하지 않는다(로컬/NAS 오프라인 환경 유지).

---

## 2. 공통 디자인 토큰 (`app/static/tokens.css`)

새 파일 `app/static/tokens.css`를 만들고 모든 HTML 페이지에서 **가장 먼저** 로드한다.

### 2.1 기본 색상 토큰 (WCAG 2.1 AA >= 4.5:1 검증 기준)

| 토큰 | 기존 값 | 변경 값 | 비고 (대비율) |
|---|---|---|---|
| `--bg` | `#F4F5F7` | `#F4F5F7` | 유지 |
| `--surface` | `#FFFFFF` | `#FFFFFF` | 유지 |
| `--surface-muted` | `#F6F7F9` / `#F9FAFB` | `#F6F7F9` | 공통 기본값 |
| `--soft` | `#F3F4F6` | `#F3F4F6` | 유지 |
| `--border` | `#E5E7EB` | `#E5E7EB` | 유지 |
| `--border-soft` | `#EEF0F3` | `#EEF0F3` | `app.css`·`interior.css` 공용 |
| `--border-strong` | (미정의) | `#CBD0D8` | `app.css` 미정의 변수 해소 |
| `--divider` | `#F1F2F4` | `#F1F2F4` | 유지 |
| `--text` | `#111827` | `#111827` | 17.74:1 on `#FFFFFF` |
| `--text-2` | `#374151` | `#374151` | 10.31:1 on `#FFFFFF` |
| `--muted` | `#5F6673` | `#525A66` | **6.92:1** on `#FFFFFF`, **6.35:1** on `#F4F5F7` |
| `--faint` | `#8B919C` (3.17:1) | `#69717E` | **4.92:1** on `#FFFFFF`, **4.51:1** on `#F4F5F7` |
| `--read-text` | `#A0A6B1` (2.45:1) | `#6D7582` | **4.66:1** on `#FFFFFF` (안 읽은 굵은 `#111827`과 위계 유지) |
| `--accent` | `#2563EB` | `#2563EB` | 유지 |
| `--accent-ink` | `#1D4ED8` | `#1D4ED8` | 6.70:1 on `#FFFFFF` |
| `--accent-weak` | `#EEF3FE` | `#EEF3FE` | 유지 |
| `--ok` | `#16A34A` / `#0F9D7A` | `#0B7A5E` | 흰 글자 대비 **5.26:1** |
| `--bad` | `#DC2626` | `#DC2626` | 4.83:1 on `#FFFFFF` |
| `--warn` | `#C2410C` | `#C2410C` | 5.17:1 on `#FFFFFF` |
| `--ev` | `#0F9D7A` (3.43:1) | `#0B7A5E` | **5.26:1** w/ `#FFFFFF`, **4.67:1** on `#E3F5EF` |
| `--ev-weak` | `#E3F5EF` | `#E3F5EF` | 유지 |
| `--radius-sm` | 혼재 | `8px` | 버튼·입력 |
| `--radius-md` | 혼재 | `10px` | 소형 카드·세그먼트 |
| `--radius-lg` | `12/14/16/18px` | `14px` | 기본 카드 |
| `--radius-pill` | `99px` / `999px` | `999px` | 배지·칩 |
| `--z-sticky` | `50` | `50` | 상단 바 |
| `--z-tabbar` | `900` | `900` | 하단 탭바 |
| `--z-modal` | `1000` | `1000` | 모달·오버레이 |
| `--z-sheet` | `1100` | `1100` | 상위 시트 |
| `--z-toast` | `2000` | `2000` | 토스트 |
| `--z-denied` | `2100` | `2100` | 권한 차단 화면 |

### 2.2 전역 접근성 기본 규칙 (`tokens.css`)

- `:focus-visible`: `outline: 2px solid var(--accent, #2563EB); outline-offset: 2px;`
- `@media (prefers-reduced-motion: reduce)`: 전역 `animation-duration`·`transition-duration`을 `0.01ms !important`로 축소하고 `scroll-behavior: auto !important` 적용.
- `box-sizing`이나 `body` 마진 리셋은 기존 페이지별 레이아웃에 영향을 주지 않도록 최소한으로 두고(기존 각 CSS의 리셋 유지), 공통 변수·포커스·모션 규칙을 안정적으로 제공한다.

---

## 3. 세부 작업 항목 (체크리스트)

### 3.1 `app/static/tokens.css` 추가 및 `app/web_server.py` 등록
- `app/static/tokens.css` 생성
- `app/web_server.py` `STATIC_FILES`에 `'/tokens.css': ('tokens.css', 'text/css; charset=utf-8')` 추가

### 3.2 HTML `<head>` 정리 및 로드 순서 통일 (20개 HTML)
- 로드 순서: `/tokens.css` → `/<page>.css` → `/nav.css` → (`/tabbar.css`)
- 정리 대상 순서 불일치 페이지:
  - `admin.html`: `nav.css → admin.css` → `tokens.css → admin.css → nav.css`
  - `charger.html`: `nav.css → charger.css` → `tokens.css → charger.css → nav.css`
  - `yeye.html`: `yeye.css → tabbar.css → nav.css` → `tokens.css → yeye.css → nav.css → tabbar.css`
  - `ev.html`: `tokens.css` 추가 및 `nav.css`를 `<head>` 안으로 정리 (인라인 `<style>`는 기존 `ev.html`을 직접 읽는 테스트 여부 확인 후 안전하게 유지하거나 토큰만 연계)
- 누락된 PWA 메타(`manifest.webmanifest`, `apple-touch-icon`, `theme-color`, `rel="icon"`) 추가:
  - `admin.html`, `charger.html`, `ev.html`, `yeye.html`

### 3.3 명도 대비 보정 (CSS + 소수 JS 인라인 색)
- 각 페이지 CSS에서 `--muted`, `--faint`, `--read-text` 하드코딩 정의가 `tokens.css`의 저대비 옛 값으로 덮어쓰지 않도록 제거하거나 개선 값으로 갱신:
  - `--muted: #5F6673` → `#525A66` (또는 `tokens.css` 상속)
  - `--faint: #8B919C` → `#69717E` (또는 `tokens.css` 상속)
  - `--read-text: #A0A6B1` → `#6D7582` (또는 `tokens.css` 상속)
  - 하드코딩 `#8B919C` (`apt.css`, `dashboard.css`, `dashboard.js`, `stocks.js`, `ledger.js`) → `var(--faint, #69717E)` 또는 `#69717E` (SVG/JS는 `#69717E`)
- `memes.css` 다크 모드: `--faint: #6B7280` → `#868E9B` (5.03:1 on `#181B21`)
- `duty.css`: 일요일/공휴일 `#D85A30` → `#C2410C` (5.17:1 on `#FFFFFF`, 4.89:1 on `#FFF7F4`), 토요일 `#378ADD` → `#1D4ED8` (6.70:1 on `#FFFFFF`)
- `ev.html`: `--ev: #0F9D7A` → `#0B7A5E` (5.26:1 with `#FFFFFF`, 데스크톱 요약·버튼 모두 통과)
- `dashboard.css`: `--ev: #0F9D7A` → `#0B7A5E` (아이콘 대비 4.67:1 on `#E3F5EF`)

### 3.4 초소형 글자(10px 미만) 상향
- `duty.css`: `8px`, `8.5px`, `9px` → 최소 `10px`
- `karaoke.css`: `8.5px` → `10px`
- `ledger.css`: `8.5px`, `9px`, `9.5px` → `10px`
- `nav.css`: 모바일 배지 `9px` → `10px` (`min-width: 15px; height: 15px; line-height: 15px;`)
- `sudoku.css`: `9.5px` → `10.5px`

### 3.5 터치 타깃 보강 (시각 변화 최소화)
- `@media (pointer: coarse)` 조건에서 초소형 버튼/칩/아이콘 버튼(`height <= 28px`)의 터치 영역을 넓히거나 최소 높이를 `32px~36px`로 상향:
  - `cards.css`: `.chips .c button`, `.sugg button`, `.colors button`
  - `duty.css`: `.today-btn`
  - `interior.css`: `.av-sw button`
  - `ledger.css`: `.seg.small button`, `.icon.sm`
  - `memo.css`: `.chip`, `.items .row .x`
  - `stocks.css`: `.lv button`, `.view-tg button`, `.w-modes button`, `.chips button`
  - `yeye.css`: 기본 `button`에 누락된 `padding: 0 12px` 추가

### 3.6 미정의 변수 해소 & 브랜드 색·전환점 통일
- `interior.css`: `var(--line, #eef0f3)` → `var(--border-soft, #EEF0F3)`
- `ledger.css`: `var(--accent, #1D9E75)` → `#1D9E75` 또는 `--green`
- `nav.css`:
  - `@media (max-width: 899px)` → `@media (max-width: 820px)` (`nav.js` `narrow` 쿼리 및 `ev.html` `min-width: 821px`와 일치)
  - `prefers-color-scheme: dark` 블록을 `body.theme-dark` 및 `memes.html` 다크 모드에서도 `.site-nav-group`이 자연스럽게 어두운 톤이 되도록 정리하고, 라이트 전용 페이지에서는 `.feature-denied`가 억지로 다크가 되지 않도록 `html` 클래스 기반 또는 안전한 조건으로 개선
  - `nav.css` `.site-top-mark`는 페이지별 고유 색 사용
- **브랜드 색 통일** (`nav.js` ↔ HTML `.site-top-mark` ↔ `dashboard.css` ↔ `ev.html` ↔ `charger.html`):
  - `home` (대시보드): `#2563EB` (`nav.js` 기존 `#374151` → `#2563EB`)
  - `charger` (충전기): `#0E9F6E` (`charger.html` 마크 기존 `#0F9D7A` → `#0E9F6E`)
  - `ev` (유지비): `#0B7A5E` (`nav.js`·`ev.html` 마크·`dashboard.css` 통일)
  - `stats` (통계): `#475569` (`nav.js` 기존 `#5F5E5A` → `#475569`)
  - `apt` (실거래가): `dashboard.css` `.card-icon.is-apt` 기존 초록(`--ev-weak`/`--ev`) → 자주색(`#F9EBF0` / `#993556`, `nav.js`·`apt.html`과 통일)

### 3.7 Android 앱 색상 정합성 (`android/ledger-notify/app/src/main/res/values/styles.xml`)
- `bg`: `#F6F7F5` → `#F4F5F7`
- `text`: `#1F2328` → `#111827`
- `muted`: `#6B7280` → `#525A66`
- `bad`: `#C0392B` → `#DC2626`
- `tab_dim`: `#9A9A9A` (2.81:1) → `#666666` (**5.74:1** on `#FFFFFF`)

### 3.8 시안 파일
- `mockups/design-plan-b.html`: Before / After 비교 시안(명도 대비, 최소 폰트, 터치 영역, 브랜드 색, 다크 모드 `site-nav-group`, Android 탭 색)을 단독 HTML로 생성한다.

---

## 4. 검증 계획

1. 정적 디자인 감사 스크립트 재실행:
   - 모든 주요 라이트/다크 텍스트 대비 >= 4.5:1 확인
   - `10px` 미만 `font-size` 0건 확인
   - `nav.js` ↔ HTML 마크 ↔ `dashboard.css` 브랜드 색 불일치(의도된 `sudoku` 테마 제외) 0건 확인
   - 20개 HTML 모두 `/tokens.css` 최우선 로드 및 `manifest.webmanifest`·`theme-color`·`icon` 포함 확인
   - `interior.css` `--line`, `ledger.css` `--accent` 등 미정의 변수 해소 확인
2. Python 테스트 실행:
   - `e:\git\board_scraper\.venv\Scripts\python.exe tests/run_tests.py --offline` (또는 단위/E2E 핵심 테스트 선별 실행)
   - 특히 `tests/e2e_nav.py`, `tests/test_web_requests.py` 등 정적 서빙/내비게이션 관련 테스트 확인
3. `git diff --stat` 검토 및 `design/plan-b-tokens-a11y` 브랜치 커밋 (untracked `CLAUDE.md`는 커밋 제외).

---

## 5. 다른 AI를 위한 재현 팁

- 이 파일(`tasks/2026-12-20-design-plan-b.md`)과 `mockups/design-plan-b.html`을 먼저 읽고 3절 체크리스트 순서대로 적용한다.
- 색상 대비 검증 공식은 WCAG 2.1 relative luminance `(L1 + 0.05) / (L2 + 0.05)`를 사용한다.
- `app/web_server.py` `STATIC_FILES` 등록을 빠뜨리면 `/tokens.css`가 404가 되므로 반드시 확인한다.
- `main`으로 병합하거나 배포하지 말고, 브랜치 작업 완료 후 사용자에게 결과·시안·병합 여부를 안내한다.

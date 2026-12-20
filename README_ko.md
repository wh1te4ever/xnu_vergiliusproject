# xnu_vergiliusproject

[English](README.md) | **한국어**

macOS 커널(XNU)의 구조체, 공용체(union), 열거형, typedef, C++ 클래스, 함수, 전역 변수, 심볼을
**macOS 버전별 / 칩(SoC)별**로 바로 찾아볼 수 있는 정적 웹사이트입니다.
Windows 커널용 [Vergilius Project](https://www.vergiliusproject.com/)에서 영감을 받았습니다(공식 프로젝트와는 무관합니다).

사이트: https://wh1te4ever.github.io/xnu_vergiliusproject/

모든 데이터는 Apple Kernel Debug Kit(KDK)에 들어 있는 `.dSYM`의 DWARF 디버그 정보에서 자동으로 추출합니다.
사람이 손으로 적은 내용이 없으므로 이름, 크기, 오프셋은 해당 커널을 빌드한 컴파일러가 만든 값과 같습니다.

## 포함된 커널

| macOS | XNU | 커널 | SoC |
|---|---|---|---|
| 12.0.1 (21A559) | xnu-8019.41.5 | `kernel.release.t8101` | Apple M1 (T8101/T8103 보드 구성) |
| 12.0.1 (21A559) | xnu-8019.41.5 | `kernel.release.t6000` | Apple M1 Pro / Max / Ultra |
| 13.0 (22A380) | xnu-8792.41.9 | `kernel.release.t8103` | Apple M1 |
| 13.0 (22A380) | xnu-8792.41.9 | `kernel.release.t6000` | Apple M1 Pro / Max / Ultra |

홈에는 macOS 버전 목록(XNU 버전 포함)이 있고, 버전을 고르면 그 버전의 칩별 커널 목록이 나옵니다.
커널마다 다음 페이지가 생성됩니다.

- 타입마다 한 페이지 (struct / class / union / enum / typedef): Vergilius 형식의 정의와 `//0x..` 오프셋,
  비트필드 위치, arm64e `__ptrauth` 한정자, 익명 struct/union 인라인 표시, C++ 기반 클래스·정적 멤버·
  멤버 함수(vtable 오프셋 포함), 정의 위치(파일:줄), "Used in"(이 타입을 참조하는 타입)
- 종류별 목록과 전체 타입 한 페이지 목록 (브라우저의 "찾기"로 검색)
- 함수 목록: 주소(unslid), 크기, 소스 위치, 프로토타입 (인라인 전용 함수 포함)
- 전역/파일 범위 변수 목록: 주소, 소스 위치, 선언
- 심볼 테이블(`nm` 형식): dSYM의 LC_SYMTAB 전체 (로컬 심볼 포함)

소스 위치는 디버그 정보에 기록된 파일과 줄을 글자로만 보여 주고, 소스 코드로 링크하지 않습니다.
Apple이 모든 KDK 빌드의 xnu 소스를 공개하지는 않기 때문입니다.

## 옛날 브라우저 호환성

- HTML 4.01 Transitional, CSS·JavaScript·프레임·이미지 없음, 표시 관련 속성은 HTML 3.2 속성만 사용
- 모든 파일은 ASCII 전용 (비 ASCII 문자는 `&#NNN;`로 변환)
- 모든 링크는 상대 경로이며 `index.html`까지 파일 이름을 명시하므로, 저장소를 내려받아 `file://`로 열어도 그대로 탐색됩니다
- 외부 링크는 Vergilius Project 소개 링크 하나뿐입니다
- 큰 목록은 1000개 단위로 나누어 수 MB짜리 문서가 생기지 않게 함 (`alltypes.html` 제외, 약 850KB)
- 무작위 973쪽을 HTML Tidy(HTML 4.01)로 검사해 경고 0건, 내부 링크 약 93만 개 전수 검사에서 깨진 링크 0건

참고: `*.github.io` 도메인은 HTTPS가 강제되어 최신 TLS를 지원하지 않는 아주 오래된 브라우저는 접속할 수 없습니다.
그런 환경에서는 저장소 ZIP을 내려받아 `docs/index.html`을 직접 열거나, 커스텀 도메인을 연결한 뒤
"Enforce HTTPS"를 끄고 HTTP로 서비스하면 됩니다.

## 저장소 구조

```
kernels.json          사이트에 넣을 커널 목록, SoC 설명
tools/machodwarf.py   의존성 없는 Mach-O + DWARF(v2~v5) 파서
tools/extract.py      KDK 커널 -> data/<macOS>_<빌드>/<커널>.json.gz
tools/build_site.py   data/ -> docs/ (정적 HTML)
data/                 추출된 데이터 (KDK 없이도 사이트를 다시 만들 수 있음)
docs/                 생성된 사이트 (GitHub Pages가 이 폴더를 서비스)
```

`/usr/bin/python3`(3.9 이상)만 있으면 되고, pip 패키지는 필요 없습니다.

## 사이트 다시 만들기 / 커널 추가하기

1. [Apple Developer](https://developer.apple.com/download/all/?q=Kernel%20Debug%20Kit)에서 KDK를 설치합니다
   (`/Library/Developer/KDKs/KDK_<버전>_<빌드>.kdk`).
2. `kernels.json`의 `kernels`에 항목을 추가합니다. 새 SoC라면 `socs`에 설명도 넣습니다.
   ```json
   { "kdk": "KDK_13.0_22A380.kdk", "kernel": "kernel.release.t8112" }
   ```
3. 추출과 사이트 생성:
   ```bash
   python3 tools/extract.py -j 2
   ```
   ```bash
   python3 tools/build_site.py
   ```
4. `data/`와 `docs/`를 커밋해 push하면 GitHub Pages가 1분쯤 뒤에 자동으로 다시 배포합니다.

`extract.py`는 이미 있는 JSON은 건너뜁니다(다시 만들려면 `--force`, 하나만 하려면 `--only t8103`).
커널 하나에 약 20초, 메모리 약 600MB가 듭니다. 사이트 생성은 4개 커널 기준 약 15초입니다.

## GitHub Pages 설정

저장소 **Settings → Pages → Build and deployment**에서 Source를 **Deploy from a branch**, 브랜치를
**main**, 폴더를 **/docs**로 지정합니다. `docs/.nojekyll`이 있어 Jekyll 처리 없이 그대로 배포됩니다
(`_`로 시작하는 XNU 타입 이름 페이지도 정상 제공). 주소는 `https://<사용자>.github.io/xnu_vergiliusproject/`입니다.

## 크기

커널 하나당 HTML 약 35MB(파일 약 9,500개)입니다. GitHub Pages 사이트 한도가 1GB이므로
지금 방식으로는 커널 25개 안팎이 현실적인 상한입니다. 그 이상 늘리려면 같은 macOS 버전의
칩별 커널에서 동일한 타입을 한 페이지로 합치는 식의 중복 제거가 필요합니다.
사이트를 다시 만들 때마다 바뀐 HTML이 git 기록에 쌓이므로 저장소 크기도 함께 늘어납니다.

## 읽는 법과 한계

표기법(오프셋, 비트필드, `__ptrauth(KEY,ADDR,DISC)`, vtable 오프셋)은 사이트의 `about.html`에 정리되어 있습니다.

- C의 `_Bool`은 `bool`로, `struct X`와 `class X`는 같은 타입으로 취급해 C/C++ 컴파일 단위의 같은 헤더가
  동일하게 비교되도록 했습니다.
- 같은 이름에 정의가 여러 개면(`#ifdef` 차이 등) 모두 보여 주고, 가장 흔한 정의를 먼저 둡니다.
- 함수 안에서만 정의된 지역 타입과 함수 내부 `static` 변수는 포함하지 않습니다.
- 소스 위치는 디버그 정보에 기록된 경로입니다. xnu 소스 트리 안의 파일은 최상위 기준 경로
  (`bsd/sys/signal.h`)로, `EXPORT_HDRS/`는 빌드 중 복사된 공개 헤더, `BUILD/`는 빌드 중 생성된 파일
  (MIG, DriverKit `.iig` 등), `SDK/`는 SDK 헤더입니다.

## 검증

- 무작위 struct/union/class 300개와 주요 타입(`proc`, `task`, `thread`, `ipc_port`, `vnode`, `IOService` 등)의
  크기·멤버 이름·비트 오프셋·비트필드 폭을 LLDB(SBType API)와 비교: 307/307 일치
- 함수·변수 주소를 심볼 테이블과 비교: 약 99.9% 일치. 나머지는 LTO가 이름을 바꾼 지역 심볼
  (`_pmap_interrupts_disable.5648` 등)이며 그 심볼의 주소와 일치

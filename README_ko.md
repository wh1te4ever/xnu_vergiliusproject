# xnu_vergiliusproject

[English](README.md) | **한국어**

macOS 커널(XNU)의 구조체, 공용체(union), 열거형, typedef, C++ 클래스, 함수, 전역 변수, 심볼을
**macOS 버전별 / 칩(SoC)별**로 바로 찾아볼 수 있는 정적 웹사이트입니다.
Windows 커널용 [Vergilius Project](https://www.vergiliusproject.com/)에서 영감을 받았습니다(공식 프로젝트와는 무관합니다).

사이트: https://wh1te4ever.github.io/xnu_vergiliusproject/

모든 데이터는 Apple Kernel Debug Kit(KDK)에 들어 있는 `.dSYM`의 DWARF 디버그 정보에서 자동으로 추출합니다.
사람이 손으로 적은 내용이 없으므로 이름, 크기, 오프셋은 해당 커널을 빌드한 컴파일러가 만든 값과 같습니다.

## 포함된 커널

macOS 11.0.1부터 13.0까지 macOS 빌드 32개의 Apple Silicon(arm64e)용 release 커널 94개입니다.
development·kasan 빌드와 Intel(x86_64) 커널은 넣지 않았습니다.

| 커널 | 보드 구성 | SoC |
|---|---|---|
| `kernel.release.t8020` | T8020 (macOS 11), T8020_T8027_T8028 (macOS 12) | Apple A12Z (Developer Transition Kit) |
| `kernel.release.t8101` | T8101 (macOS 11), T8101_T8103 (macOS 12) | Apple M1 |
| `kernel.release.t8103` | T8103 | Apple M1 (macOS 13부터 쓰는 커널 이름) |
| `kernel.release.t6000` | T6000 | Apple M1 Pro / M1 Max / M1 Ultra |
| `kernel.release.t8110` | T8110_T8112 | Apple M2 (macOS 12에서 쓰는 커널 이름) |
| `kernel.release.vmapple` | VMAPPLE | Apple 가상 머신 (Virtualization.framework) |

| macOS | XNU | 커널 (`kernel.release.*`) |
|---|---|---|
| 11.0.1 (20B29) | xnu-7195.50.7 | t8020 |
| 11.1 (20C69) | xnu-7195.60.75 | t8020 |
| 11.2 (20D64) | xnu-7195.81.3 | t8020 |
| 11.2.1 (20D74) | xnu-7195.81.3 | t8020 |
| 11.2.2 (20D80) | xnu-7195.81.3 | t8020 |
| 11.2.3 (20D91) | xnu-7195.81.3 | t8020 |
| 11.3 (20E232) | xnu-7195.101.1 | t8101 |
| 11.4 (20F71) | xnu-7195.121.3 | t8101 |
| 11.5 (20G70) | xnu-7195.141.2 | t8101 |
| 11.5.2 (20G95) | xnu-7195.141.2 | t8101 |
| 11.6.3 (20G415) | xnu-7195.141.19 | t8101 |
| 11.6.4 (20G417) | xnu-7195.141.19 | t8101 |
| 11.6.5 (20G527) | xnu-7195.141.26 | t8101 |
| 11.7.9 (20G1426) | xnu-7195.141.49.702.12 | t8101 |
| 12.0.1 (21A559) | xnu-8019.41.5 | t8101, t6000, t8020, vmapple |
| 12.1 (21C52) | xnu-8019.61.5 | t8101, t6000, t8020, vmapple |
| 12.2 (21D49) | xnu-8019.80.24 | t8101, t6000, t8020, vmapple |
| 12.2.1 (21D62) | xnu-8019.80.24 | t8101, t6000, t8020, vmapple |
| 12.3 (21E230) | xnu-8020.101.4 | t8101, t6000, t8020, vmapple |
| 12.3.1 (21E258) | xnu-8020.101.4 | t8101, t6000, t8020, vmapple |
| 12.4 (21F79) | xnu-8020.121.3 | t8101, t6000, t8020, vmapple |
| 12.5 (21G72) | xnu-8020.140.41 | t8101, t6000, t8110, t8020, vmapple |
| 12.5.1 (21G83) | xnu-8020.141.5 | t8101, t6000, t8110, t8020, vmapple |
| 12.6 (21G115) | xnu-8020.140.49 | t8101, t6000, t8110, t8020, vmapple |
| 12.6.8 (21G725) | xnu-8020.240.18.702.13 | t8101, t6000, t8110, t8020, vmapple |
| 12.7 (21G816) | xnu-8020.240.18.703.5 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.1 (21G920) | xnu-8020.240.18.704.15 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.2 (21G1974) | xnu-8020.240.18.705.10 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.3 (21H1015) | xnu-8020.240.18.706.2 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.4 (21H1123) | xnu-8020.240.18.707.4 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.6 (21H1320) | xnu-8020.240.18.709.2 | t8101, t6000, t8110, t8020, vmapple |
| 13.0 (22A380) | xnu-8792.41.9 | t8103, t6000 |

macOS 11.0.1~11.2.3 KDK에는 Apple Silicon 커널이 DTK(t8020)용 하나뿐이고, 11.3~11.7.9 KDK에는 M1(t8101)용
하나뿐입니다. macOS 12 KDK에는 t8101, t6000, t8020, vmapple이 있고 12.5부터 t8110(M2)이 더해집니다.
macOS 13.0은 아직 t8103과 t6000만 넣었습니다.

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
- 큰 목록은 1000개 단위로 나누어 수 MB짜리 문서가 생기지 않게 함 (`alltypes.html` 제외, 최대 약 860KB)
- 한 페이지 안의 앵커 이름은 대소문자를 무시해도 겹치지 않게 만듦 (HTML 4 규칙. `IOUserServer::Exit`와 `::exit` 같은 경우)
- 무작위 표본 598쪽을 HTML Tidy(HTML 4.01)로 검사해 경고 0건, 875,579쪽의 내부 링크 약 2,126만 개 전수 검사에서 깨진 링크 0건

참고: `*.github.io` 도메인은 HTTPS가 강제되어 최신 TLS를 지원하지 않는 아주 오래된 브라우저는 접속할 수 없습니다.
그런 환경에서는 저장소를 클론해(페이지만 약 3GB) `docs/index.html`을 직접 열거나, 커스텀 도메인을 연결한 뒤
"Enforce HTTPS"를 끄고 HTTP로 서비스하면 됩니다.

## 저장소 구조

```
kernels.json          사이트에 넣을 커널 목록, SoC 설명
tools/unpack_kdks.sh  KDK .dmg를 설치하지 않고 KDK_<버전>_<빌드>.kdk 폴더로 풀기
tools/machodwarf.py   의존성 없는 Mach-O + DWARF(v2~v5) 파서
tools/extract.py      KDK 커널 -> data/<macOS>_<빌드>/<커널>.json.gz
tools/build_site.py   data/ -> docs/ (정적 HTML)
data/                 추출된 데이터 (KDK 없이도 사이트를 다시 만들 수 있음)
docs/                 생성된 사이트 (GitHub Pages가 이 폴더를 서비스)
```

`/usr/bin/python3`(3.9 이상)만 있으면 되고, pip 패키지는 필요 없습니다.

## 사이트 다시 만들기 / 커널 추가하기

1. [Apple Developer](https://developer.apple.com/download/all/?q=Kernel%20Debug%20Kit)에서 KDK `.dmg`를 받습니다.
   설치해도 되고(`/Library/Developer/KDKs/KDK_<버전>_<빌드>.kdk`), 설치하지 않고 풀어도 됩니다.
   아래 명령은 폴더 안의 모든 KDK `.dmg`를 `<폴더>/extracted/KDK_<버전>_<빌드>.kdk`로 풉니다
   (Apple 서명이 없는 패키지는 거부하고, 이미 푼 KDK는 빌드 번호로 찾아 건너뜁니다).
   ```bash
   tools/unpack_kdks.sh /path/to/KDK-dmg-folder
   ```
   파일은 APFS 투명 압축으로 저장되며, LLDB와 스크립트는 평소처럼 읽습니다. macOS 11 KDK는 890MB 대신
   약 340MB, macOS 12 KDK는 2~2.3GB 대신 약 0.7~0.9GB를 차지합니다. 첫 인자로 `--no-compress`를 주면
   압축하지 않습니다. 폴더 이름은 `.dmg` 이름이 아니라 패키지 정보를 따릅니다. 예를 들어 Apple의
   `Kernel_Debug_Kit_12.5_build_21G83.dmg`는 실제로 macOS 12.5.1 KDK입니다.
2. `kernels.json`의 `kernels`에 항목을 추가합니다. 새 SoC라면 `socs`에 설명도 넣습니다.
   KDK 안의 Apple Silicon release 커널은 `System/Library/Kernels/`의 `kernel.release.t*`와 `kernel.release.vmapple`입니다.
   ```json
   { "kdk": "KDK_13.0_22A380.kdk", "kernel": "kernel.release.t8112" }
   ```
3. 추출과 사이트 생성. KDK를 `/Library/Developer/KDKs`가 아닌 곳에 풀었다면 `--kdk-root`로 그 폴더를 알려 줍니다:
   ```bash
   python3 tools/extract.py -j 2 --kdk-root /path/to/KDK-dmg-folder/extracted
   ```
   ```bash
   python3 tools/build_site.py
   ```
4. `data/`와 `docs/`를 커밋해 push하면 GitHub Pages가 몇 분 뒤에 자동으로 다시 배포합니다.

`extract.py`는 이미 있는 JSON은 건너뜁니다(다시 만들려면 `--force`, 하나만 하려면 `--only t8103`).
커널 하나에 약 15~40초, 메모리 약 650MB가 듭니다. `build_site.py`는 커널을 하나씩 메모리에 올려
(최대 약 430MB) 94개 커널을 약 8~12분에 생성합니다.

## GitHub Pages 설정

저장소 **Settings → Pages → Build and deployment**에서 Source를 **Deploy from a branch**, 브랜치를
**main**, 폴더를 **/docs**로 지정합니다. `docs/.nojekyll`이 있어 Jekyll 처리 없이 그대로 배포됩니다
(`_`로 시작하는 XNU 타입 이름 페이지도 정상 제공). 주소는 `https://<사용자>.github.io/xnu_vergiliusproject/`입니다.

## 크기

커널 하나당 HTML 약 29~36MB(파일 약 8,500~9,800개)이고, 94개 커널로 약 3.0GB(파일 약 87만 6천 개)입니다.
GitHub가 문서에 적은 Pages 사이트 한도 1GB의 3배입니다. GitHub의 배포 단계가 1GB가 넘는 아티팩트에
"배포가 실패할 수 있음" 경고만 낸 사례가 있어, 사이트 전체가 배포되는지는 실제로 배포해 봐야 알 수 있습니다.
배포되지 않으면 macOS 버전을 여러 저장소(같은 `github.io` 주소 아래의 각각의 Pages 사이트)로 나누거나,
커널끼리 같은 페이지를 공유하도록 바꿔야 합니다.

빌드 날짜는 홈 페이지에만 넣으므로, 다시 빌드해도 내용이 바뀐 페이지만 바뀝니다. 그래도 커널을 추가할
때마다 저장소는 커지고, `docs/`를 체크아웃하면 디스크를 약 5GB 차지합니다.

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
  크기·멤버 이름·비트 오프셋·비트필드 폭을 LLDB(SBType API)와 비교: 13.0 t8103 307/307,
  11.0.1 t8020 309/309, 11.1 t8020 309/309, 11.3 t8101 309/309, 11.7.9 t8101 309/309,
  12.0.1 vmapple 309/309, 12.5 t8110 308/308, 12.6 t8020 308/308 일치
  (LLDB가 필드 목록에서 빼는 `_vptr$` 멤버는 비교에서 제외)
- 함수·변수 주소를 심볼 테이블과 비교: 약 99.9% 일치. 나머지는 LTO가 이름을 바꾼 지역 심볼
  (`_pmap_interrupts_disable.5648` 등)이며 그 심볼의 주소와 일치

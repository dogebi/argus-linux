# Argus for Linux — GTK3 태스크 매니저

[Argus](https://github.com/Ray-lea/Argus) (Windows 任务管理器 · Rust + GPUI)의 **Linux 버전**.
GTK3 + Python으로 새로 작성한 네이티브 리눅스 데스크톱 앱이며, 모든 수치는 **이 시스템의 실제 `/proc`·`/sys` 데이터**입니다.

- 원본 프로젝트: https://github.com/Ray-lea/Argus (AGPL-3.0-or-later)
- macOS 판: https://github.com/dogebi/argus-macos · iOS 판: https://github.com/dogebi/argus-ios · 모바일 웹 판: https://github.com/dogebi/argus-mobile

![프로세스](docs/screenshots/processes-light.png)
![성능](docs/screenshots/performance.png)

## 요구 사항

- Linux 데스크톱 (X11/Wayland, GNOME/KDE 등 GTK3 지원 환경)
- Python 3 + GTK3 바인딩

```bash
# Debian / Ubuntu
sudo apt install python3-gi gir1.2-gtk-3.0 python3-gi-cairo
# Fedora
sudo dnf install python3-gobject gtk3
# Arch
sudo pacman -S python-gobject gtk3
```

## 실행

```bash
python3 argus_linux.py
# 또는 사용자 홈에 설치 (root 불필요) — ~/.local/bin/argus-linux + 앱 메뉴 항목
./install.sh
```

- 설정은 `~/.config/argus-linux/config.json`에 저장됩니다.
- 화면 캡처용 환경변수(선택): `ARGUS_PAGE=performance|history|connections|services|settings`, `ARGUS_LANG=ko|en|zh`, `ARGUS_THEME=light|dark|system`.

## 구성

단일 파일 `argus_linux.py` (빌드·의존성 없음):

```
argus_linux.py     수집기(/proc·/sys·systemctl) + 모델 + GTK3 UI 전체
argus-linux.desktop  데스크톱 항목
argus.svg          아이콘
install.sh         ~/.local 설치 스크립트
docs/screenshots/  페이지별 스크린샷 (실제 실행 화면)
```

## 기능

| 페이지 | 내용 |
| --- | --- |
| 프로세스 | `/proc/<pid>/stat`의 누적 CPU 시간 델타로 즉시 사용률 계산, 이름/명령줄/PID/계정 검색, CPU·메모리·이름·**트리** 정렬, CPU 히트 틴트(1%↑ 앰버, 임계값↑ 주황/빨강), 이름 옆 표식(nice≥10, 정지·좀비·대기), 우측 상세 패널(PPID·계정·상태·실행 파일·명령줄)과 **작업 끝내기(SIGTERM)·강제 종료(SIGKILL)·우선 순위 낮추기(renice +10)** |
| 성능 | 전체·코어별 CPU(60초 스파크라인), `/proc/meminfo` 메모리·스왑, 루트 볼륨 용량과 `/proc/diskstats` 읽기/쓰기 속도, `/proc/net/dev` RX/TX, hwmon/thermal 온도 센서, 부하 평균, OS·커널·CPU 모델·가동 시간 |
| 기록 | 세션 동안의 샘플을 96버킷으로 집계(1시간 / 24시간 / 7일), 그래프 클릭 → 그 시각의 가장 바쁜 프로세스 3개 |
| 연결 | `/proc/net/tcp·tcp6·udp·udp6`의 로컬/원격 주소·포트·상태와 소켓 inode→프로세스 매핑, 포트·주소·프로세스 검색 |
| 서비스 | `systemctl list-units --type=service --all` 목록, 활성 개수, 검색, 시작/중지 요청(권한 없으면 오류를 토스트로 표시) |
| 설정 | 새로 고침 간격(1/2/5초), 테마(시스템/라이트/다크), CPU 히트 틴트, 이름 옆 표식, 임계값(높음·심각), 언어(한국어/English/简体中文), 정보 |

- 헤더 바: ⏸ 일시정지 · 언어(KO/EN/ZH 순환) · 테마(시스템→라이트→다크 순환).
- 사이드바: 프로세스 · 성능 · 기록 · 연결 · 서비스 · 설정.
- 다른 사용자의 프로세스 제어나 `systemctl start/stop`은 권한이 없으면 실패하며, 그 오류 메시지를 그대로 보여줍니다.

## 데이터에 대해

`/proc/stat`, `/proc/<pid>/*`, `/proc/meminfo`, `/proc/net/*`, `/proc/diskstats`, `/sys/class/hwmon|thermal`, `systemctl`을 읽습니다.
Windows 판의 SMART·GPU 전력·MCP 서버·작업 표시줄 모니터·효율성 모드는 Linux에 해당 API가 없어 구현하지 않았습니다.

## CI

`.github/workflows/ci.yml`이 `ubuntu-24.04`에서 GTK3 바인딩을 설치하고, Xvfb 위에서 7초 실행 후 스크린샷을 아티팩트로 올립니다(실행 크래시 시 실패).

## 라이선스

UI 언어(색·치수·히트 규칙·용어)는 Argus(`resources/theme.json`)에서 가져왔고 Python 코드는 새로 작성했습니다.
Argus 원본은 AGPL-3.0-or-later입니다.

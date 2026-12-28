#!/usr/bin/env python3
"""Argus for Linux — GTK3 task manager reading live /proc data.

Follows the UI language of Argus (Windows, AGPL-3.0, github.com/Ray-lea/Argus):
processes (search, sort, tree, end task, lower priority), performance (CPU + per-core,
memory, disk, network, sensors), session history, connections/ports, services and settings.
"""

import json
import math
import os
import pwd
import socket
import struct
import subprocess
import sys
import threading
import time

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo
except Exception as exc:  # pragma: no cover
    sys.stderr.write(
        "Argus for Linux needs GTK 3 Python bindings.\n"
        "  Debian/Ubuntu: sudo apt install python3-gi gir1.2-gtk-3.0\n"
        "  Fedora:        sudo dnf install python3-gobject gtk3\n"
        f"({exc})\n"
    )
    raise SystemExit(1)

APP_VERSION = "0.1.0"
CLK_TCK = os.sysconf("SC_CLK_TCK")
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
NCPU = os.cpu_count() or 1
CONFIG_PATH = os.path.join(GLib.get_user_config_dir(), "argus-linux", "config.json")

PAGES = [
    ("processes", "원",
     "view-list-symbolic"),
    ("performance", "성",
     "utilities-system-monitor-symbolic"),
    ("history", "기",
     "document-open-recent-symbolic"),
    ("connections", "연",
     "network-transmit-receive-symbolic"),
    ("services", "서",
     "applications-system-symbolic"),
    ("settings", "설",
     "emblem-system-symbolic"),
]

# ---------------------------------------------------------------- translations

T = {
    "ko": {
        "tagline": "리눅스 태스크 매니저 · 실시간 /proc",
        "nav.processes": "프로세스", "nav.performance": "성능", "nav.history": "기록",
        "nav.connections": "연결", "nav.services": "서비스", "nav.settings": "설정",
        "pause": "새로 고침 일시 중지", "resume": "새로 고침 재개", "lang": "언어 전환", "theme": "테마 전환",
        "p.page": "프로세스", "p.sub": "실시간 · /proc",
        "p.search": "이름, 명령줄 또는 PID 검색",
        "p.sort.cpu": "CPU 순", "p.sort.mem": "메모리 순", "p.sort.name": "이름 순", "p.sort.tree": "트리",
        "p.sum": "{n}개 프로세스 · CPU {cpu:.0f}% · 메모리 {used:.1f} / {total:.1f} GB",
        "p.cap": "상위 {shown}개 표시 · 전체 {total}개",
        "p.empty": "일치하는 프로세스가 없습니다",
        "p.end": "작업 끝내기 (SIGTERM)", "p.force": "강제 종료 (SIGKILL)", "p.priority": "우선 순위 낮추기 (renice 10)",
        "p.killed": "{name} 작업을 끝냈습니다 ({sig})", "p.killfail": "{name}: {err}",
        "p.priLow": "{name}: 우선 순위 낮춤 (nice 10)", "p.priFail": "{name}: {err}",
        "k.cpu": "CPU", "k.mem": "메모리", "k.pid": "PID", "k.ppid": "PPID", "k.user": "계정",
        "k.state": "상태", "k.nice": "nice", "k.threads": "스레드", "k.path": "실행 파일", "k.cmd": "명령줄",
        "f.title": "성능", "f.sub": "실시간 · 60초 창",
        "f.cpu": "CPU 사용률", "f.cores": "논리 프로세서 ({n})", "f.core": "코어 {i}", "f.load": "부하 평균",
        "f.memory": "메모리", "f.used": "사용 중", "f.avail": "사용 가능", "f.swap": "스왑", "f.total": "전체",
        "f.disk": "디스크", "f.free": "여유", "f.read": "읽기", "f.write": "쓰기",
        "f.net": "네트워크", "f.rx": "받기", "f.tx": "보내기",
        "f.temp": "온도", "f.system": "시스템", "f.kernel": "커널", "f.model": "모델",
        "f.uptime": "가동 시간", "f.os": "OS", "f.coresCount": "논리 코어", "f.none": "없음",
        "h.title": "기록", "h.sub": "CPU 사용률 추이 (세션 동안 수집)",
        "h.1h": "1시간", "h.24h": "24시간", "h.7d": "7일",
        "h.avg": "평균", "h.peak": "최대", "h.now": "현재", "h.tap": "그래프를 눌러 그 시각에 가장 바쁜 프로세스를 봅니다",
        "h.top": "이 시각에 가장 바쁜 프로세스", "h.empty": "기록을 모으는 중입니다", "h.samples": "{n}개 샘플",
        "c.title": "연결", "c.sub": "TCP · UDP 엔드포인트 (/proc/net)",
        "c.search": "포트, 주소 또는 프로세스 검색", "c.empty": "일치하는 연결이 없습니다",
        "c.proto": "프로토콜", "c.local": "로컬 주소", "c.remote": "원격 주소", "c.state": "상태", "c.proc": "프로세스",
        "c.count": "{n}개 연결 · 리스닝 {l}개",
        "s.title": "서비스", "s.sub": "systemd 유닛 (systemctl)", "s.search": "서비스 검색",
        "s.running": "{on} / {total} 활성", "s.start": "시작", "s.stop": "중지",
        "s.started": "{unit} 시작 요청", "s.stopped": "{unit} 중지 요청", "s.fail": "{unit}: {err}",
        "s.empty": "일치하는 서비스가 없거나 systemd가 없습니다", "s.unavailable": "systemd를 사용할 수 없습니다",
        "set.title": "설정", "set.general": "일반", "set.interval": "새로 고침 간격", "set.sec1": "1초",
        "set.sec2": "2초", "set.sec5": "5초", "set.display": "표시", "set.theme": "테마",
        "set.themeNote": "시스템은 GNOME/GTK 설정을 따릅니다", "set.system": "시스템", "set.light": "라이트",
        "set.dark": "다크", "set.heat": "CPU 히트 틴트", "set.heatNote": "사용률에 따라 CPU 셀 배경에 색을 입힙니다",
        "set.marks": "이름 옆 표식", "set.marksNote": "nice≥10과 상태 표식을 표시합니다",
        "set.limit": "임계값", "set.limitNote": "임계값을 넘으면 색이 주황·빨강으로 바뀝니다",
        "set.high": "높음", "set.crit": "심각", "set.lang": "언어",
        "set.info": "정보", "set.version": "버전", "set.source": "원본 프로젝트", "set.license": "라이선스",
        "set.data": "데이터", "set.datav": "실시간 (/proc, /sys, systemctl)",
        "note": "프로세스·메모리·네트워크·온도·연결·서비스는 이 리눅스 시스템의 실제 데이터를 /proc와 /sys에서 읽습니다. "
                "다른 사용자의 프로세스 제어나 systemctl 조작은 권한이 없으면 실패하며 오류를 표시합니다. "
                "Argus 원본은 Windows용 오픈소스(GitHub Ray-lea/Argus, AGPL-3.0)이며 이 Linux 판은 그 UI 언어를 따른 별도 구현입니다.",
    },
    "en": {
        "tagline": "Linux task manager · live /proc",
        "nav.processes": "Processes", "nav.performance": "Performance", "nav.history": "History",
        "nav.connections": "Connections", "nav.services": "Services", "nav.settings": "Settings",
        "pause": "Pause updates", "resume": "Resume updates", "lang": "Switch language", "theme": "Toggle theme",
        "p.page": "Processes", "p.sub": "Live · /proc",
        "p.search": "Search name, command line or PID",
        "p.sort.cpu": "CPU", "p.sort.mem": "Memory", "p.sort.name": "Name", "p.sort.tree": "Tree",
        "p.sum": "{n} processes · CPU {cpu:.0f}% · Memory {used:.1f} / {total:.1f} GB",
        "p.cap": "Showing top {shown} of {total}",
        "p.empty": "No process matches",
        "p.end": "End task (SIGTERM)", "p.force": "Force kill (SIGKILL)", "p.priority": "Lower priority (renice 10)",
        "p.killed": "Ended {name} ({sig})", "p.killfail": "{name}: {err}",
        "p.priLow": "{name}: priority lowered (nice 10)", "p.priFail": "{name}: {err}",
        "k.cpu": "CPU", "k.mem": "Memory", "k.pid": "PID", "k.ppid": "PPID", "k.user": "User",
        "k.state": "State", "k.nice": "nice", "k.threads": "Threads", "k.path": "Executable", "k.cmd": "Command line",
        "f.title": "Performance", "f.sub": "Live · 60 s window",
        "f.cpu": "CPU utilization", "f.cores": "Logical processors ({n})", "f.core": "Core {i}", "f.load": "Load average",
        "f.memory": "Memory", "f.used": "In use", "f.avail": "Available", "f.swap": "Swap", "f.total": "Total",
        "f.disk": "Disk", "f.free": "Free", "f.read": "Read", "f.write": "Write",
        "f.net": "Network", "f.rx": "Receive", "f.tx": "Send",
        "f.temp": "Temperature", "f.system": "System", "f.kernel": "Kernel", "f.model": "Model",
        "f.uptime": "Uptime", "f.os": "OS", "f.coresCount": "Logical cores", "f.none": "None",
        "h.title": "History", "h.sub": "CPU utilization over this session",
        "h.1h": "1 hour", "h.24h": "24 hours", "h.7d": "7 days",
        "h.avg": "Average", "h.peak": "Peak", "h.now": "Now", "h.tap": "Click the chart to see the busiest processes at that moment",
        "h.top": "Busiest processes at this time", "h.empty": "Collecting history", "h.samples": "{n} samples",
        "c.title": "Connections", "c.sub": "TCP · UDP endpoints (/proc/net)",
        "c.search": "Search port, address or process", "c.empty": "No connection matches",
        "c.proto": "Protocol", "c.local": "Local address", "c.remote": "Remote address", "c.state": "State", "c.proc": "Process",
        "c.count": "{n} connections · {l} listening",
        "s.title": "Services", "s.sub": "systemd units (systemctl)", "s.search": "Search services",
        "s.running": "{on} of {total} active", "s.start": "Start", "s.stop": "Stop",
        "s.started": "Requested start of {unit}", "s.stopped": "Requested stop of {unit}", "s.fail": "{unit}: {err}",
        "s.empty": "No service matches, or systemd is unavailable", "s.unavailable": "systemd is not available",
        "set.title": "Settings", "set.general": "General", "set.interval": "Refresh interval", "set.sec1": "1 s",
        "set.sec2": "2 s", "set.sec5": "5 s", "set.display": "Display", "set.theme": "Theme",
        "set.themeNote": "System follows the GNOME/GTK setting", "set.system": "System", "set.light": "Light",
        "set.dark": "Dark", "set.heat": "CPU heat tint", "set.heatNote": "Tints the CPU cell by utilization",
        "set.marks": "Marks beside names", "set.marksNote": "Show nice≥10 and state marks",
        "set.limit": "Thresholds", "set.limitNote": "Past a threshold the colour turns amber or red",
        "set.high": "High", "set.crit": "Critical", "set.lang": "Language",
        "set.info": "About", "set.version": "Version", "set.source": "Source project", "set.license": "License",
        "set.data": "Data", "set.datav": "Live (/proc, /sys, systemctl)",
        "note": "Processes, memory, network, temperatures, connections and services are read live from /proc and /sys on this Linux system. "
                "Controlling other users' processes or systemctl units fails without privileges and the error is shown. "
                "Argus is an open-source Windows app (GitHub Ray-lea/Argus, AGPL-3.0); this Linux edition follows its UI language.",
    },
    "zh": {
        "tagline": "Linux 任务管理器 · 实时 /proc",
        "nav.processes": "进程", "nav.performance": "性能", "nav.history": "历史",
        "nav.connections": "连接", "nav.services": "服务", "nav.settings": "设置",
        "pause": "暂停刷新", "resume": "继续刷新", "lang": "切换语言", "theme": "切换主题",
        "p.page": "进程", "p.sub": "实时 · /proc",
        "p.search": "搜索名称、命令行或 PID",
        "p.sort.cpu": "CPU 排序", "p.sort.mem": "内存排序", "p.sort.name": "名称排序", "p.sort.tree": "进程树",
        "p.sum": "{n} 个进程 · CPU {cpu:.0f}% · 内存 {used:.1f} / {total:.1f} GB",
        "p.cap": "显示前 {shown} 个 · 共 {total} 个",
        "p.empty": "没有匹配的进程",
        "p.end": "结束进程（SIGTERM）", "p.force": "强制结束（SIGKILL）", "p.priority": "降低优先级（renice 10）",
        "p.killed": "已结束 {name}（{sig}）", "p.killfail": "{name}：{err}",
        "p.priLow": "{name}：优先级已降低（nice 10）", "p.priFail": "{name}：{err}",
        "k.cpu": "CPU", "k.mem": "内存", "k.pid": "PID", "k.ppid": "PPID", "k.user": "账户",
        "k.state": "状态", "k.nice": "nice", "k.threads": "线程", "k.path": "可执行文件", "k.cmd": "命令行",
        "f.title": "性能", "f.sub": "实时 · 60 秒窗口",
        "f.cpu": "CPU 利用率", "f.cores": "逻辑处理器（{n}）", "f.core": "核心 {i}", "f.load": "平均负载",
        "f.memory": "内存", "f.used": "使用中", "f.avail": "可用", "f.swap": "交换", "f.total": "全部",
        "f.disk": "磁盘", "f.free": "空闲", "f.read": "读取", "f.write": "写入",
        "f.net": "网络", "f.rx": "接收", "f.tx": "发送",
        "f.temp": "温度", "f.system": "系统", "f.kernel": "内核", "f.model": "型号",
        "f.uptime": "运行时间", "f.os": "OS", "f.coresCount": "逻辑核心", "f.none": "无",
        "h.title": "历史", "h.sub": "本次会话的 CPU 利用率",
        "h.1h": "1 小时", "h.24h": "24 小时", "h.7d": "7 天",
        "h.avg": "平均", "h.peak": "最高", "h.now": "当前", "h.tap": "点按图表查看该时刻最忙的进程",
        "h.top": "该时刻最忙的进程", "h.empty": "正在收集历史数据", "h.samples": "{n} 个样本",
        "c.title": "连接", "c.sub": "TCP · UDP 端点（/proc/net）",
        "c.search": "搜索端口、地址或进程", "c.empty": "没有匹配的连接",
        "c.proto": "协议", "c.local": "本地地址", "c.remote": "远程地址", "c.state": "状态", "c.proc": "进程",
        "c.count": "{n} 个连接 · 监听 {l} 个",
        "s.title": "服务", "s.sub": "systemd 单元（systemctl）", "s.search": "搜索服务",
        "s.running": "{on} / {total} 激活", "s.start": "启动", "s.stop": "停止",
        "s.started": "已请求启动 {unit}", "s.stopped": "已请求停止 {unit}", "s.fail": "{unit}：{err}",
        "s.empty": "没有匹配的服务，或 systemd 不可用", "s.unavailable": "systemd 不可用",
        "set.title": "设置", "set.general": "常规", "set.interval": "刷新间隔", "set.sec1": "1 秒",
        "set.sec2": "2 秒", "set.sec5": "5 秒", "set.display": "显示", "set.theme": "主题",
        "set.themeNote": "跟随系统使用 GNOME/GTK 设置", "set.system": "跟随系统", "set.light": "浅色",
        "set.dark": "深色", "set.heat": "CPU 热度底色", "set.heatNote": "按利用率给 CPU 单元格着色",
        "set.marks": "名称旁的标识", "set.marksNote": "显示 nice≥10 与状态标识",
        "set.limit": "阈值", "set.limitNote": "超过阈值后颜色变为橙色或红色",
        "set.high": "偏高", "set.crit": "严重", "set.lang": "语言",
        "set.info": "关于", "set.version": "版本", "set.source": "原项目", "set.license": "许可证",
        "set.data": "数据", "set.datav": "实时（/proc、/sys、systemctl）",
        "note": "进程、内存、网络、温度、连接与服务均从本机 /proc 与 /sys 实时读取。"
                "在没有权限时控制其他用户的进程或操作 systemctl 会失败并显示错误。"
                "Argus 原项目是 Windows 开源应用（GitHub Ray-lea/Argus，AGPL-3.0），本 Linux 版沿用其界面语言另行实现。",
    },
}

STATE_NAMES = {
    "01": "ESTABLISHED", "02": "SYN_SENT", "03": "SYN_RECV", "04": "FIN_WAIT1",
    "05": "FIN_WAIT2", "06": "TIME_WAIT", "07": "CLOSE", "08": "CLOSE_WAIT",
    "09": "LAST_ACK", "0A": "LISTEN", "0B": "CLOSING",
}

PALETTES = {
    "light": dict(
        bg="#eef1f6", window="#f3f3f3", surface="#ffffff", solid="#f8f9fb",
        stroke=(0, 0, 0, 0.09), stroke2=(0, 0, 0, 0.18), hover=(0, 0, 0, 0.045),
        press=(0, 0, 0, 0.08), ink="#1b1c22", ink2="#555a68", ink3="#666a7a",
        accent="#0067c0", on_accent="#ffffff", cpu="#0a8bbd", mem="#6a52ec",
        io="#c27a00", net="#1f9d55", danger="#c42b1c",
    ),
    "dark": dict(
        bg="#0a0b0d", window="#202020", surface="#272727", solid="#2c2c2c",
        stroke=(1, 1, 1, 0.09), stroke2=(1, 1, 1, 0.18), hover=(1, 1, 1, 0.05),
        press=(1, 1, 1, 0.09), ink="#f1f2f6", ink2="#a9adbb", ink3="#8f93a3",
        accent="#4cc2ff", on_accent="#00213b", cpu="#46cff4", mem="#9b8cff",
        io="#f4b446", net="#4fd18b", danger="#ff5a4d",
    ),
}


def rgba(hex_color, alpha=1.0):
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, alpha)


def css_color(c):
    if isinstance(c, tuple):
        return f"rgba({int(c[0]*255)},{int(c[1]*255)},{int(c[2]*255)},{c[3]:.3f})"
    return c


def build_css(p):
    return f"""
window.argus {{ background: {p['window']}; color: {p['ink']};
  font-family: "Cantarell", "Noto Sans", "Noto Sans CJK KR", "Noto Sans CJK SC", sans-serif; font-size: 13px; }}
headerbar {{ background: {p['window']}; border-bottom: 1px solid {css_color(p['stroke'])};
  box-shadow: none; min-height: 48px; padding: 0 8px; }}
headerbar button {{ background: transparent; border: none; box-shadow: none; color: {p['ink2']};
  min-height: 30px; min-width: 30px; padding: 4px 8px; }}
headerbar button:hover {{ background: {css_color(p['hover'])}; }}
.argus-sidebar {{ background: transparent; padding: 8px 6px; }}
.argus-sidebar row {{ padding: 7px 10px; border-radius: 8px; background: transparent; }}
.argus-sidebar row:hover {{ background: {css_color(p['hover'])}; }}
.argus-sidebar row:selected {{ background: {css_color(p['press'])}; }}
.argus-sidebar row label {{ color: {p['ink']}; font-size: 13px; }}
.argus-sidebar row image {{ color: {p['ink2']}; }}
.page {{ background: {p['window']}; }}
.title {{ font-size: 21px; font-weight: 700; color: {p['ink']}; }}
.sub {{ font-size: 11px; color: {p['ink3']}; }}
.dim {{ font-size: 11px; color: {p['ink3']}; }}
.k {{ font-size: 10.5px; color: {p['ink3']}; }}
.v {{ font-size: 13px; font-weight: 600; color: {p['ink']}; }}
.big {{ font-size: 40px; font-weight: 700; color: {p['ink']}; }}
.card {{ background: {p['surface']}; border: 1px solid {css_color(p['stroke'])}; border-radius: 12px; }}
.detail {{ background: {p['solid']}; border-left: 1px solid {css_color(p['stroke'])}; }}
.chip {{ background: {p['surface']}; border: 1px solid {css_color(p['stroke'])}; border-radius: 15px;
  padding: 3px 12px; color: {p['ink2']}; font-size: 12px; box-shadow: none; text-shadow: none; }}
.chip:hover {{ background: {css_color(p['hover'])}; }}
.chip:checked {{ background: {p['accent']}; color: {p['on_accent']}; border-color: transparent; font-weight: 600; }}
.prow {{ padding: 6px 12px; }}
.pname {{ font-size: 13px; font-weight: 600; color: {p['ink']}; }}
.prow:hover {{ background: {css_color(p['hover'])}; }}
row.selected {{ background: {css_color(p['press'])}; }}
.glyph {{ background: {css_color(p['stroke'])}; border: 1px solid {css_color(p['stroke'])};
  border-radius: 7px; font-weight: 700; font-size: 11px; color: {p['ink2']}; }}
.tag {{ font-size: 9px; font-weight: 600; color: {p['ink3']}; border: 1px solid {css_color(p['stroke2'])};
  border-radius: 4px; padding: 0 4px; }}
.cpu-pill {{ border-radius: 6px; padding: 2px 6px; font-size: 12px; color: {p['ink']}; }}
.svc-on {{ color: {p['net']}; }}
.cpu-pill.heat1 {{ background: rgba(240,160,30,0.14); }}
.cpu-pill.heat2 {{ background: rgba(240,160,30,0.30); }}
.cpu-pill.heat3 {{ background: rgba(196,43,28,0.26); }}
.btn {{ padding: 5px 12px; border-radius: 8px; border: 1px solid {css_color(p['stroke2'])};
  background: {p['surface']}; color: {p['ink']}; font-size: 12px; box-shadow: none; text-shadow: none; }}
.btn:hover {{ background: {css_color(p['hover'])}; }}
.btn-primary {{ background: {p['accent']}; color: {p['on_accent']}; border-color: transparent; font-weight: 600; }}
.btn-danger {{ background: {p['danger']}; color: #ffffff; border-color: transparent; font-weight: 600; }}
searchbar, entry {{ background: {p['solid']}; border: 1px solid {css_color(p['stroke2'])};
  border-radius: 8px; color: {p['ink']}; min-height: 30px; box-shadow: none; }}
entry:focus {{ border-color: {p['accent']}; box-shadow: none; }}
list {{ background: transparent; }}
list row {{ background: transparent; }}
list row:hover {{ background: {css_color(p['hover'])}; }}
.toast {{ background: {p['ink']}; color: {p['window']}; border-radius: 16px; padding: 7px 16px; font-size: 12px; }}
.footer {{ border-top: 1px solid {css_color(p['stroke'])}; }}
popover, menu {{ background: {p['surface']}; color: {p['ink']}; }}
"""


def fmt_rate(kb):
    return f"{kb/1024:.2f} MB/s" if kb >= 1024 else f"{kb:.1f} KB/s"


def fmt_mem(mb):
    return f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.0f} MB"


def fmt_duration(seconds):
    seconds = int(seconds)
    d, r = divmod(seconds, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    return f"{m}m {s}s"


# ------------------------------------------------------------------- collector

def read_cpu_times():
    out = {}
    try:
        with open("/proc/stat") as f:
            for line in f:
                if not line.startswith("cpu"):
                    continue
                parts = line.split()
                out[parts[0]] = [int(x) for x in parts[1:]]
    except OSError:
        pass
    return out


def cpu_pct(prev, cur):
    if not prev or not cur or len(prev) != len(cur):
        return 0.0
    d = [c - p for p, c in zip(prev, cur)]
    total = sum(d)
    if total <= 0:
        return 0.0
    idle = d[3] + (d[4] if len(d) > 4 else 0)
    return max(0.0, min(100.0, (total - idle) / total * 100.0))


def read_mem():
    kv = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                parts = v.split()
                if parts:
                    kv[k.strip()] = float(parts[0])
    except OSError:
        return {"total": 0, "used": 0, "avail": 0, "swap_total": 0, "swap_used": 0, "pct": 0}
    total = kv.get("MemTotal", 0) / 1048576.0
    avail = kv.get("MemAvailable", kv.get("MemFree", 0)) / 1048576.0
    used = max(0.0, total - avail)
    swap_total = kv.get("SwapTotal", 0) / 1024.0
    swap_free = kv.get("SwapFree", 0) / 1024.0
    return {
        "total": total, "used": used, "avail": avail,
        "swap_total": swap_total, "swap_used": max(0.0, swap_total - swap_free),
        "pct": used / total * 100.0 if total > 0 else 0,
    }


def read_load():
    try:
        with open("/proc/loadavg") as f:
            parts = f.read().split()
        return [float(parts[0]), float(parts[1]), float(parts[2])]
    except (OSError, ValueError, IndexError):
        return [0.0, 0.0, 0.0]


def read_temps():
    out = []
    base = "/sys/class/hwmon"
    if os.path.isdir(base):
        for entry in sorted(os.listdir(base)):
            path = os.path.join(base, entry)
            label = entry
            try:
                with open(os.path.join(path, "name")) as f:
                    label = f.read().strip()
            except OSError:
                pass
            for sub in sorted(os.listdir(path)):
                if sub.startswith("temp") and sub.endswith("_input"):
                    try:
                        with open(os.path.join(path, sub)) as f:
                            val = int(f.read().strip()) / 1000.0
                        out.append((f"{label} {sub.split('_')[0]}", val))
                    except (OSError, ValueError):
                        pass
    if not out and os.path.isdir("/sys/class/thermal"):
        for entry in sorted(os.listdir("/sys/class/thermal")):
            if not entry.startswith("thermal_zone"):
                continue
            path = os.path.join("/sys/class/thermal", entry)
            try:
                with open(os.path.join(path, "temp")) as f:
                    val = int(f.read().strip()) / 1000.0
                zone = entry
                try:
                    with open(os.path.join(path, "type")) as f:
                        zone = f.read().strip()
                except OSError:
                    pass
                out.append((zone, val))
            except (OSError, ValueError):
                pass
    return out


def read_static_info():
    info = {"os": "Linux", "kernel": os.uname().release, "model": "CPU"}
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    info["os"] = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith(("model name", "Model", "Hardware")):
                    info["model"] = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    return info


def read_services():
    try:
        r = subprocess.run(
            ["systemctl", "list-units", "--type=service", "--all", "--no-pager", "--no-legend", "--plain"],
            capture_output=True, text=True, timeout=3,
        )
    except Exception:
        return None
    if r.returncode != 0 and not r.stdout.strip():
        return None
    rows = []
    for line in r.stdout.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 4:
            continue
        unit = parts[0]
        if not unit.endswith(".service"):
            continue
        rows.append({
            "unit": unit, "load": parts[1], "active": parts[2], "sub": parts[3],
            "desc": parts[4] if len(parts) > 4 else "",
        })
    rows.sort(key=lambda r: (r["active"] != "active", r["unit"]))
    return rows


def service_action(unit, start):
    cmd = ["systemctl", "start" if start else "stop", unit]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        if r.returncode == 0:
            return ""
        msg = (r.stderr or r.stdout or "failed").strip()
        return msg.splitlines()[0] if msg else "failed"
    except Exception as exc:
        return str(exc)


def parse_ip(hex_ip):
    if len(hex_ip) == 8:
        return socket.inet_ntoa(struct.pack("<L", int(hex_ip, 16)))
    raw = bytes.fromhex(hex_ip)
    swapped = b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4))
    return socket.inet_ntop(socket.AF_INET6, swapped)


def read_conns():
    inode_pid = {}
    try:
        pids = [int(n) for n in os.listdir("/proc") if n.isdigit()]
    except OSError:
        pids = []
    for pid in pids:
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                link = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if link.startswith("socket:[") and link.endswith("]"):
                inode_pid.setdefault(link[8:-1], pid)
    rows = []
    for proto in ("tcp", "tcp6", "udp", "udp6"):
        try:
            with open(f"/proc/net/{proto}") as f:
                lines = f.read().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            parts = line.split()
            if len(parts) < 10:
                continue
            local, remote, state, inode = parts[1], parts[2], parts[3], parts[9]
            try:
                lip, lport = local.split(":")
                rip, rport = remote.split(":")
                lport_i, rport_i = int(lport, 16), int(rport, 16)
                st = STATE_NAMES.get(state, state)
                if proto.startswith("udp"):
                    st = "LISTEN" if rport_i == 0 and lport_i != 0 else "ACTIVE"
                    if state == "07":
                        st = "UNCONN"
                rows.append({
                    "proto": proto.upper(),
                    "local": f"{parse_ip(lip)}:{lport_i}",
                    "remote": f"{parse_ip(rip)}:{rport_i}",
                    "lport": lport_i,
                    "rport": rport_i,
                    "state": st,
                    "pid": inode_pid.get(inode),
                })
            except Exception:
                continue
    return rows


class Collector:
    def __init__(self):
        self.prev_cpu = None
        self.prev_cores = {}
        self.prev_procs = {}
        self.prev_net = None
        self.prev_disk = None
        self.prev_at = None
        self.services = []
        self.services_supported = True
        self.services_at = 0.0
        self.conns = []
        self.conns_at = 0.0
        self.info = read_static_info()
        self.ncpu = NCPU
        self.users = {}

    def uid_name(self, uid):
        if uid not in self.users:
            try:
                self.users[uid] = pwd.getpwuid(uid).pw_name
            except KeyError:
                self.users[uid] = str(uid)
        return self.users[uid]

    def sample(self, with_conns=False):
        now = time.monotonic()
        wall = time.time()
        cpu_now = read_cpu_times()
        core_keys = sorted([k for k in cpu_now if k != "cpu"], key=lambda s: int(s[3:] or 0))
        cores = [cpu_pct(self.prev_cores.get(k), cpu_now.get(k)) for k in core_keys]
        cpu = cpu_pct(self.prev_cpu, cpu_now.get("cpu"))
        self.prev_cpu = cpu_now.get("cpu")
        self.prev_cores = {k: cpu_now[k] for k in core_keys}
        dt = (now - self.prev_at) if self.prev_at else 0.0
        procs = self._procs(dt)
        self.prev_at = now
        mem = read_mem()
        net = self._net(now)
        disk = self._disk(now, dt)
        temps = read_temps()
        load = read_load()
        if wall - self.services_at > 4.5:
            res = read_services()
            if res is None:
                self.services_supported = False
                self.services = []
            else:
                self.services_supported = True
                self.services = res
            self.services_at = wall
        if with_conns and wall - self.conns_at > 3.5:
            self.conns = read_conns()
            self.conns_at = wall
        return {
            "at": wall, "procs": procs, "cpu": cpu, "cores": cores,
            "mem": mem, "net": net, "disk": disk, "temps": temps,
            "load": load, "info": self.info, "services": self.services,
            "services_ok": self.services_supported, "conns": self.conns,
            "uptime": read_uptime(),
        }

    def _procs(self, dt):
        procs = []
        new_prev = {}
        try:
            pids = [int(n) for n in os.listdir("/proc") if n.isdigit()]
        except OSError:
            return procs
        for pid in pids:
            try:
                with open(f"/proc/{pid}/stat", "rb") as f:
                    raw = f.read().decode("utf-8", "replace")
            except OSError:
                continue
            lp = raw.find("(")
            rp = raw.rfind(")")
            if lp < 0 or rp < 0:
                continue
            comm = raw[lp + 1:rp]
            rest = raw[rp + 2:].split()
            if len(rest) < 22:
                continue
            try:
                state = rest[0]
                ppid = int(rest[1])
                jiffies = int(rest[11]) + int(rest[12])
                nice = int(rest[16])
                threads = int(rest[17])
                starttime = int(rest[19])
                rss_pages = int(rest[21])
            except ValueError:
                continue
            try:
                uid = os.stat(f"/proc/{pid}").st_uid
            except OSError:
                uid = 0
            exe = ""
            try:
                exe = os.readlink(f"/proc/{pid}/exe")
            except OSError:
                pass
            cmd = ""
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    cmd = f.read().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
            except OSError:
                pass
            prev = self.prev_procs.get(pid)
            if prev and prev[1] == starttime and dt > 0.05 and jiffies >= prev[0]:
                cpu = (jiffies - prev[0]) / (dt * CLK_TCK) / self.ncpu * 100.0
            else:
                cpu = 0.0
            cpu = max(0.0, min(100.0, cpu))
            if cpu < 0.05:
                cpu = 0.0
            new_prev[pid] = (jiffies, starttime)
            mem_mb = rss_pages * PAGE_SIZE / 1048576.0
            procs.append({
                "pid": pid, "ppid": ppid, "name": comm, "state": state,
                "nice": nice, "threads": threads, "cpu": cpu, "mem": mem_mb,
                "user": self.uid_name(uid), "exe": exe, "cmd": cmd,
            })
        self.prev_procs = new_prev
        return procs

    def _net(self, now):
        rx = tx = 0.0
        try:
            with open("/proc/net/dev") as f:
                for line in f.read().splitlines()[2:]:
                    iface, _, data = line.partition(":")
                    if iface.strip() == "lo":
                        continue
                    fields = data.split()
                    if len(fields) < 9:
                        continue
                    rx += float(fields[0])
                    tx += float(fields[8])
        except (OSError, ValueError):
            pass
        rx_kb = tx_kb = 0.0
        if self.prev_net:
            dt = now - self.prev_net[2]
            if dt > 0.1:
                rx_kb = max(0.0, (rx - self.prev_net[0]) / dt / 1024.0)
                tx_kb = max(0.0, (tx - self.prev_net[1]) / dt / 1024.0)
        self.prev_net = (rx, tx, now)
        return {"rx_rate": rx_kb, "tx_rate": tx_kb, "rx_total": rx / 1073741824.0, "tx_total": tx / 1073741824.0}

    def _disk(self, now, dt):
        rbytes = wbytes = 0.0
        try:
            with open("/proc/diskstats") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) < 14:
                        continue
                    name = parts[2]
                    if name.startswith(("loop", "ram", "sr", "dm-", "zram")):
                        continue
                    if any(ch.isdigit() for ch in name) and not name.startswith(("nvme", "mmcblk", "md")):
                        continue
                    try:
                        rbytes += float(parts[5]) * 512.0
                        wbytes += float(parts[9]) * 512.0
                    except ValueError:
                        continue
        except OSError:
            pass
        read_kb = write_kb = 0.0
        if self.prev_disk and dt > 0.05:
            read_kb = max(0.0, (rbytes - self.prev_disk[0]) / dt / 1024.0)
            write_kb = max(0.0, (wbytes - self.prev_disk[1]) / dt / 1024.0)
        self.prev_disk = (rbytes, wbytes)
        free_gb = total_gb = used_pct = 0.0
        try:
            st = os.statvfs("/")
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            total_gb = total / 1073741824.0
            free_gb = free / 1073741824.0
            used_pct = (total - free) / total * 100.0 if total else 0.0
        except OSError:
            pass
        return {"read_rate": read_kb, "write_rate": write_kb, "total": total_gb, "free": free_gb, "used_pct": used_pct}


def read_uptime():
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


# ----------------------------------------------------------------------- model

class Model:
    def __init__(self):
        self.lang = "ko"
        self.theme_pref = "system"
        self.interval = 1.0
        self.paused = False
        self.heat = True
        self.marks = True
        self.high = 70.0
        self.crit = 90.0
        self.page = "processes"
        self.snap = None
        self.spark = [0.0] * 60
        self.history = []
        self.win = None
        self.load_config()

    def load_config(self):
        try:
            with open(CONFIG_PATH) as f:
                data = json.load(f)
            self.lang = data.get("lang", self.lang)
            self.theme_pref = data.get("theme", self.theme_pref)
            self.interval = float(data.get("interval", self.interval))
            self.heat = bool(data.get("heat", self.heat))
            self.marks = bool(data.get("marks", self.marks))
            self.high = float(data.get("high", self.high))
            self.crit = float(data.get("crit", self.crit))
        except Exception:
            pass
        if self.lang not in T:
            self.lang = "ko"

    def save_config(self):
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            with open(CONFIG_PATH, "w") as f:
                json.dump({
                    "lang": self.lang, "theme": self.theme_pref, "interval": self.interval,
                    "heat": self.heat, "marks": self.marks, "high": self.high, "crit": self.crit,
                }, f)
        except OSError:
            pass

    def t(self, key, **kw):
        text = T.get(self.lang, T["en"]).get(key, T["en"].get(key, key))
        if kw:
            try:
                return text.format(**kw)
            except (KeyError, ValueError, IndexError):
                return text
        return text

    def is_dark(self):
        if self.theme_pref == "dark":
            return True
        if self.theme_pref == "light":
            return False
        try:
            settings = Gtk.Settings.get_default()
            return bool(settings.get_property("gtk-application-prefer-dark-theme"))
        except Exception:
            return False

    def theme(self):
        return PALETTES["dark" if self.is_dark() else "light"]

    def apply_snap(self, snap):
        self.snap = snap
        self.spark = self.spark[1:] + [snap["cpu"]]
        mem_pct = snap["mem"]["pct"]
        tops = sorted(snap["procs"], key=lambda p: p["cpu"], reverse=True)[:3]
        self.history.append({
            "at": snap["at"], "cpu": snap["cpu"], "mem": mem_pct,
            "top": [(p["name"], p["cpu"]) for p in tops],
        })
        if len(self.history) > 120000:
            del self.history[:len(self.history) - 120000]


# ------------------------------------------------------------------ ui helpers

def cls(widget, *names):
    sc = widget.get_style_context()
    for n in names:
        sc.add_class(n)


def set_class(widget, name, on):
    sc = widget.get_style_context()
    if on:
        sc.add_class(name)
    else:
        sc.remove_class(name)


def label(text="", *classes, xalign=0.0, width=None, ellipsize=None, wrap=False, selectable=False, max_chars=None):
    lbl = Gtk.Label(label=text)
    lbl.set_xalign(xalign)
    if classes:
        cls(lbl, *classes)
    if width:
        lbl.set_size_request(width, -1)
    if ellipsize:
        lbl.set_ellipsize(ellipsize)
        lbl.set_max_width_chars(max_chars or 40)
    if wrap:
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if selectable:
        lbl.set_selectable(True)
        lbl.set_can_focus(False)
    return lbl


def hbox(spacing=8, *classes):
    b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)
    if classes:
        cls(b, *classes)
    return b


def vbox(spacing=8, *classes):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    if classes:
        cls(b, *classes)
    return b


def margin(widget, top=0, bottom=0, start=0, end=0):
    widget.set_margin_top(top)
    widget.set_margin_bottom(bottom)
    widget.set_margin_start(start)
    widget.set_margin_end(end)
    return widget


def rrect(cr, x, y, w, h, r):
    r = max(0.0, min(r, h / 2.0, w / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw_text(cr, widget, text, x, y, color, size=11.0, bold=False, right=None, ellipsize_w=None):
    layout = widget.create_pango_layout(text)
    layout.set_font_description(Pango.FontDescription.from_string(
        f"Sans {size}" + (" Bold" if bold else "")))
    tw, th = layout.get_pixel_size()
    if right is not None:
        x = right - tw
    cr.set_source_rgba(*color)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, layout)
    return tw, th


class Bar(Gtk.DrawingArea):
    def __init__(self, color, track, height=6):
        super().__init__()
        self.set_size_request(-1, height)
        self.color = color
        self.track = track
        self.fraction = 0.0
        self.connect("draw", self._draw)

    def set_fraction(self, f):
        self.fraction = max(0.0, min(1.0, float(f)))
        self.queue_draw()

    def _draw(self, widget, cr):
        a = widget.get_allocation()
        w, h = a.width, a.height
        cr.set_source_rgba(*self.track)
        rrect(cr, 0, 0, w, h, h / 2)
        cr.fill()
        fw = w * self.fraction
        if fw > 0.5:
            cr.set_source_rgba(*self.color)
            rrect(cr, 0, 0, max(fw, h), h, h / 2)
            cr.fill()
        return False


class Sparkline(Gtk.DrawingArea):
    def __init__(self, model, height=110, values_getter=None):
        super().__init__()
        self.model = model
        self.set_size_request(-1, height)
        self.connect("draw", self._draw)

    def _draw(self, widget, cr):
        a = widget.get_allocation()
        w, h = a.width, a.height
        p = self.model.theme()
        stroke = p["stroke"]
        for f in (0.25, 0.5, 0.75):
            cr.set_source_rgba(*stroke)
            cr.rectangle(0, h * (1 - f), w, 1)
            cr.fill()
        vals = self.model.spark
        if len(vals) < 2:
            return False
        n = len(vals)
        pts = []
        for i, v in enumerate(vals):
            x = w * i / (n - 1)
            y = h * (1 - max(0.0, min(100.0, v)) / 100.0)
            pts.append((x, y))
        cr.set_source_rgba(*rgba(p["cpu"], 0.14))
        cr.move_to(0, h)
        for x, y in pts:
            cr.line_to(x, y)
        cr.line_to(w, h)
        cr.close_path()
        cr.fill()
        cr.set_source_rgba(*rgba(p["cpu"]))
        cr.set_line_width(1.6)
        cr.move_to(*pts[0])
        for x, y in pts[1:]:
            cr.line_to(x, y)
        cr.stroke()
        return False


class ChipGroup(Gtk.Box):
    def __init__(self, items, on_change, active=None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.on_change = on_change
        self.buttons = {}
        self.active = active if active is not None else (items[0][0] if items else None)
        created = []
        for key, text in items:
            b = Gtk.ToggleButton(label=text)
            cls(b, "chip")
            b.set_active(key == self.active)
            created.append((key, b))
            self.buttons[key] = b
            self.pack_start(b, False, False, 0)
        for key, b in created:
            b.connect("toggled", self._toggled, key)

    def _toggled(self, button, key):
        if not button.get_active():
            if key == self.active:
                button.set_active(True)
            return
        self.active = key
        for k, b in self.buttons.items():
            if k != key and b.get_active():
                b.handler_block_by_func(self._toggled)
                b.set_active(False)
                b.handler_unblock_by_func(self._toggled)
        self.on_change(key)

    def set_labels(self, texts):
        for key, text in texts.items():
            if key in self.buttons:
                self.buttons[key].set_label(text)

    def set_active(self, key, notify=False):
        self.active = key
        for k, b in self.buttons.items():
            b.handler_block_by_func(self._toggled)
            b.set_active(k == key)
            b.handler_unblock_by_func(self._toggled)
        if notify:
            self.on_change(key)


def page_header(title, sub):
    box = vbox(2)
    box.pack_start(label(title, "title"), False, False, 0)
    box.pack_start(label(sub, "sub"), False, False, 0)
    margin(box, top=12, start=16, end=16, bottom=4)
    return box


# ----------------------------------------------------------------------- pages

class ProcessesPage(Gtk.Box):
    CAP = 140

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.query = ""
        self.sort = "cpu"
        self.selected = None
        self.rows = {}
        self.detail = ProcessDetail(win, self)

        header = page_header(self.model.t("p.page"), self.model.t("p.sub"))
        self.pack_start(header, False, False, 0)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(self.model.t("p.search"))
        self.search.connect("search-changed", self._on_search)
        margin(self.search, start=16, end=16, top=4, bottom=6)
        self.pack_start(self.search, False, False, 0)

        chips = hbox(6)
        self.chips = ChipGroup(
            [("cpu", self.model.t("p.sort.cpu")), ("mem", self.model.t("p.sort.mem")),
             ("name", self.model.t("p.sort.name")), ("tree", self.model.t("p.sort.tree"))],
            self._on_sort, active="cpu")
        chips.pack_start(self.chips, False, False, 0)
        margin(chips, start=16, end=16, bottom=6)
        self.pack_start(chips, False, False, 0)

        self.summary = label("", "dim")
        margin(self.summary, start=16, end=16, bottom=6)
        self.pack_start(self.summary, False, False, 0)

        head = hbox(10)
        head.pack_start(label(self.model.t("nav.processes"), "k"), True, True, 0)
        head.pack_start(label("CPU", "k", width=66, xalign=1.0), False, False, 0)
        head.pack_start(label(self.model.t("k.mem"), "k", width=80, xalign=1.0), False, False, 0)
        margin(head, start=16, end=16, bottom=4)
        self.pack_start(head, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_activate_on_single_click(True)
        self.listbox.connect("row-activated", self._on_row)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.listbox)
        body.pack_start(scroller, True, True, 0)
        self.detail_wrap = self.detail
        self.detail_wrap.set_no_show_all(True)
        body.pack_start(self.detail_wrap, False, False, 0)
        margin(body, start=16, end=0, bottom=8)
        self.pack_start(body, True, True, 0)

        self.note = label(self.model.t("note"), "dim", wrap=True)
        margin(self.note, start=16, end=16, bottom=12)
        self.pack_start(self.note, False, False, 0)

    def _on_search(self, entry):
        self.query = entry.get_text().strip().lower()
        if self.model.snap:
            self.refresh(self.model.snap)

    def _on_sort(self, key):
        self.sort = key
        if self.model.snap:
            self.refresh(self.model.snap)

    def _on_row(self, listbox, row):
        if not isinstance(row, ProcessRow):
            return
        self.selected = row.pid
        self.detail.show_pid(row.pid)
        prev = self.win.selected_row
        if prev is not None and prev is not row:
            set_class(prev, "selected", False)
        set_class(row, "selected", True)
        self.win.selected_row = row
        if self.model.snap:
            self.detail.refresh(self.model.snap)

    def _ordered(self, procs):
        if self.sort == "cpu":
            return [(p, 0) for p in sorted(procs, key=lambda p: (-p["cpu"], p["pid"]))]
        if self.sort == "mem":
            return [(p, 0) for p in sorted(procs, key=lambda p: (-p["mem"], p["pid"]))]
        if self.sort == "name":
            return [(p, 0) for p in sorted(procs, key=lambda p: (p["name"].lower(), p["pid"]))]
        return self._tree(procs)

    def _tree(self, procs):
        pids = {p["pid"] for p in procs}
        children = {}
        roots = []
        for p in procs:
            if p["ppid"] == 0 or p["ppid"] == p["pid"] or p["ppid"] not in pids:
                roots.append(p)
            else:
                children.setdefault(p["ppid"], []).append(p)
        roots.sort(key=lambda p: (-p["cpu"], p["pid"]))
        out = []
        seen = set()

        def walk(p, depth):
            if p["pid"] in seen or depth > 8:
                return
            seen.add(p["pid"])
            out.append((p, depth))
            for k in sorted(children.get(p["pid"], []), key=lambda x: (-x["cpu"], x["pid"])):
                walk(k, depth + 1)

        for r in roots:
            walk(r, 0)
        return out

    def refresh(self, snap):
        m = self.model
        procs = snap["procs"]
        q = self.query
        if q:
            filtered = [p for p in procs if q in p["name"].lower() or q in p["cmd"].lower()
                        or str(p["pid"]).startswith(q) or q in p["user"].lower()]
            cap = 300
        else:
            filtered = procs
            cap = self.CAP
        ordered = self._ordered(filtered)
        total = len(ordered)
        shown = ordered[:cap]

        mem = snap["mem"]
        self.summary.set_text(m.t("p.sum", n=len(procs), cpu=snap["cpu"], used=mem["used"], total=mem["total"]))
        if total > cap:
            self.summary.set_text(self.summary.get_text() + " · " + m.t("p.cap", shown=cap, total=total))

        lb = self.listbox
        adj = None
        parent = lb.get_parent()
        if parent is not None and hasattr(parent, "get_vadjustment"):
            adj = parent.get_vadjustment()
        keep_value = adj.get_value() if adj else 0.0

        for child in lb.get_children():
            lb.remove(child)
        keep = set()
        for p, depth in shown:
            keep.add(p["pid"])
            row = self.rows.get(p["pid"])
            if row is None:
                row = ProcessRow(self.model, p, depth)
                self.rows[p["pid"]] = row
            else:
                row.update(p, depth)
            set_class(row, "selected", p["pid"] == self.selected)
            lb.add(row)
        for pid in list(self.rows):
            if pid not in keep:
                del self.rows[pid]
        if not shown:
            empty = Gtk.ListBoxRow()
            lbl = label(self.model.t("p.empty"), "dim")
            margin(lbl, top=24, bottom=24)
            lbl.set_halign(Gtk.Align.CENTER)
            empty.add(lbl)
            empty.set_selectable(False)
            lb.add(empty)
        lb.show_all()
        if adj is not None and keep_value > 0:
            GLib.idle_add(lambda: (adj.set_value(min(keep_value, adj.get_upper() - adj.get_page_size())), False)[1])

        if self.selected is not None:
            self.detail.refresh(snap)
        self.win.selected_row = None
        if self.selected is not None:
            self.win.selected_row = self.rows.get(self.selected)


class ProcessRow(Gtk.ListBoxRow):
    def __init__(self, model, p, depth):
        super().__init__()
        self.model = model
        self.pid = p["pid"]
        self.proc = p
        self.depth = depth
        box = hbox(10, "prow")
        self.glyph = label("", "glyph", xalign=0.5)
        self.glyph.set_size_request(26, 26)
        self.glyph.set_valign(Gtk.Align.CENTER)
        v = vbox(0)
        top = hbox(6)
        self.name = label(p["name"], "pname", ellipsize=Pango.EllipsizeMode.END)
        self.tag_nice = label("nice", "tag")
        self.tag_state = label("", "tag")
        self.tag_nice.set_no_show_all(True)
        self.tag_state.set_no_show_all(True)
        top.pack_start(self.name, False, False, 0)
        top.pack_start(self.tag_nice, False, False, 0)
        top.pack_start(self.tag_state, False, False, 0)
        self.path = label(p["exe"] or p["cmd"] or p["name"], "dim", ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.path.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        v.pack_start(top, False, False, 0)
        v.pack_start(self.path, False, False, 0)
        self.cpu = label("", "cpu-pill", xalign=1.0)
        self.cpu.set_size_request(66, -1)
        self.mem = label("", "dim", xalign=1.0)
        self.mem.set_size_request(80, -1)
        self.indent = Gtk.Box()
        self.indent.set_size_request(0, -1)
        box.pack_start(self.indent, False, False, 0)
        box.pack_start(self.glyph, False, False, 0)
        box.pack_start(v, True, True, 0)
        box.pack_start(self.cpu, False, False, 0)
        box.pack_start(self.mem, False, False, 0)
        self.add(box)
        self.update(p, depth)

    def update(self, p, depth):
        self.proc = p
        self.depth = depth
        self.glyph.set_text((p["name"] or "?")[0].upper())
        self.name.set_text(("└ " if depth else "") + p["name"])
        self.path.set_text(p["exe"] or p["cmd"] or p["name"])
        self.indent.set_size_request(depth * 14, -1)
        self.cpu.set_text(f"{p['cpu']:.1f}%")
        self.mem.set_text(fmt_mem(p["mem"]))
        heat = "heat0"
        if self.model.heat:
            if p["cpu"] >= self.model.crit:
                heat = "heat3"
            elif p["cpu"] >= self.model.high:
                heat = "heat2"
            elif p["cpu"] > 1:
                heat = "heat1"
        for h in ("heat0", "heat1", "heat2", "heat3"):
            set_class(self.cpu, h, h == heat)
        show_nice = self.model.marks and p["nice"] >= 10
        self.tag_nice.set_visible(show_nice)
        self.tag_nice.set_text(f"nice {p['nice']}")
        show_state = self.model.marks and p["state"] in ("T", "Z", "D")
        self.tag_state.set_visible(show_state)
        if show_state:
            self.tag_state.set_text({"T": "정지", "Z": "좀비", "D": "대기"}.get(p["state"], p["state"]))


class ProcessDetail(Gtk.Box):
    def __init__(self, win, page):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cls(self, "detail")
        self.win = win
        self.model = win.model
        self.page = page
        self.pid = None
        self.set_size_request(300, -1)
        margin(self, top=10, bottom=10, start=14, end=14)

        top = hbox(10)
        self.glyph = label("", "glyph", xalign=0.5)
        self.glyph.set_size_request(34, 34)
        nv = vbox(0)
        self.name = label("", "v")
        self.pid_lbl = label("", "dim")
        nv.pack_start(self.name, False, False, 0)
        nv.pack_start(self.pid_lbl, False, False, 0)
        top.pack_start(self.glyph, False, False, 0)
        top.pack_start(nv, True, True, 0)
        self.pack_start(top, False, False, 0)

        grid = Gtk.Grid(column_spacing=14, row_spacing=6)
        self.metrics = {}
        for i, key in enumerate(("k.cpu", "k.mem", "k.threads", "k.nice")):
            cell = vbox(0)
            cell.pack_start(label(self.model.t(key), "k"), False, False, 0)
            val = label("—", "v")
            cell.pack_start(val, False, False, 0)
            self.metrics[key] = val
            grid.attach(cell, i % 2, i // 2, 1, 1)
        self.pack_start(grid, False, False, 0)

        self.facts = {}
        for key in ("k.ppid", "k.user", "k.state", "k.path", "k.cmd"):
            row = vbox(1)
            row.pack_start(label(self.model.t(key), "k"), False, False, 0)
            val = label("—", "dim", wrap=True, selectable=True)
            row.pack_start(val, False, False, 0)
            self.facts[key] = val
            self.pack_start(row, False, False, 0)

        btns = vbox(6)
        self.btn_end = Gtk.Button(label=self.model.t("p.end"))
        cls(self.btn_end, "btn", "btn-danger")
        self.btn_end.connect("clicked", lambda *_: self._signal("SIGTERM"))
        self.btn_force = Gtk.Button(label=self.model.t("p.force"))
        cls(self.btn_force, "btn")
        self.btn_force.connect("clicked", lambda *_: self._signal("SIGKILL"))
        self.btn_pri = Gtk.Button(label=self.model.t("p.priority"))
        cls(self.btn_pri, "btn")
        self.btn_pri.connect("clicked", lambda *_: self._renice())
        btns.pack_start(self.btn_end, False, False, 0)
        btns.pack_start(self.btn_force, False, False, 0)
        btns.pack_start(self.btn_pri, False, False, 0)
        margin(btns, top=6)
        self.pack_start(btns, False, False, 0)

    def show_pid(self, pid):
        self.pid = pid
        self.set_no_show_all(False)
        self.show_all()
        self.set_visible(True)

    def refresh(self, snap):
        if self.pid is None:
            return
        proc = next((p for p in snap["procs"] if p["pid"] == self.pid), None)
        if proc is None:
            self.glyph.set_text("?")
            self.name.set_text(f"PID {self.pid}")
            self.pid_lbl.set_text("—")
            for v in self.metrics.values():
                v.set_text("—")
            for v in self.facts.values():
                v.set_text("—")
            return
        self.glyph.set_text((proc["name"] or "?")[0].upper())
        self.name.set_text(proc["name"])
        self.pid_lbl.set_text(f"PID {proc['pid']}")
        self.metrics["k.cpu"].set_text(f"{proc['cpu']:.1f}%")
        self.metrics["k.mem"].set_text(fmt_mem(proc["mem"]))
        self.metrics["k.threads"].set_text(str(proc["threads"]))
        self.metrics["k.nice"].set_text(str(proc["nice"]))
        self.facts["k.ppid"].set_text(str(proc["ppid"]))
        self.facts["k.user"].set_text(proc["user"])
        self.facts["k.state"].set_text(proc["state"])
        self.facts["k.path"].set_text(proc["exe"] or "—")
        self.facts["k.cmd"].set_text(proc["cmd"] or "—")

    def _toast(self, text):
        self.win.toast(text)

    def _signal(self, sig):
        if self.pid is None:
            return
        signum = 15 if sig == "SIGTERM" else 9
        try:
            os.kill(self.pid, signum)
            self._toast(self.model.t("p.killed", name=self.name.get_text(), sig=sig))
        except ProcessLookupError:
            self._toast(self.model.t("p.killfail", name=self.name.get_text(), err="no such process"))
        except PermissionError:
            self._toast(self.model.t("p.killfail", name=self.name.get_text(), err="permission denied"))
        except OSError as exc:
            self._toast(self.model.t("p.killfail", name=self.name.get_text(), err=str(exc)))

    def _renice(self):
        if self.pid is None:
            return
        name = self.name.get_text()
        try:
            current = os.getpriority(os.PRIO_PROCESS, self.pid)
            os.setpriority(os.PRIO_PROCESS, self.pid, min(19, current + 10))
            self._toast(self.model.t("p.priLow", name=name))
        except PermissionError:
            self._toast(self.model.t("p.priFail", name=name, err="permission denied"))
        except OSError as exc:
            self._toast(self.model.t("p.priFail", name=name, err=str(exc)))


class PerformancePage(Gtk.ScrolledWindow):
    def __init__(self, win):
        super().__init__()
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = vbox(14)
        margin(box, top=12, bottom=16, start=16, end=16)
        m = self.model

        # CPU card
        cpu_card = vbox(10, "card")
        margin(cpu_card, top=14, bottom=14, start=14, end=14)
        top = hbox(14)
        self.big = label("0%", "big")
        tv = vbox(2)
        tv.pack_start(label(m.t("f.cpu"), "v"), False, False, 0)
        tv.pack_start(label(m.t("f.sub"), "dim"), False, False, 0)
        self.load_lbl = label("", "v", xalign=1.0)
        top.pack_start(self.big, False, False, 0)
        top.pack_start(tv, False, False, 0)
        top.pack_end(self.load_lbl, False, False, 0)
        cpu_card.pack_start(top, False, False, 0)
        self.spark = Sparkline(m, height=110)
        cpu_card.pack_start(self.spark, False, False, 0)
        box.pack_start(cpu_card, False, False, 0)

        # cores card
        cores_card = vbox(8, "card")
        margin(cores_card, top=14, bottom=14, start=14, end=14)
        self.cores_title = label(m.t("f.cores", n=NCPU), "v")
        cores_card.pack_start(self.cores_title, False, False, 0)
        self.cores_area = Gtk.DrawingArea()
        self.cores_area.set_size_request(-1, 40)
        self.cores_area.connect("draw", self._draw_cores)
        cores_card.pack_start(self.cores_area, False, False, 0)
        box.pack_start(cores_card, False, False, 0)

        # cards grid
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=False, column_spacing=14, row_spacing=14)
        self.mem_card, self.mem_rows = self._metric_card(m.t("f.memory"), "mem")
        self.disk_card, self.disk_rows = self._metric_card(m.t("f.disk"), "io")
        self.net_card, self.net_rows = self._metric_card(m.t("f.net"), "net")
        self.temp_card, self.temp_rows = self._metric_card(m.t("f.temp"), "io")
        self.sys_card, self.sys_rows = self._metric_card(m.t("f.system"), "cpu")
        grid.attach(self.mem_card, 0, 0, 1, 1)
        grid.attach(self.disk_card, 1, 0, 1, 1)
        grid.attach(self.net_card, 0, 1, 1, 1)
        grid.attach(self.temp_card, 1, 1, 1, 1)
        grid.attach(self.sys_card, 0, 2, 2, 1)
        box.pack_start(grid, False, False, 0)

        self.add(box)
        self.connect("size-allocate", self._on_allocate)

    def _metric_card(self, title, color_key="cpu"):
        card = vbox(8, "card")
        margin(card, top=12, bottom=12, start=14, end=14)
        head = hbox(8)
        head.pack_start(label(title, "v"), False, False, 0)
        value = label("", "v", xalign=1.0)
        head.pack_end(value, False, False, 0)
        card.pack_start(head, False, False, 0)
        palette = self.model.theme()
        bar = Bar(rgba(palette[color_key]), palette["stroke"])
        card.pack_start(bar, False, False, 0)
        rows = {}
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=6)
        card.pack_start(grid, False, False, 0)
        return card, {"value": value, "bar": bar, "grid": grid, "cells": {}, "pos": 0}

    def _set_cell(self, card_info, idx, key, value):
        cells = card_info["cells"]
        if key not in cells:
            cell = vbox(1)
            cell.pack_start(label(key, "k"), False, False, 0)
            val = label(value, "v")
            cell.pack_start(val, False, False, 0)
            cells[key] = val
            card_info["grid"].attach(cell, idx % 2, idx // 2, 1, 1)
            cell.show_all()
            card_info["grid"].show_all()
        else:
            cells[key].set_text(value)

    def _on_allocate(self, widget, alloc):
        self.cores_area.set_size_request(-1, self._cores_height(alloc.width - 60))

    def _cores_height(self, width):
        cols = self._cols(width)
        n = len(self.model.snap["cores"]) if self.model.snap else 0
        if n == 0:
            return 12
        rows = (n + cols - 1) // cols
        return rows * 34

    def _cols(self, width):
        return max(1, min(8, int(max(160, width) / 96)))

    def _draw_cores(self, widget, cr):
        a = widget.get_allocation()
        w, h = a.width, a.height
        p = self.model.theme()
        snap = self.model.snap
        if not snap:
            return False
        cores = snap["cores"]
        n = len(cores)
        if n == 0:
            draw_text(cr, widget, self.model.t("f.none"), 0, 0, rgba(p["ink3"]), 11)
            return False
        cols = self._cols(w)
        cw = w / cols
        for i, val in enumerate(cores):
            x = (i % cols) * cw
            y = (i // cols) * 34
            draw_text(cr, widget, f"c{i}", x, y, rgba(p["ink3"]), 9.5)
            draw_text(cr, widget, f"{val:.0f}%", x + cw - 12, y, rgba(p["ink2"]), 9.5, right=x + cw - 12)
            bx, by, bw, bh = x, y + 16, cw - 14, 6
            cr.set_source_rgba(*p["stroke"])
            rrect(cr, bx, by, bw, bh, 3)
            cr.fill()
            cr.set_source_rgba(*rgba(p["cpu"]))
            rrect(cr, bx, by, max(bh, bw * max(0, min(100, val)) / 100.0), bh, 3)
            cr.fill()
        return False

    def refresh(self, snap):
        m = self.model
        p = m.theme()
        self.big.set_text(f"{snap['cpu']:.0f}%")
        load = snap["load"]
        self.load_lbl.set_text(f"{m.t('f.load')}  {load[0]:.2f}  {load[1]:.2f}  {load[2]:.2f}")
        self.spark.queue_draw()
        self.cores_area.queue_draw()
        for card_info in (self.mem_rows, self.disk_rows, self.net_rows, self.temp_rows, self.sys_rows):
            card_info["bar"].queue_draw()

        mem = snap["mem"]
        self.mem_rows["value"].set_text(f"{mem['used']:.1f} / {mem['total']:.0f} GB")
        self.mem_rows["bar"].set_fraction(mem["used"] / mem["total"] if mem["total"] else 0)
        self._set_cell(self.mem_rows, 0, m.t("f.used"), f"{mem['used']:.1f} GB")
        self._set_cell(self.mem_rows, 1, m.t("f.avail"), f"{mem['avail']:.1f} GB")
        self._set_cell(self.mem_rows, 2, m.t("f.swap"), f"{mem['swap_used']:.0f} MB")
        self._set_cell(self.mem_rows, 3, m.t("f.total"), f"{mem['total']:.0f} GB")

        disk = snap["disk"]
        self.disk_rows["value"].set_text(f"{disk['used_pct']:.0f}%")
        self.disk_rows["bar"].set_fraction(disk["used_pct"] / 100)
        self._set_cell(self.disk_rows, 0, m.t("f.free"), f"{disk['free']:.0f} GB")
        self._set_cell(self.disk_rows, 1, m.t("f.total"), f"{disk['total']:.0f} GB")
        self._set_cell(self.disk_rows, 2, m.t("f.read"), fmt_rate(disk["read_rate"]))
        self._set_cell(self.disk_rows, 3, m.t("f.write"), fmt_rate(disk["write_rate"]))

        net = snap["net"]
        self.net_rows["value"].set_text(fmt_rate(net["rx_rate"] + net["tx_rate"]))
        self.net_rows["bar"].set_fraction(0)
        self._set_cell(self.net_rows, 0, m.t("f.rx"), fmt_rate(net["rx_rate"]))
        self._set_cell(self.net_rows, 1, m.t("f.tx"), fmt_rate(net["tx_rate"]))
        self._set_cell(self.net_rows, 2, "Σ RX", f"{net['rx_total']:.2f} GB")
        self._set_cell(self.net_rows, 3, "Σ TX", f"{net['tx_total']:.2f} GB")

        temps = snap["temps"]
        if temps:
            top = sorted(temps, key=lambda t: -t[1])[:4]
            self.temp_rows["value"].set_text(f"{top[0][1]:.0f} °C")
            self.temp_rows["bar"].set_fraction(min(1.0, top[0][1] / 100.0))
            for i, (name, val) in enumerate(top):
                self._set_cell(self.temp_rows, i, name[:18], f"{val:.0f} °C")
        else:
            self.temp_rows["value"].set_text(m.t("f.none"))
            self.temp_rows["bar"].set_fraction(0)

        info = snap["info"]
        self.sys_rows["value"].set_text(info["os"])
        self.sys_rows["bar"].set_fraction(0)
        self._set_cell(self.sys_rows, 0, m.t("f.model"), info["model"][:34])
        self._set_cell(self.sys_rows, 1, m.t("f.kernel"), info["kernel"])
        self._set_cell(self.sys_rows, 2, m.t("f.coresCount"), str(NCPU))
        self._set_cell(self.sys_rows, 3, m.t("f.uptime"), fmt_duration(snap["uptime"]))

    def retheme(self):
        p = self.model.theme()
        for card_info, color_key in (
            (self.mem_rows, "mem"), (self.disk_rows, "io"),
            (self.net_rows, "net"), (self.temp_rows, "io"), (self.sys_rows, "cpu"),
        ):
            card_info["bar"].color = rgba(p[color_key])
            card_info["bar"].track = p["stroke"]
        self.spark.queue_draw()
        self.cores_area.queue_draw()


class HistoryPage(Gtk.Box):
    BUCKETS = 96

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.range_key = "1h"
        self.picked = None
        m = self.model

        self.pack_start(page_header(m.t("h.title"), m.t("h.sub")), False, False, 0)

        row = hbox(8)
        self.chips = ChipGroup(
            [("1h", m.t("h.1h")), ("24h", m.t("h.24h")), ("7d", m.t("h.7d"))],
            self._on_range, active="1h")
        row.pack_start(self.chips, False, False, 0)
        self.samples_lbl = label("", "dim", xalign=1.0)
        row.pack_end(self.samples_lbl, False, False, 0)
        margin(row, start=16, end=16, bottom=8)
        self.pack_start(row, False, False, 0)

        card = vbox(10, "card")
        margin(card, top=12, bottom=12, start=14, end=14)
        head = hbox(8)
        tv = vbox(1)
        tv.pack_start(label(m.t("h.title"), "v"), False, False, 0)
        tv.pack_start(label(m.t("h.sub"), "dim"), False, False, 0)
        head.pack_start(tv, False, False, 0)
        self.stats_lbl = label("", "v", xalign=1.0)
        head.pack_end(self.stats_lbl, False, False, 0)
        card.pack_start(head, False, False, 0)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(-1, 180)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.area.connect("draw", self._draw)
        self.area.connect("button-press-event", self._on_click)
        card.pack_start(self.area, False, False, 0)
        card.pack_start(label(m.t("h.tap"), "dim"), False, False, 0)
        wrap = hbox(0)
        wrap.pack_start(card, True, True, 0)
        margin(wrap, start=16, end=16, bottom=10)
        self.pack_start(wrap, False, False, 0)

        self.top_card = vbox(6, "card")
        margin(self.top_card, top=12, bottom=12, start=14, end=14)
        th = hbox(8)
        self.top_title = label(m.t("h.top"), "v")
        th.pack_start(self.top_title, False, False, 0)
        self.top_time = label("", "dim", xalign=1.0)
        th.pack_end(self.top_time, False, False, 0)
        self.top_card.pack_start(th, False, False, 0)
        self.top_rows = vbox(4)
        self.top_card.pack_start(self.top_rows, False, False, 0)
        wrap2 = hbox(0)
        wrap2.pack_start(self.top_card, True, True, 0)
        margin(wrap2, start=16, end=16, bottom=12)
        self.pack_start(wrap2, False, False, 0)

        self.empty_lbl = label(m.t("h.empty"), "dim")
        margin(self.empty_lbl, top=16, bottom=16)
        self.empty_lbl.set_halign(Gtk.Align.CENTER)
        self.pack_start(self.empty_lbl, False, False, 0)

        self._buckets = []
        self._range_start = 0.0
        self._range_seconds = 3600.0

    def _on_range(self, key):
        self.range_key = key
        self.picked = None
        if self.model.snap:
            self.refresh(self.model.snap)

    def _on_click(self, widget, event):
        alloc = widget.get_allocation()
        frac = max(0.0, min(0.9999, event.x / max(1, alloc.width)))
        idx = int(frac * self.BUCKETS)
        if self._buckets:
            nearest = min(self._buckets, key=lambda b: abs(b["i"] - idx))
            self.picked = nearest["i"]
            self.area.queue_draw()
            self._update_top()

    def _seconds(self):
        return {"1h": 3600.0, "24h": 86400.0, "7d": 7 * 86400.0}[self.range_key]

    def _compute(self):
        now = time.time()
        seconds = self._seconds()
        start = now - seconds
        step = seconds / self.BUCKETS
        sums = [0.0] * self.BUCKETS
        counts = [0] * self.BUCKETS
        tops = {}
        for s in self.model.history:
            if s["at"] < start:
                continue
            i = int((s["at"] - start) / step)
            i = min(max(i, 0), self.BUCKETS - 1)
            sums[i] += s["cpu"]
            counts[i] += 1
            if i not in tops:
                tops[i] = s["top"]
        buckets = []
        for i in range(self.BUCKETS):
            if counts[i] > 0:
                buckets.append({
                    "i": i, "cpu": sums[i] / counts[i], "samples": counts[i],
                    "at": start + (i + 1) * step, "top": tops.get(i, []),
                })
        self._buckets = buckets
        self._range_start = start
        self._range_seconds = seconds
        return buckets

    def refresh(self, snap):
        m = self.model
        buckets = self._compute()
        total_samples = sum(b["samples"] for b in buckets)
        self.samples_lbl.set_text(m.t("h.samples", n=total_samples))
        if buckets:
            total = sum(b["cpu"] * b["samples"] for b in buckets)
            avg = total / max(1, total_samples)
            peak = max(b["cpu"] for b in buckets)
            self.stats_lbl.set_text(
                f"{m.t('h.avg')} {avg:.0f}%   {m.t('h.peak')} {peak:.0f}%   {m.t('h.now')} {snap['cpu']:.0f}%")
        else:
            self.stats_lbl.set_text("")
        self.empty_lbl.set_visible(not buckets)
        if self.picked is None and buckets:
            self.picked = buckets[-1]["i"]
        self.area.queue_draw()
        self._update_top()

    def _update_top(self):
        m = self.model
        row = next((b for b in self._buckets if b["i"] == self.picked), None)
        if row is None and self._buckets:
            row = self._buckets[-1]
        for child in self.top_rows.get_children():
            self.top_rows.remove(child)
        if row is None:
            self.top_time.set_text("")
            self.top_card.hide()
            return
        self.top_card.show_all()
        self.top_time.set_text(time.strftime("%H:%M", time.localtime(row["at"])) + f"   CPU {row['cpu']:.0f}%")
        for i, (name, cpu) in enumerate(row["top"]):
            r = hbox(10)
            r.pack_start(label(str(i + 1), "dim", width=14), False, False, 0)
            r.pack_start(label(name, "pname"), True, True, 0)
            r.pack_start(label(f"{cpu:.1f}%", "v", xalign=1.0), False, False, 0)
            self.top_rows.pack_start(r, False, False, 0)
        self.top_rows.show_all()

    def _draw(self, widget, cr):
        a = widget.get_allocation()
        w, h = a.width, a.height
        p = self.model.theme()
        for f in (0.25, 0.5, 0.75):
            cr.set_source_rgba(*p["stroke"])
            cr.rectangle(0, h * (1 - f), w, 1)
            cr.fill()
        buckets = self._buckets
        if len(buckets) < 2:
            return False

        def pt(b):
            x = w * (b["i"] + 0.5) / self.BUCKETS
            y = h * (1 - max(0.0, min(100.0, b["cpu"])) / 100.0)
            return x, y

        pts = [pt(b) for b in buckets]
        cr.set_source_rgba(*rgba(p["cpu"], 0.14))
        cr.move_to(pts[0][0], h)
        for x, y in pts:
            cr.line_to(x, y)
        cr.line_to(pts[-1][0], h)
        cr.close_path()
        cr.fill()
        cr.set_source_rgba(*rgba(p["cpu"]))
        cr.set_line_width(1.6)
        cr.move_to(*pts[0])
        for x, y in pts[1:]:
            cr.line_to(x, y)
        cr.stroke()
        if self.picked is not None:
            sel = next((b for b in buckets if b["i"] == self.picked), None)
            if sel:
                x, y = pt(sel)
                cr.set_source_rgba(*rgba(p["accent"], 0.7))
                cr.set_line_width(1)
                cr.move_to(x, 0)
                cr.line_to(x, h)
                cr.stroke()
                cr.set_source_rgba(*rgba(p["accent"]))
                cr.arc(x, y, 3.5, 0, 2 * math.pi)
                cr.fill()
        return False


class ConnectionsPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.query = ""
        self._built_at = 0.0
        m = self.model
        self.pack_start(page_header(m.t("c.title"), m.t("c.sub")), False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(m.t("c.search"))
        self.search.connect("search-changed", self._on_search)
        margin(self.search, start=16, end=16, top=4, bottom=6)
        self.pack_start(self.search, False, False, 0)
        self.count = label("", "dim")
        margin(self.count, start=16, end=16, bottom=6)
        self.pack_start(self.count, False, False, 0)

        head = hbox(8)
        head.pack_start(label(m.t("c.proto"), "k", width=56), False, False, 0)
        head.pack_start(label(m.t("c.local"), "k", width=210), False, False, 0)
        head.pack_start(label(m.t("c.remote"), "k", width=210), False, False, 0)
        head.pack_start(label(m.t("c.state"), "k", width=110), False, False, 0)
        head.pack_start(label(m.t("c.proc"), "k"), True, True, 0)
        margin(head, start=16, end=16, bottom=4)
        self.pack_start(head, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.listbox)
        margin(sc, start=16, end=16, bottom=10)
        self.pack_start(sc, True, True, 0)

    def _on_search(self, entry):
        self.query = entry.get_text().strip().lower()
        self._built_at = 0.0
        if self.model.snap:
            self.refresh(self.model.snap)

    def refresh(self, snap):
        now = time.time()
        if now - self._built_at < 1.5 and self._built_at > 0:
            return
        self._built_at = now
        conns = snap["conns"]
        q = self.query
        procs = {p["pid"]: p for p in snap["procs"]}
        rows = []
        for c in conns:
            pid = c["pid"]
            proc = procs.get(pid)
            pname = f"{proc['name']} ({pid})" if proc else ("—" if pid is None else str(pid))
            text = f"{c['proto']} {c['local']} {c['remote']} {c['state']} {pname}".lower()
            if q and q not in text:
                continue
            rows.append((c, pname))
        listening = sum(1 for c in conns if c["state"] == "LISTEN")
        self.count.set_text(self.model.t("c.count", n=len(conns), l=listening))
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        if not rows:
            lbl = label(self.model.t("c.empty"), "dim")
            margin(lbl, top=24, bottom=24)
            lbl.set_halign(Gtk.Align.CENTER)
            self.listbox.add(lbl)
        for c, pname in rows:
            r = Gtk.ListBoxRow()
            b = hbox(8, "prow")
            b.pack_start(label(c["proto"], "dim", width=56), False, False, 0)
            b.pack_start(label(c["local"], "v", width=210, ellipsize=Pango.EllipsizeMode.MIDDLE, max_chars=26), False, False, 0)
            b.pack_start(label(c["remote"], "dim", width=210, ellipsize=Pango.EllipsizeMode.MIDDLE, max_chars=26), False, False, 0)
            b.pack_start(label(c["state"], "dim", width=110), False, False, 0)
            b.pack_start(label(pname, "v", ellipsize=Pango.EllipsizeMode.END), True, True, 0)
            r.add(b)
            self.listbox.add(r)
        self.listbox.show_all()


class ServicesPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.query = ""
        self._built_key = None
        m = self.model
        self.pack_start(page_header(m.t("s.title"), m.t("s.sub")), False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(m.t("s.search"))
        self.search.connect("search-changed", self._on_search)
        margin(self.search, start=16, end=16, top=4, bottom=6)
        self.pack_start(self.search, False, False, 0)
        self.count = label("", "dim")
        margin(self.count, start=16, end=16, bottom=6)
        self.pack_start(self.count, False, False, 0)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.listbox)
        margin(sc, start=16, end=16, bottom=10)
        self.pack_start(sc, True, True, 0)

    def _on_search(self, entry):
        self.query = entry.get_text().strip().lower()
        self._built_key = None
        if self.model.snap:
            self.refresh(self.model.snap)

    def refresh(self, snap):
        services = snap["services"]
        ok = snap.get("services_ok", True)
        q = self.query
        rows = [s for s in services if (not q or q in s["unit"].lower() or q in s["desc"].lower())]
        active = sum(1 for s in services if s["active"] == "active")
        self.count.set_text(self.model.t("s.running", on=active, total=len(services)) if ok else self.model.t("s.unavailable"))
        key = (len(rows), self.query, tuple((s["unit"], s["active"]) for s in rows[:40]))
        if key == self._built_key:
            return
        self._built_key = key
        lb = self.listbox
        for child in lb.get_children():
            lb.remove(child)
        if not rows:
            lbl = label(self.model.t("s.empty"), "dim")
            margin(lbl, top=24, bottom=24)
            lbl.set_halign(Gtk.Align.CENTER)
            lb.add(lbl)
        for s in rows[:400]:
            r = Gtk.ListBoxRow()
            b = hbox(8, "prow")
            dot = label("●", "dim")
            set_class(dot, "svc-on", s["active"] == "active")
            b.pack_start(dot, False, False, 0)
            tv = vbox(0)
            tv.pack_start(label(s["unit"], "pname", ellipsize=Pango.EllipsizeMode.END), False, False, 0)
            tv.pack_start(label(s["desc"], "dim", ellipsize=Pango.EllipsizeMode.END), False, False, 0)
            b.pack_start(tv, True, True, 0)
            if s["active"] == "active":
                btn = Gtk.Button(label=self.model.t("s.stop"))
                cls(btn, "btn")
                btn.connect("clicked", self._action, s["unit"], False)
            else:
                btn = Gtk.Button(label=self.model.t("s.start"))
                cls(btn, "btn", "btn-primary")
                btn.connect("clicked", self._action, s["unit"], True)
            b.pack_start(btn, False, False, 0)
            r.add(b)
            lb.add(r)
        lb.show_all()

    def _action(self, _btn, unit, start):
        def worker():
            err = service_action(unit, start)
            if err:
                msg = self.model.t("s.fail", unit=unit, err=err)
            else:
                msg = self.model.t("s.started" if start else "s.stopped", unit=unit)
            GLib.idle_add(self.win.toast, msg)
            self._built_key = None
        threading.Thread(target=worker, daemon=True).start()


class SettingsPage(Gtk.ScrolledWindow):
    def __init__(self, win):
        super().__init__()
        cls(self, "page")
        self.win = win
        self.model = win.model
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        m = self.model
        box = vbox(14)
        margin(box, top=12, bottom=16, start=16, end=16)

        def card(title):
            c = vbox(10, "card")
            margin(c, top=14, bottom=14, start=14, end=14)
            c.pack_start(label(title, "v"), False, False, 0)
            return c

        # general
        c = card(m.t("set.general"))
        row = hbox(8)
        row.pack_start(label(m.t("set.interval"), "dim"), True, True, 0)
        chips = ChipGroup([("1", m.t("set.sec1")), ("2", m.t("set.sec2")), ("5", m.t("set.sec5"))],
                          self._set_interval, active=str(int(m.interval)))
        row.pack_end(chips, False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        # display
        c = card(m.t("set.display"))
        row = hbox(8)
        tv = vbox(1)
        tv.pack_start(label(m.t("set.theme"), "dim"), False, False, 0)
        tv.pack_start(label(m.t("set.themeNote"), "dim"), False, False, 0)
        row.pack_start(tv, True, True, 0)
        chips = ChipGroup([("system", m.t("set.system")), ("light", m.t("set.light")), ("dark", m.t("set.dark"))],
                          self._set_theme, active=m.theme_pref)
        row.pack_end(chips, False, False, 0)
        c.pack_start(row, False, False, 0)

        trow = hbox(8)
        tv = vbox(1)
        tv.pack_start(label(m.t("set.heat"), "dim"), False, False, 0)
        tv.pack_start(label(m.t("set.heatNote"), "dim"), False, False, 0)
        trow.pack_start(tv, True, True, 0)
        sw = Gtk.Switch()
        sw.set_active(m.heat)
        sw.connect("notify::active", lambda s, *_: self._set_flag("heat", s.get_active()))
        trow.pack_end(sw, False, False, 0)
        c.pack_start(trow, False, False, 0)

        trow2 = hbox(8)
        tv = vbox(1)
        tv.pack_start(label(m.t("set.marks"), "dim"), False, False, 0)
        tv.pack_start(label(m.t("set.marksNote"), "dim"), False, False, 0)
        trow2.pack_start(tv, True, True, 0)
        sw2 = Gtk.Switch()
        sw2.set_active(m.marks)
        sw2.connect("notify::active", lambda s, *_: self._set_flag("marks", s.get_active()))
        trow2.pack_end(sw2, False, False, 0)
        c.pack_start(trow2, False, False, 0)
        box.pack_start(c, False, False, 0)

        # thresholds
        c = card(m.t("set.limit"))
        c.pack_start(label(m.t("set.limitNote"), "dim"), False, False, 0)
        for key, attr, lo, hi in ((m.t("set.high"), "high", 30, 90), (m.t("set.crit"), "crit", 40, 95)):
            r = hbox(8)
            r.pack_start(label(key, "dim", width=64), False, False, 0)
            spin = Gtk.SpinButton.new_with_range(lo, hi, 5)
            spin.set_value(getattr(m, attr))
            spin.connect("value-changed", lambda s, a=attr: self._set_threshold(a, s.get_value()))
            r.pack_start(spin, False, False, 0)
            r.pack_start(label("%", "dim"), False, False, 0)
            c.pack_start(r, False, False, 0)
        box.pack_start(c, False, False, 0)

        # language
        c = card(m.t("set.lang"))
        langs = ChipGroup([("ko", "한국어"), ("en", "English"), ("zh", "简体中文")],
                          self._set_lang, active=m.lang)
        c.pack_start(langs, False, False, 0)
        box.pack_start(c, False, False, 0)

        # about
        c = card(m.t("set.info"))
        for k, v in ((m.t("set.version"), f"{APP_VERSION} (Linux)"),
                     (m.t("set.data"), m.t("set.datav")),
                     (m.t("set.source"), "github.com/Ray-lea/Argus"),
                     (m.t("set.license"), "AGPL-3.0-or-later")):
            r = hbox(8)
            r.pack_start(label(k, "k", width=110), False, False, 0)
            r.pack_start(label(v, "dim", selectable=True), True, True, 0)
            c.pack_start(r, False, False, 0)
        box.pack_start(c, False, False, 0)

        note = label(m.t("note"), "dim", wrap=True)
        box.pack_start(note, False, False, 0)

        self.add(box)

    def refresh(self, snap):
        return

    def _set_interval(self, key):
        self.model.interval = float(key)
        self.model.save_config()

    def _set_theme(self, key):
        self.model.theme_pref = key
        self.model.save_config()
        self.win.apply_theme()

    def _set_flag(self, attr, value):
        setattr(self.model, attr, value)
        self.model.save_config()

    def _set_threshold(self, attr, value):
        setattr(self.model, attr, value)
        self.model.save_config()

    def _set_lang(self, key):
        self.model.lang = key
        self.model.save_config()
        self.win.rebuild()


# ---------------------------------------------------------------------- window

class ArgusWindow(Gtk.Window):
    def __init__(self, model, collector):
        super().__init__(title="Argus")
        self.model = model
        self.collector = collector
        self.model.win = self
        self.selected_row = None
        cls(self, "argus")
        self.set_default_size(1220, 780)
        self.set_titlebar(self.build_header())

        self.overlay = Gtk.Overlay()
        self.add(self.overlay)
        self.body = None
        self.rebuild()
        self.apply_theme()

        self.toast_label = label("", "toast", xalign=0.5)
        self.toast_label.set_halign(Gtk.Align.CENTER)
        self.toast_label.set_valign(Gtk.Align.END)
        margin(self.toast_label, bottom=22)
        self.toast_label.set_no_show_all(True)
        self.overlay.add_overlay(self.toast_label)
        self.overlay.set_overlay_pass_through(self.toast_label, True)
        self._toast_timeout = 0
        self.show_all()
        self.toast_label.hide()

    # header

    def build_header(self):
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        title_box = hbox(8)
        logo = Gtk.DrawingArea()
        logo.set_size_request(24, 24)
        logo.connect("draw", self._draw_logo)
        self.logo = logo
        tv = vbox(0)
        self.header_title = label("Argus", "v")
        self.header_sub = label(self.model.t("tagline"), "dim")
        tv.pack_start(self.header_title, False, False, 0)
        tv.pack_start(self.header_sub, False, False, 0)
        title_box.pack_start(logo, False, False, 0)
        title_box.pack_start(tv, False, False, 0)
        header.set_custom_title(title_box)

        self.btn_theme = Gtk.Button.new_from_icon_name("weather-clear-symbolic", Gtk.IconSize.BUTTON)
        self.btn_theme.set_tooltip_text(self.model.t("theme"))
        self.btn_theme.connect("clicked", self._cycle_theme)
        self.btn_lang = Gtk.Button(label=self.model.lang.upper())
        self.btn_lang.set_tooltip_text(self.model.t("lang"))
        self.btn_lang.connect("clicked", self._cycle_lang)
        self.btn_pause = Gtk.Button.new_from_icon_name("media-playback-pause-symbolic", Gtk.IconSize.BUTTON)
        self.btn_pause.connect("clicked", self._toggle_pause)
        header.pack_end(self.btn_theme)
        header.pack_end(self.btn_lang)
        header.pack_end(self.btn_pause)
        self._sync_header()
        return header

    def _draw_logo(self, widget, cr):
        a = widget.get_allocation()
        w, h = a.width, a.height
        cr.set_source_rgba(*rgba("#23262c"))
        rrect(cr, 0, 0, w, h, 6)
        cr.fill()
        cx, cy = w / 2, h / 2
        cr.set_source_rgba(*rgba("#4cc2ff"))
        cr.set_line_width(2.2)
        cr.arc(cx, cy, 6.5, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(cx, cy, 2.2, 0, 2 * math.pi)
        cr.fill()
        return False

    def _sync_header(self):
        self.btn_lang.set_label(self.model.lang.upper())
        self.btn_pause.set_image(Gtk.Image.new_from_icon_name(
            "media-playback-start-symbolic" if self.model.paused else "media-playback-pause-symbolic",
            Gtk.IconSize.BUTTON))
        self.btn_pause.set_tooltip_text(self.model.t("resume" if self.model.paused else "pause"))
        self.btn_theme.set_tooltip_text(self.model.t("theme"))
        self.header_sub.set_text(self.model.t("tagline"))

    def _toggle_pause(self, *_):
        self.model.paused = not self.model.paused
        self._sync_header()
        self.toast(self.model.t("pause" if self.model.paused else "resume"))

    def _cycle_lang(self, *_):
        order = ["ko", "en", "zh"]
        idx = order.index(self.model.lang) if self.model.lang in order else 0
        self.model.lang = order[(idx + 1) % len(order)]
        self.model.save_config()
        self.rebuild()

    def _cycle_theme(self, *_):
        order = ["system", "light", "dark"]
        idx = order.index(self.model.theme_pref) if self.model.theme_pref in order else 0
        self.model.theme_pref = order[(idx + 1) % len(order)]
        self.model.save_config()
        self.apply_theme()
        if self.body is not None:
            # rebuild pages so drawing colors follow the palette
            self.rebuild()

    # body

    def rebuild(self):
        if self.body is not None:
            self.overlay.remove(self.body)
            self.body.destroy()
        self.set_titlebar(self.build_header())
        if hasattr(self, "toast_label"):
            self.show_all()
            self.toast_label.hide()

        m = self.model
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.body = body

        sidebar_wrap = vbox(0)
        sidebar = Gtk.ListBox()
        cls(sidebar, "argus-sidebar")
        sidebar.set_size_request(188, -1)
        sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar = sidebar
        self.page_rows = {}
        for key, _, icon in PAGES:
            row = Gtk.ListBoxRow()
            b = hbox(10)
            margin(b, top=6, bottom=6, start=6, end=6)
            img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
            b.pack_start(img, False, False, 0)
            b.pack_start(label(m.t("nav." + key)), False, False, 0)
            row.add(b)
            row.page_key = key
            self.page_rows[key] = row
            sidebar.add(row)
        sidebar.connect("row-selected", self._on_sidebar)
        sidebar_wrap.pack_start(sidebar, True, True, 0)

        footer = hbox(8, "footer")
        margin(footer, top=8, bottom=8, start=14, end=10)
        foot_logo = Gtk.DrawingArea()
        foot_logo.set_size_request(22, 22)
        foot_logo.connect("draw", self._draw_logo)
        fv = vbox(0)
        fv.pack_start(label("Argus", "v"), False, False, 0)
        self.footer_sub = label(m.t("f.sub"), "dim")
        fv.pack_start(self.footer_sub, False, False, 0)
        footer.pack_start(foot_logo, False, False, 0)
        footer.pack_start(fv, True, True, 0)
        sidebar_wrap.pack_end(footer, False, False, 0)

        body.pack_start(sidebar_wrap, False, False, 0)

        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack = stack
        self.pages = {
            "processes": ProcessesPage(self),
            "performance": PerformancePage(self),
            "history": HistoryPage(self),
            "connections": ConnectionsPage(self),
            "services": ServicesPage(self),
            "settings": SettingsPage(self),
        }
        for key, page in self.pages.items():
            stack.add_named(page, key)
        body.pack_start(stack, True, True, 0)

        self.overlay.add(body)
        self.overlay.set_overlay_pass_through(body, False)

        current = self.model.page if self.model.page in self.pages else "processes"
        self.sidebar.select_row(self.page_rows[current])
        stack.set_visible_child_name(current)
        self.show_all()
        if hasattr(self, "toast_label"):
            self.toast_label.hide()
        if self.model.snap:
            self.refresh_current()

    def _on_sidebar(self, listbox, row):
        if row is None:
            return
        key = row.page_key
        self.model.page = key
        self.stack.set_visible_child_name(key)
        if self.model.snap:
            self.refresh_current()

    def apply_theme(self):
        screen = Gdk.Screen.get_default()
        provider = Gtk.CssProvider()
        provider.load_from_data(build_css(self.model.theme()).encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        try:
            Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", self.model.is_dark())
        except Exception:
            pass
        self._css_provider = provider

    def refresh_current(self):
        key = self.model.page
        page = self.pages.get(key)
        if page is None or not self.model.snap:
            return
        page.refresh(self.model.snap)

    def on_snap(self, snap):
        self.model.apply_snap(snap)
        if self.stack is None:
            return
        self.refresh_current()
        return False

    def toast(self, text):
        self.toast_label.set_text(text)
        self.toast_label.show()
        if self._toast_timeout:
            GLib.source_remove(self._toast_timeout)
        self._toast_timeout = GLib.timeout_add(2100, self._hide_toast)

    def _hide_toast(self):
        self.toast_label.hide()
        self._toast_timeout = 0
        return False


class SamplerThread(threading.Thread):
    def __init__(self, model, collector, win):
        super().__init__(daemon=True)
        self.model = model
        self.collector = collector
        self.win = win
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.is_set():
            if not self.model.paused:
                try:
                    snap = self.collector.sample(with_conns=(self.model.page == "connections"))
                    GLib.idle_add(self.win.on_snap, snap)
                except Exception as exc:  # keep the sampler alive
                    sys.stderr.write(f"sample error: {exc}\n")
            target = time.monotonic() + max(0.5, self.model.interval)
            while not self.stop_event.is_set() and time.monotonic() < target:
                time.sleep(min(0.08, max(0.0, target - time.monotonic())))


def main():
    model = Model()
    env_lang = os.environ.get("ARGUS_LANG")
    if env_lang in T:
        model.lang = env_lang
    env_page = os.environ.get("ARGUS_PAGE")
    if env_page in [p[0] for p in PAGES]:
        model.page = env_page
    env_theme = os.environ.get("ARGUS_THEME")
    if env_theme in ("system", "light", "dark"):
        model.theme_pref = env_theme
    collector = Collector()
    win = ArgusWindow(model, collector)
    win.connect("destroy", Gtk.main_quit)
    sampler = SamplerThread(model, collector, win)
    sampler.start()
    Gtk.main()


if __name__ == "__main__":
    main()

"""
인스타그램 부동산 매물 자동화 프로그램
건축물대장 API를 통해 매물 정보를 자동 조회하고 인스타그램 게시글 형식으로 출력
"""

import sys
import os
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from pathlib import Path

# 앱 폴더 내 building_register 패키지 사용 (경로 명시)
APP_DIR = Path(__file__).parent
sys.path.insert(0, str(APP_DIR))

import ssl
import urllib.request
from urllib.parse import urlencode, quote
from building_register.region import search_region_code

API_KEY = "2d5bf447007714bfd2519b0a0c9d754c46d6da3ceccdb9adb046bcdc5ecc402f"
CONFIG_FILE = Path(__file__).parent / "agent_config.json"

# ─── 부산광역시 동→구 매핑 ────────────────────────────────────────────────────

BUSAN_DONG_TO_GU: dict[str, list[str]] = {
    # 중구
    "중앙동": ["중구"], "동광동": ["중구"], "대청동": ["중구"], "보수동": ["중구"],
    "부평동": ["중구"], "광복동": ["중구"], "남포동": ["중구"], "영주동": ["중구"],
    # 서구
    "동대신동": ["서구"], "서대신동": ["서구"], "부민동": ["서구"], "아미동": ["서구"],
    "초장동": ["서구"], "충무동": ["서구"], "남부민동": ["서구"], "암남동": ["서구"],
    # 동구
    "초량동": ["동구"], "수정동": ["동구"], "좌천동": ["동구"], "범일동": ["동구"],
    # 영도구
    "남항동": ["영도구"], "영선동": ["영도구"], "신선동": ["영도구"], "봉래동": ["영도구"],
    "청학동": ["영도구"], "동삼동": ["영도구"],
    # 부산진구
    "부전동": ["부산진구"], "범전동": ["부산진구"], "연지동": ["부산진구"],
    "초읍동": ["부산진구"], "양정동": ["부산진구"], "전포동": ["부산진구"],
    "부암동": ["부산진구"], "당감동": ["부산진구"], "개금동": ["부산진구"], "가야동": ["부산진구"],
    # 동래구 (중복 포함)
    "수안동": ["동래구"], "낙민동": ["동래구"], "복천동": ["동래구"], "안락동": ["동래구"],
    "명륜동": ["동래구"], "사직동": ["동래구"], "칠산동": ["동래구"],
    "온천동": ["동래구", "금정구"],
    "거제동": ["동래구", "연제구"],
    "연산동": ["동래구", "연제구"],
    # 남구
    "대연동": ["남구"], "용호동": ["남구"], "용당동": ["남구"], "감만동": ["남구"],
    "우암동": ["남구"], "문현동": ["남구"],
    # 북구
    "구포동": ["북구"], "금곡동": ["북구"], "화명동": ["북구"], "덕천동": ["북구"], "만덕동": ["북구"],
    # 해운대구
    "우동": ["해운대구"], "중동": ["해운대구"], "좌동": ["해운대구"], "송정동": ["해운대구"],
    "반송동": ["해운대구"], "재송동": ["해운대구"],
    # 사하구
    "괴정동": ["사하구"], "당리동": ["사하구"], "하단동": ["사하구"], "신평동": ["사하구"],
    "장림동": ["사하구"], "다대동": ["사하구"], "구평동": ["사하구"], "감천동": ["사하구"],
    # 금정구
    "서동": ["금정구"], "금사동": ["금정구"], "부곡동": ["금정구"], "장전동": ["금정구"],
    "구서동": ["금정구"], "금성동": ["금정구"], "청룡동": ["금정구"], "남산동": ["금정구"], "두구동": ["금정구"],
    # 강서구
    "대저1동": ["강서구"], "대저2동": ["강서구"], "강동동": ["강서구"], "명지동": ["강서구"],
    "가락동": ["강서구"], "녹산동": ["강서구"], "가덕도동": ["강서구"],
    # 연제구
    "토곡동": ["연제구"], "황령동": ["연제구"],
    # 수영구
    "광안동": ["수영구"], "남천동": ["수영구"], "민락동": ["수영구"], "망미동": ["수영구"], "수영동": ["수영구"],
    # 사상구
    "삼락동": ["사상구"], "모라동": ["사상구"], "덕포동": ["사상구"], "괘법동": ["사상구"],
    "감전동": ["사상구"], "주례동": ["사상구"], "학장동": ["사상구"], "엄궁동": ["사상구"],
    # 기장군
    "기장읍": ["기장군"], "장안읍": ["기장군"], "정관읍": ["기장군"], "일광읍": ["기장군"], "철마면": ["기장군"],
}

ALL_DONGS = sorted(BUSAN_DONG_TO_GU.keys())
DEFAULT_DONG = "광안동"

# ─── 유틸 함수 ────────────────────────────────────────────────────────────────

def format_money(man_won: int, is_deposit: bool = False) -> str:
    """만원 단위 숫자를 '1억 1000만원' 형태로 변환"""
    if man_won <= 0:
        return "0원"
    uk = man_won // 10000
    rem = man_won % 10000
    parts = []
    if uk:
        parts.append(f"{uk}억")
    if rem:
        parts.append(f"{rem}만원")
    elif uk:
        parts.append("원")
    return " ".join(parts) if parts else "0원"

def format_date(yyyymmdd: str) -> str:
    """20220323 → 2022년 3월 23일"""
    if not yyyymmdd or len(yyyymmdd) < 8:
        return yyyymmdd or ""
    try:
        y, m, d = int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:8])
        return f"{y}년 {m}월 {d}일"
    except Exception:
        return yyyymmdd

def parse_floor_label(flr_no: str | None, total_floors: int) -> str:
    if not flr_no:
        return "?"
    try:
        f = int(flr_no)
        return str(f)
    except Exception:
        return flr_no

def total_parking(item: dict) -> int:
    indr_mech = int(item.get("indrMechUtcnt") or 0)
    indr_auto = int(item.get("indrAutoUtcnt") or 0)
    oudr_mech = int(item.get("oudrMechUtcnt") or 0)
    oudr_auto = int(item.get("oudrAutoUtcnt") or 0)
    return indr_mech + indr_auto + oudr_mech + oudr_auto

def guess_floor_from_ho(ho: str) -> str:
    """호수에서 층 추정 (예: 301 → 3, 1201 → 12)"""
    digits = "".join(c for c in ho if c.isdigit())
    if len(digits) >= 3:
        floor_digits = digits[:-2]
        try:
            return str(int(floor_digits))
        except Exception:
            pass
    return "?"

def parse_jibeon(jibeon: str) -> tuple[str, str]:
    """'123-45' → ('123', '45'), '123' → ('123', '0')"""
    jibeon = jibeon.strip()
    if "-" in jibeon:
        parts = jibeon.split("-", 1)
        return parts[0].strip(), parts[1].strip() or "0"
    return jibeon, "0"

def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "name": "부경파트너공인중개사사무소",
        "address": "부산시 남구 대연동 512-2 1층",
        "phone": "010-6402-2328",
        "reg_no": "제26290-2022-00010호",
        "agent_name": "이지훈",
        "email": "keejihun@nate.com",
        "coverage": "부산시 진구/남구/수영구",
    }

def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

# ─── API 조회 ─────────────────────────────────────────────────────────────────

BASE_URL = "https://apis.data.go.kr/1613000/BldRgstHubService"

def _make_ssl_ctx() -> ssl.SSLContext:
    """SSL 컨텍스트 생성. PyInstaller 번들에서는 certifi 인증서 사용."""
    if getattr(sys, "frozen", False):
        cert = Path(sys._MEIPASS) / "certifi" / "cacert.pem"
        if cert.exists():
            ctx = ssl.create_default_context(cafile=str(cert))
            return ctx
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

def _api_call(endpoint: str, params: dict) -> list:
    """API 단일 호출. numOfRows=50 고정. 아이템 리스트 반환."""
    all_params = {"serviceKey": API_KEY, "_type": "json", "numOfRows": "50", "pageNo": "1"}
    all_params.update({k: str(v) for k, v in params.items() if v is not None and str(v).strip() != ""})
    qs = urlencode(all_params, safe="%+=", quote_via=quote)
    url = f"{BASE_URL}/{endpoint}?{qs}"

    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, context=_make_ssl_ctx(), timeout=30) as resp:
        body = json.loads(resp.read().decode()).get("response", {}).get("body", {})
    items_raw = body.get("items", {})
    if isinstance(items_raw, dict):
        items = items_raw.get("item", [])
    else:
        items = []
    if isinstance(items, dict):
        items = [items]
    return items


def fetch_building_info(region_query: str, bun: str, ji: str, ho: str) -> dict:
    """건축물대장 API 조회 (동기). 표제부 + 전유공용면적 반환."""
    region = search_region_code(region_query)
    if "error" in region:
        raise ValueError(f"지역 코드 조회 실패: {region.get('message')}")

    sigungu_cd = region["sigungu_cd"]
    bjdong_cd = region["bjdong_cd"]
    bun_padded = bun.zfill(4) if bun else None
    ji_padded = ji.zfill(4) if ji and ji not in ("0", "") else "0000"

    base_params = {"sigunguCd": sigungu_cd, "bjdongCd": bjdong_cd, "bun": bun_padded, "ji": ji_padded}

    title_items = _api_call("getBrTitleInfo", base_params)

    # hoNm 포함해서 1번 조회 → 전유부+공용부 모두 반환됨 (numOfRows=50이면 정상 동작)
    ho_clean = ho.strip().rstrip("호") if ho else ""

    def _fetch_expos(ho_nm_val):
        p = {**base_params, "hoNm": ho_nm_val} if ho_nm_val else base_params
        items = _api_call("getBrExposPubuseAreaInfo", p)
        if ho_nm_val and items:
            filtered = [e for e in items if e.get("hoNm", "").strip().rstrip("호") == ho_clean]
            if filtered:
                return filtered
        return items

    # DB마다 "204" 또는 "204호" 혼재 → 두 형태 모두 시도
    expos_items = _fetch_expos(ho_clean)  # "204" 먼저
    if not expos_items and ho_clean:
        expos_items = _fetch_expos(ho_clean + "호")  # "204호" 재시도

    return {
        "region": region,
        "title_items": title_items,
        "expos_items": expos_items,
    }

# ─── GUI ──────────────────────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("인스타그램 매물 게시글 자동화")
        self.resizable(True, True)
        self.configure(bg="#1e1e2e")

        self.config_data = load_config()
        self._building_data = {}

        self._setup_styles()
        self._build_ui()
        self._load_config_to_fields()

    def _setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        bg = "#1e1e2e"
        fg = "#cdd6f4"
        entry_bg = "#313244"
        accent = "#89b4fa"
        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=fg, font=("Helvetica", 11))
        style.configure("Header.TLabel", background=bg, foreground=accent, font=("Helvetica", 12, "bold"))
        style.configure("Hint.TLabel", background=bg, foreground="#6c7086", font=("Helvetica", 9))
        style.configure("GuAuto.TLabel", background=bg, foreground="#a6e3a1", font=("Helvetica", 11))
        style.configure("TEntry", fieldbackground=entry_bg, foreground=fg, insertcolor=fg, font=("Helvetica", 11))
        style.configure("TCombobox", fieldbackground=entry_bg, foreground=fg, font=("Helvetica", 11))
        style.configure("TButton", background=accent, foreground="#1e1e2e", font=("Helvetica", 11, "bold"), padding=6)
        style.map("TButton", background=[("active", "#74c7ec")])
        style.configure("TRadiobutton", background=bg, foreground=fg, font=("Helvetica", 11))
        style.configure("TCheckbutton", background=bg, foreground=fg, font=("Helvetica", 11))
        style.configure("TNotebook", background=bg)
        style.configure("TNotebook.Tab", background="#313244", foreground=fg, font=("Helvetica", 11), padding=[10, 4])
        style.map("TNotebook.Tab", background=[("selected", accent)], foreground=[("selected", "#1e1e2e")])

    def _build_ui(self):
        # 상단 툴바: 항상 위 고정 버튼
        topbar = ttk.Frame(self)
        topbar.pack(fill="x", padx=10, pady=(8, 0))
        self.v_topmost = tk.BooleanVar(value=False)
        self.btn_topmost = ttk.Button(topbar, text="📌 항상 위: OFF", command=self._toggle_topmost)
        self.btn_topmost.pack(side="right")

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=6)

        tab1 = ttk.Frame(notebook, padding=10)
        notebook.add(tab1, text="  매물 정보  ")
        self._build_listing_tab(tab1)

        tab2 = ttk.Frame(notebook, padding=10)
        notebook.add(tab2, text="  중개사 정보  ")
        self._build_agent_tab(tab2)

        bottom = ttk.Frame(self, padding=(10, 0, 10, 10))
        bottom.pack(fill="both", expand=True)
        self._build_result_section(bottom)

    def _lf(self, parent, row, label, var_name=None, widget_type="entry", values=None, width=30):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="e", padx=(0, 8), pady=3)
        if widget_type == "entry":
            var = tk.StringVar()
            w = ttk.Entry(parent, textvariable=var, width=width)
            w.grid(row=row, column=1, sticky="w", pady=3)
            if var_name:
                setattr(self, var_name, var)
            return var
        elif widget_type == "combo":
            var = tk.StringVar()
            w = ttk.Combobox(parent, textvariable=var, values=values or [], width=width - 2, state="readonly")
            w.grid(row=row, column=1, sticky="w", pady=3)
            if var_name:
                setattr(self, var_name, var)
            return var

    def _build_listing_tab(self, parent):
        # 좌/우 2컬럼 레이아웃
        left = ttk.Frame(parent)
        left.pack(side="left", fill="both", expand=True, padx=(0, 16))
        right = ttk.Frame(parent)
        right.pack(side="left", fill="both", expand=True)

        # ══ 좌측: 주소 + 거래 조건 ══

        ttk.Label(left, text="【 주소 및 호수 】", style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        ttk.Label(left, text="동 *").grid(row=1, column=0, sticky="e", padx=(0, 8), pady=3)
        dong_frame = ttk.Frame(left)
        dong_frame.grid(row=1, column=1, sticky="w", pady=3)
        self.v_dong = tk.StringVar(value=DEFAULT_DONG)
        self.cb_dong = ttk.Combobox(dong_frame, textvariable=self.v_dong, values=ALL_DONGS, width=12)
        self.cb_dong.pack(side="left")
        self.cb_dong.bind("<<ComboboxSelected>>", self._on_dong_change)
        self.cb_dong.bind("<KeyRelease>", self._on_dong_keyrelease)
        ttk.Label(dong_frame, text="  구: ").pack(side="left")
        self.v_gu = tk.StringVar()
        self.cb_gu = ttk.Combobox(dong_frame, textvariable=self.v_gu, width=9)
        self.cb_gu.pack(side="left")
        self._update_gu_from_dong(DEFAULT_DONG)

        ttk.Label(left, text="지번 *").grid(row=2, column=0, sticky="e", padx=(0, 8), pady=3)
        jibeon_frame = ttk.Frame(left)
        jibeon_frame.grid(row=2, column=1, sticky="w", pady=3)
        self.v_jibeon = tk.StringVar()
        ttk.Entry(jibeon_frame, textvariable=self.v_jibeon, width=14).pack(side="left")
        ttk.Label(jibeon_frame, text=" 예: 123-45", style="Hint.TLabel").pack(side="left")

        self._lf(left, 3, "호수 *", "v_ho", width=12)
        self._lf(left, 4, "건물명(별칭)", "v_bld_name", width=18)

        ttk.Separator(left, orient="horizontal").grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=8)

        ttk.Label(left, text="【 거래 조건 】", style="Header.TLabel").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(0, 4))

        ttk.Label(left, text="거래형태 *").grid(row=7, column=0, sticky="e", padx=(0, 8), pady=3)
        trade_frame = ttk.Frame(left)
        trade_frame.grid(row=7, column=1, sticky="w")
        self.v_trade = tk.StringVar(value="월세")
        ttk.Radiobutton(trade_frame, text="월세", variable=self.v_trade, value="월세",
                        command=self._on_trade_change).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(trade_frame, text="전세", variable=self.v_trade, value="전세",
                        command=self._on_trade_change).pack(side="left")

        self._lf(left, 8, "보증금(만원) *", "v_deposit", width=14)
        self.lbl_monthly = ttk.Label(left, text="월세(만원)")
        self.lbl_monthly.grid(row=9, column=0, sticky="e", padx=(0, 8), pady=3)
        self.v_monthly = tk.StringVar(value="0")
        self.ent_monthly = ttk.Entry(left, textvariable=self.v_monthly, width=14)
        self.ent_monthly.grid(row=9, column=1, sticky="w", pady=3)

        ttk.Label(left, text="관리비(만원)").grid(row=10, column=0, sticky="e", padx=(0, 8), pady=3)
        mgmt_frame = ttk.Frame(left)
        mgmt_frame.grid(row=10, column=1, sticky="w", pady=3)
        self.v_mgmt = tk.StringVar(value="10")
        ttk.Entry(mgmt_frame, textvariable=self.v_mgmt, width=8).pack(side="left")
        self.v_mgmt_rule = tk.BooleanVar(value=False)
        ttk.Checkbutton(mgmt_frame, text="관리규약 따라", variable=self.v_mgmt_rule,
                        command=self._on_mgmt_change).pack(side="left", padx=(8, 0))
        self.v_mgmt.trace_add("write", self._on_mgmt_change)

        self._lf(left, 11, "관리비 세부내역", "v_mgmt_detail", width=30)

        # ══ 우측: 매물 상세 + 기타 정보 ══

        ttk.Label(right, text="【 매물 상세 (조회 후 자동 입력) 】", style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        self._lf(right, 1, "전용면적(㎡)", "v_area", width=12)
        self._lf(right, 2, "공용면적(㎡)", "v_area_public", width=12)
        self._lf(right, 3, "매물층수", "v_floor", width=8)
        self._lf(right, 4, "건물 총 층수", "v_total_floors", width=8)
        self._lf(right, 5, "사용승인일", "v_use_date", width=18)
        self._lf(right, 6, "총 주차대수(대)", "v_parking", width=8)
        self._lf(right, 7, "매물종류", "v_prop_type", width=16)

        ttk.Separator(right, orient="horizontal").grid(
            row=8, column=0, columnspan=2, sticky="ew", pady=8)

        ttk.Label(right, text="【 기타 정보 】", style="Header.TLabel").grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(0, 4))

        ttk.Label(right, text="입주날짜").grid(row=10, column=0, sticky="e", padx=(0, 8), pady=3)
        move_frame = ttk.Frame(right)
        move_frame.grid(row=10, column=1, sticky="w")
        self.v_movein_type = tk.StringVar(value="즉시")
        ttk.Radiobutton(move_frame, text="즉시 입주", variable=self.v_movein_type, value="즉시",
                        command=self._on_movein_change).pack(side="left", padx=(0, 10))
        ttk.Radiobutton(move_frame, text="날짜 지정", variable=self.v_movein_type, value="날짜",
                        command=self._on_movein_change).pack(side="left")
        self.v_movein_date = tk.StringVar()
        self.ent_movein_date = ttk.Entry(move_frame, textvariable=self.v_movein_date, width=12)
        self.ent_movein_date.pack(side="left", padx=(6, 0))
        self.ent_movein_date.config(state="disabled")

        self._lf(right, 11, "방/욕실 수", "v_rooms", width=8)

        ttk.Label(right, text="방향").grid(row=12, column=0, sticky="e", padx=(0, 8), pady=3)
        dir_frame = ttk.Frame(right)
        dir_frame.grid(row=12, column=1, sticky="w", pady=3)
        self.v_direction = tk.StringVar(value="동향")
        ttk.Entry(dir_frame, textvariable=self.v_direction, width=8).pack(side="left")
        self.v_dir_std = tk.StringVar(value="거실 기준")
        ttk.Radiobutton(dir_frame, text="거실 기준", variable=self.v_dir_std, value="거실 기준").pack(side="left", padx=(8, 0))
        ttk.Radiobutton(dir_frame, text="안방 기준", variable=self.v_dir_std, value="안방 기준").pack(side="left", padx=(4, 0))

        ttk.Label(right, text="위반건축물 여부").grid(row=14, column=0, sticky="e", padx=(0, 8), pady=3)
        self.v_violation = tk.StringVar(value="미확인")
        vln_frame = ttk.Frame(right)
        vln_frame.grid(row=14, column=1, sticky="w", pady=3)
        self.lbl_violation = ttk.Label(vln_frame, textvariable=self.v_violation,
                                       foreground="#6c7086", background="#1e1e2e",
                                       font=("Helvetica", 11, "bold"))
        self.lbl_violation.pack(side="left")

        # 기본값
        self.v_rooms.set("1/1")
        self.v_deposit.set("0")
        self.v_monthly.set("0")
        self._on_mgmt_change()

    def _build_agent_tab(self, parent):
        ttk.Label(parent, text="【 공인중개사 정보 】", style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        fields = [
            ("상호명 *", "v_agent_name"),
            ("소재지 *", "v_agent_addr"),
            ("연락처 *", "v_agent_phone"),
            ("등록번호", "v_agent_reg"),
            ("대표자 성명", "v_agent_person"),
            ("이메일", "v_agent_email"),
            ("중개 가능 지역", "v_agent_coverage"),
        ]
        for i, (lbl, vname) in enumerate(fields, start=1):
            self._lf(parent, i, lbl, vname, width=36)

        ttk.Button(parent, text="💾  중개사 정보 저장", command=self._save_agent_info).grid(
            row=len(fields) + 2, column=0, columnspan=2, pady=16)

    def _build_result_section(self, parent):
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill="x", pady=(4, 8))
        ttk.Button(btn_frame, text="🔍  건축물대장 조회", command=self._run_lookup).pack(side="left", padx=(0, 8))
        ttk.Button(btn_frame, text="✏️  게시글 생성", command=self._generate_post).pack(side="left", padx=(0, 8))
        ttk.Button(btn_frame, text="📋  클립보드 복사", command=self._copy_to_clipboard).pack(side="left")

        self.status_var = tk.StringVar(value="준비")
        ttk.Label(btn_frame, textvariable=self.status_var, foreground="#a6e3a1",
                  background="#1e1e2e").pack(side="left", padx=16)

        ttk.Label(parent, text="게시글 미리보기", style="Header.TLabel").pack(anchor="w")
        self.result_text = scrolledtext.ScrolledText(
            parent, height=22, width=60, wrap="word",
            bg="#313244", fg="#cdd6f4", insertbackground="#cdd6f4",
            font=("Malgun Gothic", 11), relief="flat", borderwidth=0)
        self.result_text.pack(fill="both", expand=True)

    # ── 동/구 자동 설정 ────────────────────────────────────────────────────────

    def _update_gu_from_dong(self, dong: str):
        gu_list = BUSAN_DONG_TO_GU.get(dong, [])
        if gu_list:
            self.cb_gu["values"] = gu_list
            self.v_gu.set(gu_list[0])
        else:
            self.cb_gu["values"] = []
            self.v_gu.set("")

    def _on_dong_change(self, event=None):
        self._update_gu_from_dong(self.v_dong.get())

    def _on_dong_keyrelease(self, event=None):
        typed = self.v_dong.get().strip()
        # 입력한 텍스트로 시작하는 동 필터링하여 드롭다운 업데이트
        filtered = [d for d in ALL_DONGS if d.startswith(typed)]
        self.cb_dong["values"] = filtered if filtered else ALL_DONGS
        # 정확히 일치하는 동이 있으면 구 자동 설정
        if typed in BUSAN_DONG_TO_GU:
            self._update_gu_from_dong(typed)

    # ── 이벤트 핸들러 ──────────────────────────────────────────────────────────

    def _toggle_topmost(self):
        new_val = not self.v_topmost.get()
        self.v_topmost.set(new_val)
        self.wm_attributes("-topmost", new_val)
        self.btn_topmost.config(text="📌 항상 위: ON" if new_val else "📌 항상 위: OFF")

    def _on_mgmt_change(self, *args):
        try:
            total = int(self.v_mgmt.get().strip() or "0")
        except ValueError:
            return
        common = total - 2
        if self.v_mgmt_rule.get():
            detail = f"공용관리비 : {total}만원 (관리 규약 따라 수도,전기,가스 별도)"
        else:
            detail = f"공용관리비 : {common}만원, 인터넷 2만원" if common >= 0 else "인터넷 2만원"
        self.v_mgmt_detail.set(detail)

    def _on_trade_change(self):
        if self.v_trade.get() == "전세":
            self.lbl_monthly.grid_remove()
            self.ent_monthly.grid_remove()
        else:
            self.lbl_monthly.grid()
            self.ent_monthly.grid()

    def _on_movein_change(self):
        if self.v_movein_type.get() == "날짜":
            self.ent_movein_date.config(state="normal")
        else:
            self.ent_movein_date.config(state="disabled")

    def _save_agent_info(self):
        cfg = {
            "name": self.v_agent_name.get(),
            "address": self.v_agent_addr.get(),
            "phone": self.v_agent_phone.get(),
            "reg_no": self.v_agent_reg.get(),
            "agent_name": self.v_agent_person.get(),
            "email": self.v_agent_email.get(),
            "coverage": self.v_agent_coverage.get(),
        }
        save_config(cfg)
        self.config_data = cfg
        messagebox.showinfo("저장 완료", "중개사 정보가 저장되었습니다.")

    def _load_config_to_fields(self):
        cfg = self.config_data
        self.v_agent_name.set(cfg.get("name", ""))
        self.v_agent_addr.set(cfg.get("address", ""))
        self.v_agent_phone.set(cfg.get("phone", ""))
        self.v_agent_reg.set(cfg.get("reg_no", ""))
        self.v_agent_person.set(cfg.get("agent_name", ""))
        self.v_agent_email.set(cfg.get("email", ""))
        self.v_agent_coverage.set(cfg.get("coverage", ""))

    def _run_lookup(self):
        dong = self.v_dong.get().strip()
        gu = self.v_gu.get().strip()
        jibeon = self.v_jibeon.get().strip()
        ho = self.v_ho.get().strip()

        if not dong or not jibeon:
            messagebox.showwarning("입력 필요", "동과 지번을 입력해주세요.")
            return
        if not gu:
            messagebox.showwarning("구 없음", f"'{dong}'에 해당하는 구를 확인해주세요.")
            return

        bun, ji = parse_jibeon(jibeon)
        region_query = f"부산광역시 {gu} {dong}"

        self.status_var.set(f"🔍 {gu} {dong} {jibeon} 조회 중...")
        self.update_idletasks()

        import queue
        q = queue.Queue()

        def run():
            try:
                result = fetch_building_info(region_query, bun, ji, ho)
                q.put(("done", result))
            except Exception as e:
                q.put(("error", str(e)))

        def check_queue():
            try:
                msg, payload = q.get_nowait()
                if msg == "done":
                    self._on_lookup_done(payload)
                elif msg == "error":
                    self._on_lookup_error(payload)
            except queue.Empty:
                self.after(100, check_queue)

        threading.Thread(target=run, daemon=True).start()
        self.after(100, check_queue)

    def _on_lookup_done(self, result):
        try:
            self._building_data = result
            title_items = result.get("title_items", [])
            expos_items = result.get("expos_items", [])

            if not title_items:
                self.status_var.set("❌ 해당 주소의 건축물대장 정보를 찾지 못했습니다.")
                return

            t = title_items[0]

            area = ""
            area_public = 0.0
            floor_no = ""
            expos_prop_type = ""
            for e in expos_items:
                if not isinstance(e, dict):
                    continue
                gb_cd = str(e.get("exposPubuseGbCd", ""))
                gb_nm = str(e.get("exposPubuseGbCdNm", ""))
                if gb_cd == "1" or "전유" in gb_nm:
                    if not area:
                        area = e.get("area", "")
                        floor_no = e.get("flrNo", "")
                        expos_prop_type = e.get("mainPurpsCdNm", "")
                else:
                    try:
                        area_public += float(e.get("area", 0) or 0)
                    except (ValueError, TypeError):
                        pass
            if not area and expos_items and isinstance(expos_items[0], dict):
                area = expos_items[0].get("area", "")
                floor_no = expos_items[0].get("flrNo", "")

            if not floor_no:
                floor_no = guess_floor_from_ho(self.v_ho.get().strip())

            total_floors = ""
            use_date = ""
            parking = 0
            prop_type = expos_prop_type
            bld_name = ""
            vln_yn = ""

            if isinstance(t, dict):
                total_floors = t.get("grndFlrCnt", "")
                use_date = format_date(t.get("useAprDay", ""))
                parking = total_parking(t)
                prop_type = expos_prop_type or t.get("mainPurpsCdNm", "")
                bld_name = t.get("bldNm", "") or t.get("roadNmBldNm", "")
                vln_yn = str(t.get("vlnBldYn", "")).strip().upper()

            if area:
                self.v_area.set(str(area))
            if area_public > 0:
                self.v_area_public.set(f"{area_public:.2f}")
            if floor_no:
                self.v_floor.set(str(floor_no))
            if total_floors:
                self.v_total_floors.set(str(total_floors))
            if use_date:
                self.v_use_date.set(str(use_date))
            if parking:
                self.v_parking.set(str(parking))
            if prop_type:
                self.v_prop_type.set(str(prop_type))
            if bld_name:
                self.v_bld_name.set(str(bld_name))

            # 위반건축물 여부
            if vln_yn == "Y":
                self.v_violation.set("⚠️ 위반건축물")
                self.lbl_violation.configure(foreground="#f38ba8")  # 빨간색
            elif vln_yn == "N":
                self.v_violation.set("✅ 해당없음")
                self.lbl_violation.configure(foreground="#a6e3a1")  # 초록색
            else:
                self.v_violation.set("미확인")
                self.lbl_violation.configure(foreground="#6c7086")

            self.status_var.set(f"✅ 조회 완료 ({len(title_items)}건)")
            self.update_idletasks()
        
        except Exception as ex:
            import traceback
            err_msg = traceback.format_exc()
            self.status_var.set(f"❌ 내부 오류 발생")
            messagebox.showerror("UI 반영 오류", f"매물 상세 적용 중 오류가 발생했습니다:\\n{ex}\\n\\n{err_msg}")

    def _on_lookup_error(self, msg):
        self.status_var.set(f"❌ 오류: {msg}")
        messagebox.showerror("조회 오류", msg)

    def _generate_post(self):
        try:
            text = self._build_post_text()
            self.result_text.delete("1.0", tk.END)
            self.result_text.insert("1.0", text)
            self.status_var.set("✅ 게시글 생성 완료")
        except Exception as e:
            messagebox.showerror("오류", str(e))

    def _build_post_text(self) -> str:
        def _area_line(excl: str, pub: str) -> str:
            if not excl:
                return "📐 전용면적  미확인"
            try:
                excl_f = float(excl)
                pub_f = float(pub)
                total_f = excl_f + pub_f
                total_py = round(total_f / 3.3, 2)
                return f"📐 전용면적  {excl}㎡ / 공용면적  {total_f:.2f}㎡ ({total_py}평)"
            except (ValueError, TypeError):
                return f"📐 전용면적  {excl}㎡"

        dong = self.v_dong.get().strip()
        gu = self.v_gu.get().strip()
        jibeon = self.v_jibeon.get().strip()
        bun, ji = parse_jibeon(jibeon) if jibeon else ("", "0")
        bld = self.v_bld_name.get().strip()
        trade = self.v_trade.get()

        try:
            deposit_man = int(self.v_deposit.get().strip() or "0")
        except ValueError:
            raise ValueError("보증금은 숫자(만원)로 입력해주세요.")
        deposit_str = format_money(deposit_man)

        try:
            monthly_man = int(self.v_monthly.get().strip() or "0")
        except ValueError:
            monthly_man = 0
        monthly_str = format_money(monthly_man)

        try:
            mgmt_man = int(self.v_mgmt.get().strip() or "0")
        except ValueError:
            mgmt_man = 0
        mgmt_detail = self.v_mgmt_detail.get().strip()
        if mgmt_man > 0:
            mgmt_str = f"{mgmt_man}만원"
            if mgmt_detail:
                mgmt_str += f" (세부 내역 : {mgmt_detail})"
        else:
            mgmt_str = "없음"

        ji_part = f"-{ji}" if ji and ji not in ("0", "") else ""
        addr = f"부산광역시 {gu} {dong} {bun}{ji_part}"
        if bld:
            addr += f', "{bld}"'

        area = self.v_area.get().strip()
        area_public = self.v_area_public.get().strip()
        prop_type = self.v_prop_type.get().strip() or "공동주택"
        floor = self.v_floor.get().strip() or "?"
        total_floors = self.v_total_floors.get().strip() or "?"
        floor_str = f"{floor}층/{total_floors}층"

        if self.v_movein_type.get() == "즉시":
            movein = "즉시 입주 가능"
        else:
            movein = self.v_movein_date.get().strip() or "협의"

        rooms = self.v_rooms.get().strip() or "1/1"
        use_date = self.v_use_date.get().strip() or "미확인"
        parking = self.v_parking.get().strip()
        direction = self.v_direction.get().strip()
        dir_std = self.v_dir_std.get().strip()
        cfg = self.config_data
        coverage = cfg.get("coverage", "")
        email = cfg.get("email", "")
        phone = cfg.get("phone", "")
        agent_office = cfg.get("name", "")

        # ── 가격 라인 ──
        if trade == "월세":
            price_line = f"💰 보증금  {deposit_str} / 월세  {monthly_str}"
        else:
            price_line = f"💰 전세  {deposit_str}"

        violation = self.v_violation.get().strip()
        is_violation = "위반" in violation

        lines = [
            f"📞 {phone}",
            "━━━━━━━━━━━━━━━",
            "",
            price_line,
            f"🔑 관리비  {mgmt_str}",
            "",
            "━━━━━━━━━━━━━━━",
            f"📍 {addr}",
            f"🏠 건물종류  {prop_type}  /  {trade}",
            _area_line(area, area_public),
            f"🏗️  층수  {floor_str}",
            f"📅 사용승인일  {use_date}",
            f"🚗 주차  {parking}대" if parking else "🚗 주차  미확인",
            "⚠️ 이 세대는 위반건축물임" if is_violation else "",
            f"🧭 방향  {direction} ({dir_std})" if direction else "",
            f"🛏️  방/욕실  {rooms}",
            f"📆 입주  {movein}",
            "━━━━━━━━━━━━━━━",
            "",
            "⊙ 중개사 정보",
            f"  상호  {cfg.get('name', '')}",
            f"  소재지  {cfg.get('address', '')}",
            f"  연락처  {phone}",
            f"  등록번호  {cfg.get('reg_no', '')}",
            f"  대표  {cfg.get('agent_name', '')}",
        ]

        if coverage:
            lines += [
                "",
                "━━━━━━━━━━━━━━━",
                "▣ 매물 접수 및 중개 범위 ▣",
                "매수 / 매도 / 임대 / 전세",
                f"({coverage})",
            ]

        if email:
            lines += [
                "",
                f"✉️  비즈니스 문의  {email}",
            ]

        lines = [l for l in lines if l != ""]
        return "\n".join(lines)

    def _copy_to_clipboard(self):
        text = self.result_text.get("1.0", tk.END).strip()
        if not text:
            messagebox.showwarning("내용 없음", "먼저 게시글을 생성해주세요.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set("✅ 클립보드에 복사되었습니다!")


if __name__ == "__main__":
    app = App()
    app.mainloop()

#!/usr/bin/env python3
"""
MSPA3 E-Ink Render Server
=========================
自建墨水屏渲染服务，为 Funnycoo MSPA3（400×300 三色屏）生成日历+天气+余额画面。
自带 WYSIWYG 拖拽布局编辑器。

适配设备: MSPA3 (COOIOT 系列), 固件 1.9.x, theme=311 (画面API模式)
分辨率: 400×300 三色 (黑/白/红)
"""

from flask import Flask, request, send_file, jsonify, Response
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
from zoneinfo import ZoneInfo
import io, math, json, os, urllib.request, random, ssl, logging

from urllib.error import HTTPError
from zhdate import ZhDate

# ── 配置（通过环境变量设置，不硬编码隐私信息） ──────────────────────────
FUNNYCOO_DEV = os.environ.get("FUNNYCOO_DEVICE_ID", "")
FUNNYCOO_PW = os.environ.get("FUNNYCOO_DEVICE_PASSWORD", "")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
LAYOUT_FILE = os.environ.get("LAYOUT_FILE", "layout.json")

# 天气坐标（默认北京）
WX_LAT = float(os.environ.get("WX_LAT", "39.9"))
WX_LNG = float(os.environ.get("WX_LNG", "116.4"))

# ── 常量 ────────────────────────────────────────────────────────────
app = Flask(__name__)
W, H = 400, 300
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (255, 0, 0)
TZ = ZoneInfo("Asia/Shanghai")

# ── 字体查找 ────────────────────────────────────────────────────────
FONT_CANDIDATES = [
    os.environ.get("FONT_PATH", ""),
    "/usr/share/fonts/truetype/simhei/SimHei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    os.path.expanduser("~/.local/share/fonts/SimHei.ttf"),
    os.path.expanduser("~/.fonts/SimHei.ttf"),
]

F = None
for fp in FONT_CANDIDATES:
    if fp and os.path.exists(fp):
        F = fp
        break
if F is None:
    raise RuntimeError(
        "未找到中文字体！请安装黑体(SimHei)或设置 FONT_PATH 环境变量指向 .ttf 文件"
    )


def get_fonts(scale=1.0):
    """根据缩放比例返回所有字号字体"""

    def fs(s):
        return max(8, int(s * scale))

    return {
        36: ImageFont.truetype(F, fs(36)),
        18: ImageFont.truetype(F, fs(18)),
        17: ImageFont.truetype(F, fs(17)),
        16: ImageFont.truetype(F, fs(16)),
        15: ImageFont.truetype(F, fs(15)),
        14: ImageFont.truetype(F, fs(14)),
        13: ImageFont.truetype(F, fs(13)),
        12: ImageFont.truetype(F, fs(12)),
    }


# ── 农历/干支 ───────────────────────────────────────────────────────
LM = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊"]
LD = [
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
]
SS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BB = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
AA = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]


def shengxiao_bazi(y):
    return SS[(y - 4) % 10] + BB[(y - 4) % 12]


def zodiac_cn(y):
    return AA[(y - 4) % 12]


# ── 缓存 ────────────────────────────────────────────────────────────
_cache = {"ds": None, "bat": None, "ts": 0}


def default_layout():
    return {
        "invert": False,
        "rotate_180": False,
        "font_scale": 1.0,
        "topbar": {"x": 0, "y": 0, "w": 400, "h": 32},
        "date": {"x": 6, "y": 6},
        "weekday": {"x": 60, "y": 6},
        "ganzhi": {"x": 120, "y": 6},
        "lunar": {"x": 190, "y": 6},
        "wx_time": {"x": 310, "y": 6},
        "battery": {"x": 340, "y": 6},
        "cal_grid": {"x": 4, "y": 38, "w": 242, "h": 210},
        "wx_icon": {"x": 260, "y": 36, "w": 28, "h": 28},
        "temp": {"x": 286, "y": 34},
        "wx_desc": {"x": 346, "y": 42},
        "feels": {"x": 260, "y": 66},
        "wind": {"x": 260, "y": 84},
        "temp_range": {"x": 260, "y": 102},
        "humidity": {"x": 260, "y": 120},
        "custom_text": {"x": 260, "y": 140, "text": ""},
        "yi_label": {"x": 260, "y": 160},
        "yi_text": {"x": 278, "y": 161},
        "ji_label": {"x": 260, "y": 145},
        "ji_text": {"x": 278, "y": 146},
        "bal": {"x": 260, "y": 170},
        "quote": {"x": 0, "y": 265},
        "time_bar": {"x": 0, "y": 284, "w": 400, "h": 16},
        # 网站连通性监控（根据需要修改）
        "net_google": {"x": 260, "y": 185},
        "net_github": {"x": 260, "y": 199},
        "net_baidu": {"x": 260, "y": 213},
    }


def load_layout():
    if os.path.exists(LAYOUT_FILE):
        try:
            with open(LAYOUT_FILE) as f:
                saved = json.load(f)
            layout = default_layout()
            for k in layout:
                if k in saved:
                    if isinstance(layout[k], dict) and isinstance(saved[k], dict):
                        layout[k].update(saved[k])
                    else:
                        layout[k] = saved[k]
            return layout
        except Exception:
            pass
    return default_layout()


def save_layout(data):
    with open(LAYOUT_FILE, "w") as f:
        json.dump(data, f)


# ── 宜忌/格言 ────────────────────────────────────────────────────────
YI = [
    "祭祀出行嫁娶", "祈福开市交易", "会友订婚纳采", "入学上任修造", "出行搬家入宅",
    "订婚嫁娶开光", "祭祀祈福求嗣", "会友出行上任", "开市交易立券", "纳财栽种牧养",
    "嫁娶出行会友", "祈福开市搬家", "祭祀入学修造", "订婚纳采出行", "会友上任开市",
    "祈福求嗣嫁娶", "出行搬家入宅", "祭祀祈福开光", "订婚嫁娶纳采", "开市立券交易",
    "修造动土上梁", "入学会友出行", "纳财栽种牧养", "祭祀祈福求嗣", "出行嫁娶搬家",
    "会友开市交易", "订婚纳采上任", "祈福求嗣修造", "嫁娶出行入学", "祭祀搬家入宅",
]

JI = [
    "动土安葬行丧", "作灶伐木安葬", "开仓出财破土", "词讼行丧安葬", "移徙入宅作灶",
    "开仓出货伐木", "安葬行丧破土", "词讼作灶伐木", "安葬行丧移徙", "开仓出货作灶",
    "动土破土行丧", "伐木安葬词讼", "移徙入宅作灶", "开仓出货伐木", "安葬行丧破土",
    "词讼动土作灶", "移徙入宅安葬", "伐木开仓出货", "作灶行丧词讼", "动土破土安葬",
    "嫁娶出行入宅", "开仓伐木安葬", "作灶词讼破土", "移徙入宅行丧", "开仓出货作灶",
    "动土安葬伐木", "词讼行丧破土", "移徙入宅作灶", "伐木开仓安葬", "行丧动土破土",
]

QUOTES = [
    "日拱一卒功不唐捐", "但行好事莫问前程", "念念不忘必有回响",
    "凡是过往皆为序章", "保持热爱奔赴山海", "道阻且长行则将至",
]

WX_TEXT = {
    0: "晴", 1: "少云", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "中阵雨", 82: "强阵雨",
    85: "阵雪", 86: "阵雪",
    95: "雷暴", 96: "冰雹", 99: "强冰雹",
}


# ── DeepSeek 余额 ───────────────────────────────────────────────────
def fetch_bal():
    global _cache
    t = datetime.now().timestamp()
    if _cache["ds"] and t - _cache["ts"] < 600:
        return _cache["ds"]
    if not DEEPSEEK_API_KEY:
        return None
    try:
        req = urllib.request.Request(
            "https://api.deepseek.com/user/balance",
            headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
        )
        d = json.loads(urllib.request.urlopen(req, timeout=3).read())
        bal = d["balance_infos"][0]["total_balance"]
        _cache["ds"] = bal
        _cache["ts"] = t
        return bal
    except Exception:
        return _cache["ds"]


# ── Funnycoo 电量 ───────────────────────────────────────────────────
def fetch_battery():
    """从 funnycoo API 获取设备电量，缓存 10 分钟"""
    global _cache
    t = datetime.now().timestamp()
    if _cache.get("bat_ts") and t - _cache["bat_ts"] < 600:
        return _cache.get("bat")
    if not FUNNYCOO_DEV or not FUNNYCOO_PW:
        return None
    try:
        r = urllib.request.urlopen(
            f"http://funnycoo.cn:4000/api/verify-access-password?"
            f"devId={FUNNYCOO_DEV}&password={FUNNYCOO_PW}",
            timeout=5,
        )
        d = json.loads(r.read())
        if not d.get("success"):
            return _cache.get("bat")
        sess = d["session"]
        req = urllib.request.Request(
            f"http://funnycoo.cn:4000/api/device-config/{FUNNYCOO_DEV}",
            headers={"session": sess},
        )
        r2 = urllib.request.urlopen(req, timeout=5)
        d2 = json.loads(r2.read())
        bat = d2["data"]["deviceInfo"].get("batteryLevel")
        if bat:
            _cache["bat"] = float(bat)
            _cache["bat_ts"] = t
        return _cache.get("bat")
    except Exception:
        return _cache.get("bat")


# ── 网站连通性检测 ──────────────────────────────────────────────────
# 修改此列表添加你要监控的网站
NET_SITES = [
    ("net_google", "Google", "https://www.google.com"),
    ("net_github", "GitHub", "https://github.com"),
    ("net_baidu", "百度", "https://www.baidu.com"),
]

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE


def check_net():
    global _cache
    t = datetime.now().timestamp()
    if _cache.get("net_ts") and t - _cache["net_ts"] < 60:
        return _cache.get("net", {})
    result = {}
    for key, name, url in NET_SITES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            ctx = _ssl_ctx if url.startswith("https") else None
            r = urllib.request.urlopen(req, timeout=3, context=ctx)
            result[key] = r.status < 500
        except HTTPError as e:
            result[key] = e.code < 500
        except Exception:
            result[key] = False
    _cache["net"] = result
    _cache["net_ts"] = t
    return result


# ── 天气（Open-Meteo 免费 API）──────────────────────────────────────
def get_wx(lat=None, lng=None):
    if lat is None:
        lat = WX_LAT
    if lng is None:
        lng = WX_LNG
    try:
        u = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lng}"
            f"&current=temperature_2m,weather_code,relative_humidity_2m,"
            f"wind_speed_10m,apparent_temperature"
            f"&daily=temperature_2m_max,temperature_2m_min"
            f"&timezone=Asia/Shanghai&forecast_days=1"
        )
        d = json.loads(urllib.request.urlopen(u, timeout=3).read())
        c, dy = d["current"], d["daily"]
        return {
            "temp": int(c["temperature_2m"]),
            "feels": int(c["apparent_temperature"]),
            "h": c["relative_humidity_2m"],
            "w": c["wind_speed_10m"],
            "code": c["weather_code"],
            "hi": int(dy["temperature_2m_max"][0]),
            "lo": int(dy["temperature_2m_min"][0]),
        }
    except Exception:
        return None


# ── 天气图标（PIL 手绘，兼容墨水屏无 emoji 字体）──────────────────
def _draw_cloud(draw, cx, cy, sz, color):
    w, h = sz, int(sz * 0.55)
    draw.ellipse([cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2], fill=color)
    draw.ellipse([cx - w // 3, cy - h, cx + w // 6, cy], fill=color)
    draw.ellipse([cx - w // 6, cy - h - 1, cx + w // 3, cy], fill=color)
    draw.rectangle([cx - w // 2, cy, cx + w // 2, cy + h // 2], fill=color)


def draw_weather_icon(draw, code, x, y, sz=24):
    cx, cy = x + sz // 2, y + sz // 2
    if code == 0:  # 晴
        r = sz // 3
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
        for a in range(0, 360, 45):
            ra = math.radians(a)
            x1 = cx + int((r + 2) * math.cos(ra))
            y1 = cy + int((r + 2) * math.sin(ra))
            x2 = cx + int((r + 6) * math.cos(ra))
            y2 = cy + int((r + 6) * math.sin(ra))
            draw.line([x1, y1, x2, y2], fill=BLACK, width=2)
    elif 1 <= code <= 3:  # 多云
        _draw_cloud(draw, cx, cy, sz, BLACK)
        if code == 1:
            sr = sz // 5
            sx, sy = cx + sz // 3, cy - sz // 4
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=BLACK)
        elif code == 2:
            sr = sz // 4
            sx, sy = cx - sz // 3, cy - sz // 5
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=BLACK)
    elif 45 <= code <= 48:  # 雾
        for i in range(3):
            ly = cy - 5 + i * 5
            for j in range(3):
                draw.line([cx - 7 + j * 7, ly, cx - 1 + j * 7, ly], fill=BLACK, width=1)
    elif 51 <= code <= 65:  # 雨
        _draw_cloud(draw, cx, cy - 1, sz, BLACK)
        for i in range(3):
            rx = cx - 7 + i * 7
            draw.line([rx, cy + 7, rx - 1, cy + 13], fill=BLACK, width=2)
    elif 80 <= code <= 82:  # 阵雨
        _draw_cloud(draw, cx, cy - 1, sz, BLACK)
        for i in range(4):
            rx = cx - 9 + i * 6
            draw.line([rx, cy + 7, rx - 1, cy + 13], fill=BLACK, width=2)
    elif 71 <= code <= 86:  # 雪
        _draw_cloud(draw, cx, cy - 1, sz, BLACK)
        for i in range(3):
            sx, sy = cx - 7 + i * 7, cy + 9
            r = 2
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=BLACK)
            draw.ellipse([sx - r, sy + 3 - r, sx + r, sy + 3 + r], fill=BLACK)
    elif 95 <= code <= 99:  # 雷暴
        _draw_cloud(draw, cx, cy - 1, sz, BLACK)
        pts = [
            (cx - 1, cy + 5), (cx + 5, cy + 5),
            (cx + 2, cy + 10), (cx, cy + 10),
            (cx + 3, cy + 15), (cx - 2, cy + 10),
            (cx - 1, cy + 10), (cx - 4, cy + 5),
        ]
        draw.polygon(pts, fill=BLACK)


# ── 三色强制 / 后处理 ──────────────────────────────────────────────
def enforce_three_colors(img):
    """将图像颜色压缩为仅黑/白/红，消除 PIL 抗锯齿灰边"""
    pixels = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b = pixels[x, y]
            if (r, g, b) in (BLACK, WHITE, RED):
                continue
            if r > 180 and g > 180 and b > 180:
                pixels[x, y] = WHITE
            elif r > 120 and g < 100 and b < 100:
                pixels[x, y] = RED
            else:
                pixels[x, y] = BLACK
    return img


def apply_invert(img):
    """黑白反转（红色不变）"""
    pixels = img.load()
    for y in range(img.height):
        for x in range(img.width):
            c = pixels[x, y]
            if c == WHITE:
                pixels[x, y] = BLACK
            elif c == BLACK:
                pixels[x, y] = WHITE
    return img


def apply_rotate(img):
    return img.transpose(Image.ROTATE_180)


def apply_post_process(img, layout, for_device=False):
    img = enforce_three_colors(img)
    if layout.get("invert"):
        img = apply_invert(img)
    if for_device and layout.get("rotate_180"):
        img = apply_rotate(img)
    return img


# ── 主渲染函数 ──────────────────────────────────────────────────────
def render(now=None, layout=None, for_editor=False):
    if now is None:
        now = datetime.now(TZ)
    if layout is None:
        layout = load_layout()
    scale = layout.get("font_scale", 1.0)
    f = get_fonts(scale)

    def ef(el, size):
        """元素字体：优先用元素自己的 font_scale，否则用全局"""
        if el and isinstance(el, dict) and el.get("font_scale"):
            return get_fonts(el["font_scale"])[size]
        return f[size]

    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)

    # 白色外框
    BW = 4
    TW2 = BW * 3
    d.rectangle([0, 0, W, TW2], fill=WHITE)
    d.rectangle([0, H - BW, W, H], fill=WHITE)
    d.rectangle([0, 0, BW, H], fill=WHITE)
    d.rectangle([W - BW, 0, W, H], fill=WHITE)

    yr, mo, dy = now.year, now.month, now.day
    wd = now.weekday()
    wd_str = ["一", "二", "三", "四", "五", "六", "日"][wd]
    z = ZhDate.from_datetime(datetime(yr, mo, dy))
    lunar = f"农历{LM[z.lunar_month - 1]}{LD[z.lunar_day - 1]}"

    wx = None if for_editor else get_wx()
    bal = None if for_editor else fetch_bal()
    net_status = {} if for_editor else check_net()
    bat_raw = None if for_editor else fetch_battery()
    bat_pct = int(float(bat_raw)) if bat_raw else None

    def L(key, default=None):
        v = layout.get(key, {})
        if v.get("hidden"):
            return None
        if default:
            r = dict(default)
            r.update(v)
            return r
        return v

    # ── 顶栏（黑底白字）──
    topbar = L("topbar", {"x": 0, "y": 0, "w": 400, "h": 32})
    d.rectangle(
        [topbar["x"], topbar["y"], topbar["x"] + topbar.get("w", W), topbar["y"] + topbar.get("h", 32)],
        fill=BLACK,
    )

    items = []
    p = L("date", {"x": 6, "y": 6})
    if p:
        items.append((f"{mo}/{dy}", ef(p, 18), WHITE, p["x"], p["y"]))
    p = L("weekday", {"x": 60, "y": 6})
    if p:
        fc = RED if wd > 4 else WHITE
        items.append((f"周{wd_str}", ef(p, 18), fc, p["x"], p["y"]))
    p = L("ganzhi", {"x": 120, "y": 6})
    if p:
        items.append((f"{shengxiao_bazi(yr)}{zodiac_cn(yr)}年", ef(p, 14), WHITE, p["x"], p["y"]))
    p = L("lunar", {"x": 190, "y": 6})
    if p:
        items.append((lunar, ef(p, 14), WHITE, p["x"], p["y"]))
    p = L("wx_time", {"x": 310, "y": 6})
    if p:
        p["y"] = max(0, min(p["y"], 32 - 14))
        items.append((f"天气{now.strftime('%H:%M')}", ef(p, 14), WHITE, p["x"], p["y"]))

    # 电池
    p = L("battery", {"x": 340, "y": 6})
    if p:
        p["y"] = max(0, min(p["y"], 32 - 14))
        bx, by = p["x"], p["y"]
        bw, bh = 26, 13
        d.rectangle([bx, by, bx + bw - 3, by + bh - 1], outline=WHITE, width=2)
        d.rectangle([bx + bw - 3, by + 3, bx + bw, by + bh - 4], fill=WHITE)
        if bat_pct is not None:
            fill_w = max(0, int((bw - 8) * bat_pct / 100))
            if fill_w > 0:
                d.rectangle([bx + 3, by + 3, bx + 3 + fill_w, by + bh - 4], fill=WHITE)
        bat_txt = f"{bat_pct}%" if bat_pct else "--%"
        d.text((bx + bw + 4, by - 1), bat_txt, fill=WHITE, font=ef(p, 12))

    for txt, fs, fc, tx, ty in items:
        d.text((tx, ty), txt, fill=fc, font=fs)

    # ── 左栏：日历 ──
    cg = L("cal_grid", {"x": 4, "y": 38, "w": 242, "h": 210})
    if cg:
        clx, cly = cg["x"], cg["y"]
        cw, ch = 34, 28
        for i, wc in enumerate(["一", "二", "三", "四", "五", "六", "日"]):
            x = clx + i * cw
            d.text((x + 6, cly), wc, fill=RED if i >= 5 else BLACK, font=ef(cg, 16))
        fwd = datetime(yr, mo, 1).weekday()
        dim = 31 if mo == 12 else (datetime(yr, mo + 1, 1) - datetime(yr, mo, 1)).days
        day = 1
        for row in range(6):
            cy = cly + 22 + row * ch
            if day > dim:
                break
            for col in range(7):
                if row == 0 and col < fwd:
                    continue
                if day > dim:
                    break
                x = clx + col * cw
                if day == dy:
                    d.rounded_rectangle([x + 1, cy + 1, x + cw - 3, cy + ch - 3], radius=3, fill=RED)
                    d.text((x + 6, cy + 2), str(day), fill=WHITE, font=ef(cg, 17))
                else:
                    d.text((x + 6, cy + 2), str(day), fill=RED if col >= 5 else BLACK, font=ef(cg, 16))
                day += 1

    # ── 右栏：天气 + 信息 ──
    rx0 = clx + 7 * 34 + 6 if cg else 244
    ry = cly if cg else 38

    wi = L("wx_icon", {"x": rx0, "y": ry, "w": 28, "h": 28})
    tp = L("temp", {"x": rx0 + 26, "y": ry - 2})
    wd_p = L("wx_desc", {"x": rx0 + 86, "y": ry + 8})
    if wx and wi and tp and wd_p:
        desc = WX_TEXT.get(wx["code"], str(wx["code"]))
        draw_weather_icon(d, wx["code"], wi["x"], wi["y"], sz=22)
        d.text((tp["x"], tp["y"]), f"{wx['temp']}°", fill=RED, font=ef(tp, 36))
        d.text((wd_p["x"], wd_p["y"]), desc, fill=BLACK, font=ef(wd_p, 14))
    elif for_editor and wi and tp and wd_p:
        d.text((wi["x"], wi["y"]), "☀", fill=BLACK, font=ef(wi, 18))
        d.text((tp["x"], tp["y"]), "0°", fill=RED, font=ef(tp, 36))
        d.text((wd_p["x"], wd_p["y"]), "晴", fill=BLACK, font=ef(wd_p, 14))
    if wi:
        ry += 30

    fl = L("feels", {"x": rx0, "y": ry})
    if fl:
        if wx:
            d.text((fl["x"], fl["y"]), f"体感{wx['feels']}°  湿度{wx['h']}%", fill=BLACK, font=ef(fl, 14))
        elif for_editor:
            d.text((fl["x"], fl["y"]), "体感0°  湿度0%", fill=BLACK, font=ef(fl, 14))
    if fl:
        ry += 18

    wn = L("wind", {"x": rx0, "y": ry})
    if wn:
        if wx:
            d.text((wn["x"], wn["y"]), f"风速{wx['w']}km/h", fill=BLACK, font=ef(wn, 14))
        elif for_editor:
            d.text((wn["x"], wn["y"]), "风速0km/h", fill=BLACK, font=ef(wn, 14))
    if wn:
        ry += 18

    tr = L("temp_range", {"x": rx0, "y": ry})
    if tr:
        if wx:
            d.text((tr["x"], tr["y"]), f"↑{wx['hi']}° ↓{wx['lo']}°", fill=BLACK, font=ef(tr, 14))
        elif for_editor:
            d.text((tr["x"], tr["y"]), "↑0° ↓0°", fill=BLACK, font=ef(tr, 14))
    if tr:
        ry += 22

    hm = L("humidity", {"x": rx0, "y": ry})
    if hm:
        if wx:
            d.text((hm["x"], hm["y"]), f"湿度{wx['h']}%", fill=BLACK, font=ef(hm, 14))
        elif for_editor:
            d.text((hm["x"], hm["y"]), "湿度0%", fill=BLACK, font=ef(hm, 14))
    if hm:
        ry += 18

    ct = L("custom_text", {"x": rx0, "y": ry})
    if ct:
        txt = ct.get("text", "")
        if for_editor:
            txt = txt or "自定义"
        if txt:
            d.text((ct["x"], ct["y"]), txt, fill=BLACK, font=ef(ct, 14))

    # 宜忌
    yi, ji = YI[dy % 30], JI[dy % 30]
    yl = L("yi_label", {"x": rx0, "y": ry})
    yt = L("yi_text", {"x": rx0 + 18, "y": ry + 1})
    if yl and yt:
        d.text((yl["x"], yl["y"]), "宜", fill=RED, font=ef(yl, 16))
        d.text((yt["x"], yt["y"]), yi, fill=BLACK, font=ef(yt, 13))
        ry += 18

    jl = L("ji_label", {"x": rx0, "y": ry})
    jt = L("ji_text", {"x": rx0 + 18, "y": ry + 1})
    if jl and jt:
        d.text((jl["x"], jl["y"]), "忌", fill=BLACK, font=ef(jl, 16))
        d.text((jt["x"], jt["y"]), ji, fill=BLACK, font=ef(jt, 13))
        ry += 22

    # 余额
    bl = L("bal", {"x": rx0, "y": ry})
    if bl:
        if bal:
            try:
                bal_f = float(bal)
            except ValueError:
                bal_f = 0
            color = RED if bal_f < 1 else BLACK
            d.text((bl["x"], bl["y"]), f"DeepSeek ￥{bal}", fill=color, font=ef(bl, 14))
        elif for_editor:
            d.text((bl["x"], bl["y"]), "DeepSeek ￥0.00", fill=RED, font=ef(bl, 14))
        ry += 18

    # 网站连通
    for key, name, url in NET_SITES:
        el = L(key, {"x": rx0, "y": ry})
        if el:
            ok = net_status.get(key, False) if not for_editor else True
            icon = "■" if ok else "□"
            color = BLACK if ok else RED
            d.text((el["x"], el["y"]), f"{icon} {name}", fill=color, font=ef(el, 14))
            ry += 16

    # 分隔线 + 一言
    qp = L("quote", {"x": 0, "y": 265})
    if qp:
        sep_y = qp["y"] - 5
        d.line([(6, sep_y), (W - 6, sep_y)], fill=BLACK, width=1)
        quote = random.choice(QUOTES)
        bb = d.textbbox((0, 0), quote, font=ef(qp, 15))
        tw = bb[2] - bb[0]
        d.text(((W - tw) // 2, qp["y"]), quote, fill=BLACK, font=ef(qp, 15))

    # 底栏
    tb = L("time_bar", {"x": 0, "y": H - 16, "w": W, "h": 16})
    if tb:
        bw = tb.get("w", W)
        bh = tb.get("h", 16)
        d.rectangle([tb["x"], tb["y"], tb["x"] + bw, tb["y"] + bh], fill=BLACK)
        txt = f"更新{now.strftime('%H:%M')}  北京时间"
        bb = d.textbbox((0, 0), txt, font=ef(tb, 13))
        tw = bb[2] - bb[0]
        if tw > bw - 12:
            txt = f"{now.strftime('%H:%M')}"
            bb = d.textbbox((0, 0), txt, font=ef(tb, 13))
            tw = bb[2] - bb[0]
        tx = tb["x"] + max(6, (bw - tw) // 2)
        d.text(
            (tx, tb["y"] + (bh - (bb[3] - bb[1])) // 2 - bb[1]),
            txt,
            fill=WHITE,
            font=ef(tb, 13),
        )

    return img


# ── 日志 ─────────────────────────────────────────────────────────────
logging.basicConfig(
    filename="/tmp/funnycoo_req.log",
    level=logging.INFO,
    format="%(asctime)s %(message)s",
)
logger = logging.getLogger("funnycoo")


# ── API 路由 ────────────────────────────────────────────────────────
@app.route("/generate-image")
def gen():
    bat = request.args.get("battery", "")
    logger.info(
        f"GEN ip={request.remote_addr} battery={bat} "
        f"args={dict(request.args)} headers={dict(request.headers)}"
    )
    if bat:
        try:
            _cache["bat"] = float(bat)
        except ValueError:
            pass
    img = render()
    img = apply_post_process(img, load_layout(), for_device=True)
    buf = io.BytesIO()
    img.save(buf, "BMP")
    buf.seek(0)
    data = buf.getvalue()
    return Response(data, mimetype="image/bmp",
        headers={"Content-Length": str(len(data)), "wt": "1005"})


@app.route("/screen.png")
def png():
    bat = request.args.get("battery", "")
    logger.info(
        f"PNG ip={request.remote_addr} battery={bat} "
        f"args={dict(request.args)} headers={dict(request.headers)}"
    )
    if bat:
        try:
            _cache["bat"] = float(bat)
        except ValueError:
            pass
    img = render()
    img = apply_post_process(img, load_layout(), for_device=True)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/")
def idx():
    ts = datetime.now(TZ).timestamp()
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>MSPA3</title>
<style>body{{text-align:center;font-family:sans-serif;background:#1a1a2e;color:#eee;padding:20px}}
a{{color:#00f0ff}}img{{border:3px solid #333;border-radius:4px}}</style></head>
<body><h1>MSPA3 E-Ink Server</h1>
<p>/screen.png | /generate-image</p>
<p><a href="/editor">🎨 布局编辑器</a></p>
<img src="/screen.png?t={ts}"></body></html>"""


@app.route("/api/layout", methods=["GET", "POST"])
def layout_api():
    if request.method == "POST":
        data = request.get_json()
        if data:
            save_layout(data)
        return jsonify({"ok": True})
    return jsonify(load_layout())


@app.route("/api/preview")
def api_preview():
    layout = load_layout()
    img = render(layout=layout)
    img = apply_post_process(img, layout)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/api/editor-preview", methods=["POST"])
def api_editor_preview():
    layout = request.get_json(force=True)
    img = render(layout=layout, for_editor=True)
    img = apply_post_process(img, layout)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/api/editor-data")
def api_editor_data():
    now = datetime.now(TZ)
    yr, mo, dy = now.year, now.month, now.day
    wd = now.weekday()
    wd_str = ["一", "二", "三", "四", "五", "六", "日"][wd]
    z = ZhDate.from_datetime(datetime(yr, mo, dy))
    lunar = f"农历{LM[z.lunar_month - 1]}{LD[z.lunar_day - 1]}"
    bat = _cache.get("bat")
    bat_pct = int(float(bat)) if bat else None
    yi, ji = YI[dy % 30], JI[dy % 30]
    net_status = check_net()
    net_data = {}
    for key, name, url in NET_SITES:
        ok = net_status.get(key, True)
        net_data[key] = f"{'■' if ok else '□'} {name}"
    return jsonify(
        {
            "date": f"{mo}/{dy}",
            "weekday": f"周{wd_str}",
            "ganzhi": f"{shengxiao_bazi(yr)}{zodiac_cn(yr)}年",
            "lunar": lunar,
            "battery": f"电量{bat_pct}%" if bat_pct else "电量--%",
            "wx_time": f"天气{now.strftime('%H:%M')}",
            "wx_icon": "☀",
            "temp": "0°",
            "wx_desc": "晴",
            "feels": "体感0°  湿度0%",
            "wind": "风速0km/h",
            "temp_range": "↑0° ↓0°",
            "humidity": "湿度0%",
            "custom_text": "自定义",
            "yi_label": "宜",
            "yi_text": yi,
            "ji_label": "忌",
            "ji_text": ji,
            "bal": "DeepSeek ￥0.00",
            **net_data,
            "quote": "一言",
            "time_bar": "底栏",
            "topbar": "顶栏",
            "cal_grid": "日历",
        }
    )


@app.route("/editor")
def editor():
    with open(os.path.join(os.path.dirname(__file__), "editor.html"), encoding="utf-8") as fh:
        return fh.read()


if __name__ == "__main__":
    print("🚀 MSPA3 E-Ink Server @ :8099")
    app.run(host="0.0.0.0", port=8099, debug=False)

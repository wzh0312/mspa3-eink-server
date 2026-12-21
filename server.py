#!/usr/bin/env python3
"""Funnycoo MSPA3 — 自动布局 无需拖拽"""
from flask import Flask, request, send_file, jsonify
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
from zoneinfo import ZoneInfo
import io, math, json, os, urllib.request, random, ssl

from urllib.error import HTTPError

W, H = 400, 300
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED   = (255, 0, 0)
TZ = ZoneInfo("Asia/Shanghai")

F = os.getenv("FONT_PATH") or next((path for path in (
    os.path.expanduser("~/.fonts/SimHei.ttf"),
    os.path.expanduser("~/.local/share/fonts/SimHei.ttf"),
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc",
) if os.path.isfile(path)), "SimHei.ttf")

def get_fonts(scale=1.0):
    """根据缩放比例返回所有字号字体"""
    def fs(s): return max(8, int(s * scale))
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

from zhdate import ZhDate
LM=["正","二","三","四","五","六","七","八","九","十","冬","腊"]
LD=["初一","初二","初三","初四","初五","初六","初七","初八","初九","初十",
    "十一","十二","十三","十四","十五","十六","十七","十八","十九","二十",
    "廿一","廿二","廿三","廿四","廿五","廿六","廿七","廿八","廿九","三十"]
SS=["甲","乙","丙","丁","戊","己","庚","辛","壬","癸"]
BB=["子","丑","寅","卯","辰","巳","午","未","申","酉","戌","亥"]
AA=["鼠","牛","虎","兔","龙","蛇","马","羊","猴","鸡","狗","猪"]
def sb(y):return SS[(y-4)%10]+BB[(y-4)%12]
def zc(y):return AA[(y-4)%12]

_cache={"ds":None,"bat":None,"ts":0}
LAYOUT_FILE = os.getenv("LAYOUT_FILE") or "./layout.json"

def default_layout():
    return {
        "invert": False,
        "rotate_180": False,
        "font_scale": 1.0,
        "topbar":{"x":0,"y":0,"w":400,"h":32},
        "date":{"x":6,"y":6},"weekday":{"x":60,"y":6},"ganzhi":{"x":120,"y":6},
        "lunar":{"x":190,"y":6},"wx_time":{"x":310,"y":6},
        "battery":{"x":330,"y":6},
        "cal_grid":{"x":4,"y":43,"w":242,"h":190},
        "wx_icon":{"x":252,"y":36,"w":28,"h":28},"temp":{"x":300,"y":33},
        "wx_desc":{"x":252,"y":66},"feels":{"x":252,"y":112},
        "wind":{"x":252,"y":140},"temp_range":{"x":300,"y":88},
        "humidity":{"x":260,"y":120},
        "custom_text":{"x":260,"y":140,"text":""},
        "yi_label":{"x":260,"y":160},"yi_text":{"x":278,"y":161},
        "ji_label":{"x":260,"y":145},"ji_text":{"x":278,"y":146},
        "bal":{"x":252,"y":230},"quote":{"x":0,"y":253},"time_bar":{"x":0,"y":278,"w":400,"h":22},
        # 网站连通状态
        "net_google":{"x":252,"y":170},"net_github":{"x":252,"y":184},
        "net_home":{"x":252,"y":198},"net_lab":{"x":252,"y":212},
        "net_deepseek":{"x":260,"y":241},"net_baidu":{"x":260,"y":255},
        "net_nas":{"x":260,"y":269},"net_adguard":{"x":260,"y":283},
    }

def load_layout():
    if os.path.exists(LAYOUT_FILE):
        try:
            with open(LAYOUT_FILE) as f:saved=json.load(f)
            layout=default_layout()
            for k in layout:
                if k in saved:
                    if isinstance(layout[k], dict) and isinstance(saved[k], dict):
                        layout[k].update(saved[k])
                    else:
                        layout[k] = saved[k]
            return layout
        except:pass
    return default_layout()

def save_layout(data):
    with open(LAYOUT_FILE,'w') as f:json.dump(data,f)
Y=["祭祀出行嫁娶","祈福开市交易","会友订婚纳采","入学上任修造","出行搬家入宅","订婚嫁娶开光",
   "祭祀祈福求嗣","会友出行上任","开市交易立券","纳财栽种牧养","嫁娶出行会友","祈福开市搬家",
   "祭祀入学修造","订婚纳采出行","会友上任开市","祈福求嗣嫁娶","出行搬家入宅","祭祀祈福开光",
   "订婚嫁娶纳采","开市立券交易","修造动土上梁","入学会友出行","纳财栽种牧养","祭祀祈福求嗣",
   "出行嫁娶搬家","会友开市交易","订婚纳采上任","祈福求嗣修造","嫁娶出行入学","祭祀搬家入宅"]
J=["动土安葬行丧","作灶伐木安葬","开仓出财破土","词讼行丧安葬","移徙入宅作灶","开仓出货伐木",
   "安葬行丧破土","词讼作灶伐木","安葬行丧移徙","开仓出货作灶","动土破土行丧","伐木安葬词讼",
   "移徙入宅作灶","开仓出货伐木","安葬行丧破土","词讼动土作灶","移徙入宅安葬","伐木开仓出货",
   "作灶行丧词讼","动土破土安葬","嫁娶出行入宅","开仓伐木安葬","作灶词讼破土","移徙入宅行丧",
   "开仓出货作灶","动土安葬伐木","词讼行丧破土","移徙入宅作灶","伐木开仓安葬","行丧动土破土"]
Q=["日拱一卒功不唐捐","但行好事莫问前程","念念不忘必有回响","凡是过往皆为序章","保持热爱奔赴山海","道阻且长行则将至"]
WXT={0:"晴",1:"少云",2:"多云",3:"阴",45:"雾",48:"雾凇",51:"毛毛雨",53:"毛毛雨",55:"毛毛雨",
     61:"小雨",63:"中雨",65:"大雨",71:"小雪",73:"中雪",75:"大雪",77:"雪粒",80:"阵雨",
     81:"中阵雨",82:"强阵雨",85:"阵雪",86:"阵雪",95:"雷暴",96:"冰雹",99:"强冰雹"}

def fetch_bal():
    global _cache
    t=datetime.now().timestamp()
    if _cache["ds"] is not None and t-_cache["ts"]<600:return _cache["ds"]
    k=os.getenv("DEEPSEEK_API_KEY")
    if not k:return None
    try:
        r=urllib.request.Request('https://api.deepseek.com/user/balance',headers={'Authorization':f'Bearer {k}'})
        d=json.loads(urllib.request.urlopen(r,timeout=3).read())
        bal=d['balance_infos'][0]['total_balance']; _cache["ds"]=bal; _cache["ts"]=t; return bal
    except:return _cache["ds"]

FUNNYCOO_DEV = os.getenv("FUNNYCOO_DEVICE_ID")
FUNNYCOO_PW = os.getenv("FUNNYCOO_DEVICE_PASSWORD")

def fetch_battery():
    """从funnycoo API获取电量，缓存10分钟"""
    global _cache
    t = datetime.now().timestamp()
    if not FUNNYCOO_DEV or not FUNNYCOO_PW:
        return None
    if _cache.get("bat_ts") and t - _cache["bat_ts"] < 600:
        return _cache.get("bat")
    try:
        r = urllib.request.urlopen(
            f"http://funnycoo.cn:4000/api/verify-access-password?devId={FUNNYCOO_DEV}&password={FUNNYCOO_PW}",
            timeout=5)
        d = json.loads(r.read())
        if not d.get("success"): return _cache.get("bat")
        sess = d["session"]
        req = urllib.request.Request(
            f"http://funnycoo.cn:4000/api/device-config/{FUNNYCOO_DEV}",
            headers={"session": sess})
        r2 = urllib.request.urlopen(req, timeout=5)
        d2 = json.loads(r2.read())
        bat = d2["data"]["deviceInfo"].get("batteryLevel")
        if bat is not None:
            _cache["bat"] = float(bat)
            _cache["bat_ts"] = t
        return _cache.get("bat")
    except:
        return _cache.get("bat")

NET_SITES = [
    ("net_google", "Google", "https://www.google.com"),
    ("net_github", "GitHub", "https://github.com"),
    ("net_home", "个人主页", os.getenv("NET_HOME_URL")),
    ("net_lab", "控制面板", os.getenv("NET_LAB_URL")),
    ("net_deepseek", "DeepSeek", "https://api.deepseek.com"),
    ("net_baidu", "百度", "https://www.baidu.com"),
    ("net_nas", "NAS", os.getenv("NET_NAS_URL")),
    ("net_adguard", "AdGuard", os.getenv("NET_ADGUARD_URL")),
]
NET_SITES = [site for site in NET_SITES if site[2]]

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE

def check_net():
    """检查各网站连通性，缓存60秒"""
    global _cache
    t = datetime.now().timestamp()
    if _cache.get("net_ts") and t - _cache["net_ts"] < 60:
        return _cache.get("net", {})
    result = {}
    for key, name, url in NET_SITES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            r = urllib.request.urlopen(req, timeout=3, context=_ssl_ctx if url.startswith("https") else None)
            result[key] = r.status < 500
        except HTTPError as e:
            result[key] = e.code < 500  # 401/403等认证错误也算可达
        except:
            result[key] = False
    _cache["net"] = result
    _cache["net_ts"] = t
    return result

def get_wx():
    lat = os.getenv("WX_LAT") or "39.9"
    lng = os.getenv("WX_LNG") or "116.4"
    try:
        u=f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}&current=temperature_2m,weather_code,relative_humidity_2m,wind_speed_10m,apparent_temperature&daily=temperature_2m_max,temperature_2m_min&timezone=Asia/Shanghai&forecast_days=1"
        d=json.loads(urllib.request.urlopen(u,timeout=3).read())
        c,dy=d["current"],d["daily"]
        return {"temp":int(c["temperature_2m"]),"feels":int(c["apparent_temperature"]),
                "h":c["relative_humidity_2m"],"w":c["wind_speed_10m"],
                "code":c["weather_code"],"hi":int(dy["temperature_2m_max"][0]),
                "lo":int(dy["temperature_2m_min"][0])}
    except:return None

def _wx(draw,code,x,y,sz=24):
    cx,cy=x+sz//2,y+sz//2
    if code==0:
        r=sz//3;draw.ellipse([cx-r,cy-r,cx+r,cy+r],fill=BLACK)
        for a in range(0,360,45):
            ra=math.radians(a);x1=cx+int((r+2)*math.cos(ra));y1=cy+int((r+2)*math.sin(ra))
            x2=cx+int((r+6)*math.cos(ra));y2=cy+int((r+6)*math.sin(ra))
            draw.line([x1,y1,x2,y2],fill=BLACK,width=2)
    elif 1<=code<=3:
        _c(draw,cx,cy,sz,BLACK)
        if code==1:sr=sz//5;sx,sy=cx+sz//3,cy-sz//4;draw.ellipse([sx-sr,sy-sr,sx+sr,sy+sr],fill=BLACK)
        elif code==2:sr=sz//4;sx,sy=cx-sz//3,cy-sz//5;draw.ellipse([sx-sr,sy-sr,sx+sr,sy+sr],fill=BLACK)
    elif 45<=code<=48:
        for i in range(3):
            ly=cy-5+i*5
            for j in range(3):draw.line([cx-7+j*7,ly,cx-1+j*7,ly],fill=BLACK,width=1)
    elif 51<=code<=65:
        _c(draw,cx,cy-1,sz,BLACK)
        for i in range(3):rx=cx-7+i*7;draw.line([rx,cy+7,rx-1,cy+13],fill=BLACK,width=2)
    elif 80<=code<=82:
        _c(draw,cx,cy-1,sz,BLACK)
        for i in range(4):rx=cx-9+i*6;draw.line([rx,cy+7,rx-1,cy+13],fill=BLACK,width=2)
    elif 71<=code<=86:
        _c(draw,cx,cy-1,sz,BLACK)
        for i in range(3):
            sx=cx-7+i*7;sy=cy+9;r=2
            draw.ellipse([sx-r,sy-r,sx+r,sy+r],fill=BLACK)
            draw.ellipse([sx-r,sy+3-r,sx+r,sy+3+r],fill=BLACK)
    elif 95<=code<=99:
        _c(draw,cx,cy-1,sz,BLACK)
        pts=[(cx-1,cy+5),(cx+5,cy+5),(cx+2,cy+10),(cx,cy+10),(cx+3,cy+15),(cx-2,cy+10),(cx-1,cy+10),(cx-4,cy+5)]
        draw.polygon(pts,fill=BLACK)

def _c(draw,cx,cy,sz,c):
    w,h=sz,int(sz*.55)
    draw.ellipse([cx-w//2,cy-h//2,cx+w//2,cy+h//2],fill=c)
    draw.ellipse([cx-w//3,cy-h,cx+w//6,cy],fill=c)
    draw.ellipse([cx-w//6,cy-h-1,cx+w//3,cy],fill=c)
    draw.rectangle([cx-w//2,cy,cx+w//2,cy+h//2],fill=c)

def enforce_three_colors(img):
    """将图像颜色压缩为仅黑/白/红三色"""
    pixels = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b = pixels[x, y]
            if (r, g, b) == BLACK or (r, g, b) == WHITE or (r, g, b) == RED:
                continue
            if r > 180 and g > 180 and b > 180:
                pixels[x, y] = WHITE
            elif r > 120 and g < 100 and b < 100:
                pixels[x, y] = RED
            else:
                pixels[x, y] = BLACK
    return img

def apply_invert(img):
    """黑白反转（红色保持不变）"""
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
    """旋转 180 度"""
    return img.transpose(Image.ROTATE_180)

def apply_post_process(img, layout, for_device=False):
    """统一后处理：三色 + 反转 + 旋转（仅设备端）"""
    img = enforce_three_colors(img)
    if layout.get("invert"): img = apply_invert(img)
    if for_device and layout.get("rotate_180"): img = apply_rotate(img)
    return img

def render(now=None, layout=None, for_editor=False):
    """渲染墨水屏画面。layout 参数传入布局覆盖默认硬编码位置。
    for_editor=True 时不拉取天气/余额等网络数据（用占位文本），加速编辑器预览。"""
    if now is None: now = datetime.now(TZ)
    if layout is None: layout = load_layout()
    scale = layout.get("font_scale", 1.0)
    f = get_fonts(scale)  # 动态字号
    def ef(el, size):
        """元素字体：优先用元素自己的font_scale（绝对值），否则用全局"""
        if el and isinstance(el, dict) and el.get("font_scale"):
            return get_fonts(el["font_scale"])[size]
        return f[size]
    img = Image.new("RGB",(W,H),WHITE); d = ImageDraw.Draw(img)

    # ══════ 白色外框（不遮内容，画面外侧）══════
    BW = 4
    TW2 = BW * 3
    d.rectangle([0, 0, W, TW2], fill=WHITE)
    d.rectangle([0, H-BW, W, H], fill=WHITE)
    d.rectangle([0, 0, BW, H], fill=WHITE)
    d.rectangle([W-BW, 0, W, H], fill=WHITE)

    yr,mo,dy = now.year, now.month, now.day
    wd = now.weekday(); wd_str = ["一","二","三","四","五","六","日"][wd]
    z = ZhDate.from_datetime(datetime(yr,mo,dy))
    lunar = f"农历{LM[z.lunar_month-1]}{LD[z.lunar_day-1]}"
    wx = None if for_editor else get_wx()
    bal = None if for_editor else fetch_bal()
    net_status = {} if for_editor else check_net()
    bat_raw = None if for_editor else fetch_battery()
    bat_pct = int(float(bat_raw)) if bat_raw is not None else None

    def L(key, default=None):
        """从布局获取元素位置，layout 值覆盖 default"""
        v = layout.get(key, {})
        if v.get("hidden"): return None  # 已隐藏
        if default:
            r = dict(default)
            r.update(v)
            return r
        return v

    # ══════ 顶栏（黑底白字）══════
    topbar = L("topbar", {"x":0,"y":0,"w":400,"h":32})
    if topbar:
        d.rectangle([topbar["x"],topbar["y"],topbar["x"]+topbar.get("w",W),topbar["y"]+topbar.get("h",32)], fill=BLACK)

    # 顶栏元素：紧凑排列
    p = L("date",{"x":6,"y":6})
    items = [(f"{mo}/{dy}", ef(p, 18), WHITE, p["x"], p["y"])] if p else []
    p = L("weekday",{"x":60,"y":6})
    if p: fc = RED if wd > 4 else WHITE; items.append((f"周{wd_str}", ef(p, 18), fc, p["x"], p["y"]))
    p = L("ganzhi",{"x":120,"y":6})
    if p: items.append((f"{sb(yr)}{zc(yr)}年", ef(p, 14), WHITE, p["x"], p["y"]))
    p = L("lunar",{"x":190,"y":6})
    if p: items.append((lunar, ef(p, 14), WHITE, p["x"], p["y"]))
    p = L("wx_time",{"x":310,"y":6})
    if p:
        p["y"] = max(0, min(p["y"], 32 - 14))
        wx_s = f"天气{now.strftime('%H:%M')}"
        items.append((wx_s, ef(p, 14), WHITE, p["x"], p["y"]))
    # 电量图标 — 数字内嵌 + 分段设计（精致比例）
    p = L("battery",{"x":330,"y":6})
    if p:
        p["y"] = max(0, min(p["y"], 32 - 20))
        bx, by = p["x"], p["y"]
        bw, bh = 46, 20  # 电池主体（紧凑比例）
        pad_i = 3  # 内边距
        # 正极凸起
        term_w, term_h = 3, 8
        term_y = by + (bh - term_h) // 2
        d.rectangle([bx+bw, term_y, bx+bw+term_w, term_y+term_h], fill=WHITE)
        # 凸起与主体连接过渡
        d.rectangle([bx+bw-1, term_y+1, bx+bw, term_y+term_h-1], fill=WHITE)
        # 主体外框（2px粗线，墨水屏必备）
        d.rectangle([bx, by, bx+bw, by+bh], outline=WHITE, width=2)
        # 内腔
        ix, iy = bx+pad_i, by+pad_i
        iw, ih = bw-pad_i*2, bh-pad_i*2
        # 电量填充条 + 分段线
        if bat_pct is not None and bat_pct > 0:
            fill_w = max(2, int(iw * bat_pct / 100))
            d.rectangle([ix, iy, ix+fill_w, iy+ih], fill=WHITE)
            # 3条分段竖线（模拟电池分段格）
            for seg in range(1, 4):
                sx = ix + iw * seg // 4
                if sx < ix + fill_w - 1:
                    d.line([(sx, iy+3), (sx, iy+ih-3)], fill=BLACK, width=1)
        # 数字内嵌（黑底pill + 白字，确保任何填充比例下可读）
        bat_txt = f"{bat_pct}%" if bat_pct else "--%"
        bat_font = ef(p, 12)
        bb = d.textbbox((0,0), bat_txt, font=bat_font)
        tw, th = bb[2]-bb[0], bb[3]-bb[1]
        tx = bx + (bw - tw) // 2
        ty = by + (bh - th) // 2 - bb[1]
        pad = 1
        d.rectangle([tx-pad, ty-pad, tx+tw+pad, ty+th+pad], fill=BLACK)
        d.text((tx, ty), bat_txt, fill=WHITE, font=bat_font)
    for txt,fs,fc,tx,ty in items:
        d.text((tx,ty), txt, fill=fc, font=fs)

    # ══════ 左栏日历 ══════
    cg = L("cal_grid",{"x":4,"y":38,"w":242,"h":210})
    if cg:
        clx,cly = cg["x"], cg["y"]
        cw,ch = 34,28
        for i,wc in enumerate(["一","二","三","四","五","六","日"]):
            x = clx + i*cw
            d.text((x+6,cly), wc, fill=RED if i>=5 else BLACK, font=ef(cg, 16))
        fwd = datetime(yr,mo,1).weekday()
        dim = 31 if mo==12 else (datetime(yr,mo+1,1)-datetime(yr,mo,1)).days
        # ── 本月节假日集合（红框标记）──
        hd = set()
        for m,fd in [(1,1),(5,1),(10,1),(10,2),(10,3)]:  # 元旦/劳动节/国庆1-3
            if m==mo: hd.add(fd)
        if mo==4:  # 清明（21世纪近似公式，验证2026=5/2027=5/2028=4/2029=4/2030=5 ✅）
            hd.add(int((yr%100)*0.2422+4.81) - (yr%100)//4)
        LUNAR_FEST = {1:{1,2,3}, 5:{5}, 8:{15}}  # 春节初一~初三 / 端午初五 / 中秋十五
        for dd in range(1, dim+1):  # 农历月可跨公历月（春节常在2月），全月扫描
            zz = ZhDate.from_datetime(datetime(yr,mo,dd))
            lm, ld = zz.lunar_month, zz.lunar_day
            if lm in LUNAR_FEST and ld in LUNAR_FEST[lm]: hd.add(dd)
        for dd in range(1, dim+1):  # 除夕 = 腊月最后一天（次日子时转正月）
            zz = ZhDate.from_datetime(datetime(yr,mo,dd))
            nd = datetime(yr,mo,dd+1) if dd<dim else (datetime(yr+1,1,1) if mo==12 else datetime(yr,mo+1,1))
            if zz.lunar_month==12 and ZhDate.from_datetime(nd).lunar_month==1: hd.add(dd)
        day = 1
        for row in range(6):
            cy = cly + 22 + row*ch
            if day > dim: break
            for col in range(7):
                if row==0 and col<fwd: continue
                if day>dim: break
                x = clx + col*cw
                if day==dy:
                    d.rounded_rectangle([x+1,cy+1,x+cw-3,cy+ch-3], radius=3, fill=RED)
                    d.text((x+6,cy+2), str(day), fill=WHITE, font=ef(cg, 17))
                else:
                    is_hd = day in hd
                    d.text((x+6,cy+2), str(day), fill=RED if (col>=5 or is_hd) else BLACK, font=ef(cg, 16))
                    if is_hd:  # 节假日红框（2px，墨水屏可辨识）
                        d.rectangle([x+1,cy+1,x+cw-3,cy+ch-3], outline=RED, width=2)
                day += 1

    # ══════ 右栏信息区 ══════
    rx0 = clx + 7*34 + 6 if cg else 244
    ry = cly if cg else 38

    # 天气图标 + 温度
    wi = L("wx_icon",{"x":rx0,"y":ry,"w":28,"h":28})
    tp = L("temp",{"x":rx0+26,"y":ry-2})
    wd_p = L("wx_desc",{"x":rx0+86,"y":ry+8})
    if wx and wi and tp and wd_p:
        desc = WXT.get(wx["code"], str(wx["code"]))
        _wx(d, wx["code"], wi["x"], wi["y"], sz=22)
        d.text((tp["x"],tp["y"]), f"{wx['temp']}°", fill=RED, font=ef(tp, 36))
        d.text((wd_p["x"],wd_p["y"]), desc, fill=BLACK, font=ef(wd_p, 14))
    elif for_editor and wi and tp and wd_p:
        d.text((wi["x"],wi["y"]), "☀", fill=BLACK, font=ef(wi, 18))
        d.text((tp["x"],tp["y"]), "0°", fill=RED, font=ef(tp, 36))
        d.text((wd_p["x"],wd_p["y"]), "晴", fill=BLACK, font=ef(wd_p, 14))
    if wi: ry += 30

    # 体感/湿度
    fl = L("feels",{"x":rx0,"y":ry})
    if fl:
        if wx: d.text((fl["x"],fl["y"]), f"体感{wx['feels']}°  湿度{wx['h']}%", fill=BLACK, font=ef(fl, 14))
        elif for_editor: d.text((fl["x"],fl["y"]), "体感0°  湿度0%", fill=BLACK, font=ef(fl, 14))
    if fl: ry += 18

    # 风速
    wn = L("wind",{"x":rx0,"y":ry})
    if wn:
        if wx: d.text((wn["x"],wn["y"]), f"风速{wx['w']}km/h", fill=BLACK, font=ef(wn, 14))
        elif for_editor: d.text((wn["x"],wn["y"]), "风速0km/h", fill=BLACK, font=ef(wn, 14))
    if wn: ry += 18

    # 温度范围
    tr = L("temp_range",{"x":rx0,"y":ry})
    if tr:
        if wx: d.text((tr["x"],tr["y"]), f"↑{wx['hi']}° ↓{wx['lo']}°", fill=BLACK, font=ef(tr, 14))
        elif for_editor: d.text((tr["x"],tr["y"]), "↑0° ↓0°", fill=BLACK, font=ef(tr, 14))
    if tr: ry += 22

    # 湿度（独立显示）
    hm = L("humidity",{"x":rx0,"y":ry})
    if hm:
        if wx: d.text((hm["x"],hm["y"]), f"湿度{wx['h']}%", fill=BLACK, font=ef(hm, 14))
        elif for_editor: d.text((hm["x"],hm["y"]), "湿度0%", fill=BLACK, font=ef(hm, 14))
    if hm: ry += 18

    # 自定义文字
    ct = L("custom_text",{"x":rx0,"y":ry})
    if ct:
        txt = ct.get("text","")
        if for_editor: txt = txt or "自定义"
        if txt: d.text((ct["x"],ct["y"]), txt, fill=BLACK, font=ef(ct, 14))

    # 宜
    yi,ji = Y[dy%30], J[dy%30]
    yl = L("yi_label",{"x":rx0,"y":ry})
    yt = L("yi_text",{"x":rx0+18,"y":ry+1})
    if yl and yt:
        d.text((yl["x"],yl["y"]), "宜", fill=RED, font=ef(yl, 16))
        d.text((yt["x"],yt["y"]), yi, fill=BLACK, font=ef(yt, 13))
        ry += 18

    # 忌
    jl = L("ji_label",{"x":rx0,"y":ry})
    jt = L("ji_text",{"x":rx0+18,"y":ry+1})
    if jl and jt:
        d.text((jl["x"],jl["y"]), "忌", fill=BLACK, font=ef(jl, 16))
        d.text((jt["x"],jt["y"]), ji, fill=BLACK, font=ef(jt, 13))
        ry += 22

    # 余额
    bl = L("bal",{"x":rx0,"y":ry})
    if bl:
        if bal:
            try: bal_f = float(bal)
            except: bal_f = 0
            color = RED if bal_f < 1 else BLACK
            d.text((bl["x"],bl["y"]), f"DeepSeek ￥{bal}", fill=color, font=ef(bl, 14))
        elif for_editor: d.text((bl["x"],bl["y"]), "DeepSeek ￥0.00", fill=RED, font=ef(bl, 14))
        ry += 18

    # ══════ 网站连通 ══════
    for key, name, url in NET_SITES:
        el = L(key, {"x": rx0, "y": ry})
        if el:
            ok = net_status.get(key, False) if not for_editor else True
            icon = "■" if ok else "□"
            color = BLACK if ok else RED
            d.text((el["x"], el["y"]), f"{icon} {name}", fill=color, font=ef(el, 14))
            ry += 16

    # ══════ 分隔线 + 一言 ══════
    qp = L("quote",{"x":0,"y":265})
    if qp:
        sep_y = qp["y"] - 5
        d.line([(6,sep_y),(W-6,sep_y)], fill=BLACK, width=1)
        quote = random.choice(Q)
        bb = d.textbbox((0,0), quote, font=ef(qp, 15)); tw = bb[2]-bb[0]
        d.text(((W-tw)//2, qp["y"]), quote, fill=BLACK, font=ef(qp, 15))

    # ══════ 底栏 ══════
    tb = L("time_bar",{"x":0,"y":H-22,"w":W,"h":22})
    if tb:
        bw = tb.get("w", W)
        bh = tb.get("h", 22)
        d.rectangle([tb["x"],tb["y"],tb["x"]+bw,tb["y"]+bh], fill=BLACK)
        txt = f"更新{now.strftime('%H:%M')}  北京时间"
        # 文字居中，超出裁剪
        bb = d.textbbox((0,0), txt, font=ef(tb, 14))
        tw = bb[2]-bb[0]
        if tw > bw - 12:
            txt = f"{now.strftime('%H:%M')}"  # 太窄只显示时间
            bb = d.textbbox((0,0), txt, font=ef(tb, 14))
            tw = bb[2]-bb[0]
        tx = tb["x"] + max(6, (bw - tw) // 2)
        d.text((tx, tb["y"] + (bh - (bb[3]-bb[1])) // 2 - bb[1]), txt, fill=WHITE, font=ef(tb, 14))

    # ══════ 板块分区红框（画在最上层，不被内容遮挡）══════
    def sec_box(x0, y0, x1, y1):
        d.rectangle([x0, y0, x1, y1], outline=RED, width=2)
    if cg:  # 日历板块（跟随 cal_grid 布局坐标）
        sec_box(cg["x"]-2, cg["y"]-2, cg["x"]+cg["w"]+2, cg["y"]+cg["h"]+2)
    sec_box(248, 29, 396, 154)   # 天气板块（icon/温度/体感/风速）
    sec_box(248, 158, 396, 178)  # 余额板块（独立红框，2px 间隙）
    sec_box(248, 180, 396, 248)  # 站点板块

    return img

import logging
logging.getLogger("werkzeug").setLevel(logging.WARNING)
logger = logging.getLogger('funnycoo')

app=Flask(__name__)
@app.route("/generate-image")
def gen():
    bat=request.args.get("battery","")
    if bat:
        try:_cache["bat"]=float(bat)
        except:pass
    try:
        img=render();img=apply_post_process(img, load_layout(), for_device=True)
    except Exception as e:
        # 兜底：渲染异常时返回错误提示图，避免设备画面永久定格
        logger.error(f"render error: {type(e).__name__}")
        img=Image.new("RGB",(W,H),WHITE)
        dd=ImageDraw.Draw(img)
        dd.text((110,140),"渲染错误",fill=RED,font=get_fonts(1.0)[36])
        img=apply_post_process(img, load_layout(), for_device=True)
    buf=io.BytesIO();img.save(buf,"BMP");buf.seek(0)
    data=buf.getvalue()
    from flask import Response
    return Response(data, mimetype="image/bmp",
        headers={"Content-Length": str(len(data)), "wt": "1010"})

@app.route("/screen.png")
def png():
    bat=request.args.get("battery","")
    if bat:
        try:_cache["bat"]=float(bat)
        except:pass
    img=render();img=apply_post_process(img, load_layout(), for_device=True)
    buf=io.BytesIO();img.save(buf,"PNG");buf.seek(0)
    return send_file(buf,mimetype="image/png")

@app.route("/")
def idx():
    return '<!DOCTYPE html><html><head><meta charset="utf-8"><title>MSPA3</title><style>body{text-align:center;font-family:sans-serif;background:#1a1a2e;color:#eee;padding:20px}a{color:#00f0ff}img{border:3px solid #333;border-radius:4px}</style></head><body><h1>MSPA3 v10</h1><p>/screen.png | /generate-image</p><p><a href="/editor">🎨 布局编辑器</a></p><img src="/screen.png?t='+str(datetime.now(TZ).timestamp())+'"></body></html>'

@app.route("/api/layout",methods=["GET","POST"])
def layout_api():
    if request.method=="POST":
        data=request.get_json()
        if data: save_layout(data)
        return jsonify({"ok":True})
    return jsonify(load_layout())

@app.route("/api/preview")
def api_preview():
    layout = load_layout()
    img=render(layout=layout);img=apply_post_process(img, layout)
    buf=io.BytesIO();img.save(buf,"PNG");buf.seek(0)
    return send_file(buf,mimetype="image/png")

@app.route("/api/editor-preview",methods=["POST"])
def api_editor_preview():
    layout = request.get_json(force=True)
    img=render(layout=layout,for_editor=True);img=apply_post_process(img, layout)
    buf=io.BytesIO();img.save(buf,"PNG");buf.seek(0)
    return send_file(buf,mimetype="image/png")

@app.route("/api/editor-data")
def api_editor_data():
    now=datetime.now(TZ)
    yr,mo,dy=now.year,now.month,now.day
    wd=now.weekday();wd_str=["一","二","三","四","五","六","日"][wd]
    z=ZhDate.from_datetime(datetime(yr,mo,dy))
    lunar=f"农历{LM[z.lunar_month-1]}{LD[z.lunar_day-1]}"
    bat=_cache.get("bat");bat_pct=int(float(bat)) if bat else None
    yi,ji=Y[dy%30],J[dy%30]
    net_status = check_net()
    net_data = {}
    for key, name, url in NET_SITES:
        ok = net_status.get(key, True)
        net_data[key] = f"{'■' if ok else '□'} {name}"
    return jsonify({
        "date":f"{mo}/{dy}","weekday":f"周{wd_str}",
        "ganzhi":f"{sb(yr)}{zc(yr)}年","lunar":lunar,
        "battery":f"电量{bat_pct}%" if bat_pct else "电量--%",
        "wx_time":f"天气{now.strftime('%H:%M')}",
        "wx_icon":"☀","temp":"0°","wx_desc":"晴",
        "feels":"体感0°  湿度0%","wind":"风速0km/h",
        "temp_range":"↑0° ↓0°",
        "humidity":"湿度0%","custom_text":"自定义",
        "yi_label":"宜","yi_text":yi,"ji_label":"忌","ji_text":ji,
        "bal":"DeepSeek ￥0.00",
        **net_data,
        "quote":"一言","time_bar":"底栏","topbar":"顶栏","cal_grid":"日历"
    })

@app.route("/editor")
def editor():
    return '''<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>MSPA3 WYSIWYG 编辑器</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
body{font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;background:#0a0a0f;color:#eee;overflow:hidden;height:100vh;display:flex;flex-direction:column}
.header{display:flex;align-items:center;justify-content:space-between;padding:8px 12px;background:#111126;border-bottom:1px solid #222}
.header h1{font-size:14px;color:#00f0ff}
.header .btns{display:flex;gap:6px}
.header button{padding:6px 12px;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:bold}
.btn-save{background:#00f0ff;color:#000}
.btn-reset{background:#ff6600;color:#fff}
.btn-preview{background:#666;color:#fff}
.content{flex:1;display:flex;overflow:hidden}
.sidebar{width:200px;background:#111126;padding:10px;overflow-y:auto;border-right:1px solid #222;flex-shrink:0}
.sidebar h3{font-size:12px;color:#888;margin-bottom:6px;text-transform:uppercase;letter-spacing:1px}
.el-list{display:flex;flex-direction:column;gap:3px}
.el-item{padding:6px 8px;background:#1a1a30;border:1px solid #222;border-radius:4px;font-size:12px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;transition:all .15s}
.el-item:hover{border-color:#00f0ff;background:#1a1a40}
.el-item.active{border-color:#00f0ff;background:rgba(0,240,255,.1);box-shadow:0 0 6px rgba(0,240,255,.3)}
.el-item .pos{font-size:10px;color:#666;font-family:monospace}
.el-item .del{font-size:14px;color:#c44;cursor:pointer;padding:0 4px;display:none;line-height:1}
.el-item:hover .del{display:inline}
.el-item .del:hover{color:#f44}
.canvas-area{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:15px;overflow:auto}
.canvas-wrap{position:relative;width:400px;height:300px;flex-shrink:0;box-sizing:content-box;box-shadow:0 0 30px rgba(0,240,255,.1);border:solid #fff;border-width:36px 24px 25px 24px}
.canvas-wrap img{position:absolute;top:0;left:0;width:100%;height:100%;pointer-events:none}
.atom{position:absolute;cursor:grab;font-size:11px;font-weight:bold;white-space:nowrap;user-select:none;touch-action:none;transition:box-shadow .1s;border:2px solid transparent;border-radius:2px;padding:1px 3px;background:transparent}
.atom:hover{border-color:rgba(0,240,255,.6)}
.atom.active{border-color:#00f0ff;z-index:100;box-shadow:0 0 10px rgba(0,240,255,.5);background:rgba(0,240,255,.12)}
.atom.time_bar{color:#fff}
.atom.cal_grid{border:1px dashed #888;width:242px;height:210px;background:rgba(0,0,0,.05);display:flex;align-items:center;justify-content:center;font-size:10px;color:#666}
.atom.wx_icon{width:28px;height:28px;display:flex;align-items:center;justify-content:center}
.info-bar{margin-top:8px;font-size:11px;color:#888;font-family:monospace;display:flex;gap:12px}
.info-bar span b{color:#00f0ff}
.help{margin-top:8px;font-size:10px;color:#555;text-align:center}
.preview-box{position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:999;display:none;background:#111126;padding:15px;border-radius:10px;box-shadow:0 0 40px rgba(0,0,0,.8)}
.preview-box img{width:400px;height:300px;display:block;border:2px solid #333;border-radius:4px}
.preview-box .close{position:absolute;top:5px;right:10px;cursor:pointer;font-size:18px;color:#888}
.preview-box .label{color:#00f0ff;font-size:12px;margin-bottom:8px;text-align:center}
@media(max-width:600px){.sidebar{width:130px}.canvas-wrap{transform:scale(.85);transform-origin:center}}
</style></head><body>
<div class="header">
<h1>MSPA3 WYSIWYG 布局编辑器</h1>
<div class="btns">
<label style="display:flex;align-items:center;gap:4px;font-size:12px;color:#aaa;cursor:pointer;margin-right:12px">
<input type="checkbox" id="chkInvert" onchange="toggleInvert()" style="accent-color:#00f0ff">
反转
</label>
<label style="display:flex;align-items:center;gap:4px;font-size:12px;color:#aaa;cursor:pointer;margin-right:12px">
<input type="checkbox" id="chkRotate" onchange="toggleRotate()" style="accent-color:#ff6600">
旋转180°
</label>
<label style="display:flex;align-items:center;gap:4px;font-size:12px;color:#aaa;margin-right:12px">
全局字号
<input type="range" id="fontSlider" min="0.7" max="1.5" step="0.05" value="1.0" oninput="updateFontScale()"
 style="width:60px;accent-color:#00f0ff">
<span id="fontSliderVal" style="font-family:monospace;min-width:28px">1.0</span>
</label>
<label id="elFontLabel" style="display:none;align-items:center;gap:4px;font-size:12px;color:#ff6600;margin-right:12px">
元素字号
<input type="range" id="elFontSlider" min="0.7" max="1.5" step="0.05" value="1.0" oninput="updateElFontScale()"
 style="width:60px;accent-color:#ff6600">
<span id="elFontVal" style="font-family:monospace;min-width:28px">1.0</span>
<button onclick="resetElFont()" style="padding:2px 6px;font-size:10px;background:#c44;color:#fff;border:none;border-radius:3px;cursor:pointer">×</button>
</label>
<input id="customTextInput" placeholder="自定义文字..." onchange="updateCustomText()"
 style="width:120px;padding:4px 8px;border:1px solid #333;border-radius:4px;background:#1a1a30;color:#eee;font-size:12px;margin-right:8px">
<button class="btn-preview" onclick="togglePreview()">预览</button>
<button class="btn-reset" onclick="resetAll()">重置</button>
<button class="btn-save" onclick="save()">保存</button>
</div>
</div>
<div class="content">
<div class="sidebar">
<h3>元素列表</h3>
<div class="el-list" id="elList"></div>
</div>
<div class="canvas-area">
<div class="canvas-wrap" id="canvas">
<img id="bgImg" alt="bg">
</div>
<div class="info-bar">
<span>选中: <b id="curEl">无</b></span>
<span>X:<b id="curX">-</b> Y:<b id="curY">-</b></span>
</div>
<div class="help">鼠标/触摸拖动 方向键微调 Shift+方向键粗调</div>
</div>
</div>
<div class="preview-box" id="previewBox">
<span class="close" onclick="togglePreview()">x</span>
<div class="label">实时渲染预览</div>
<img id="previewImg" alt="preview">
</div>
<script>
var layout={},data={},selected=null,isDirty=false;
var sizes={
topbar:{w:400,h:32},date:{w:50,h:18},weekday:{w:45,h:18},ganzhi:{w:70,h:14},
lunar:{w:110,h:14},wx_time:{w:80,h:14},battery:{w:50,h:20},
cal_grid:{w:242,h:210},wx_icon:{w:28,h:28},temp:{w:50,h:36},
wx_desc:{w:30,h:14},feels:{w:130,h:14},wind:{w:90,h:14},
temp_range:{w:80,h:14},humidity:{w:80,h:14},custom_text:{w:100,h:14},
yi_label:{w:16,h:16},yi_text:{w:80,h:13},
ji_label:{w:16,h:16},ji_text:{w:80,h:13},bal:{w:90,h:14},
net_google:{w:100,h:14},net_github:{w:100,h:14},net_home:{w:110,h:14},net_lab:{w:110,h:14},
net_deepseek:{w:110,h:14},net_baidu:{w:90,h:14},net_nas:{w:80,h:14},net_adguard:{w:100,h:14},
quote:{w:400,h:15},time_bar:{w:400,h:22}
};
/* 每个元素的基准字号（渲染端 ef() 的实际 size），用于动态测宽 */
var baseFont={date:18,weekday:18,ganzhi:14,lunar:14,wx_time:14,battery:12,
temp:36,wx_desc:14,feels:14,wind:14,temp_range:14,humidity:14,custom_text:14,
yi_label:16,yi_text:13,ji_label:16,ji_text:13,bal:14,
net_google:14,net_github:14,net_home:14,net_lab:14,net_deepseek:14,net_baidu:14,net_nas:14,net_adguard:14,
quote:15,time_bar:14};
/* 固定尺寸元素（全宽/大区域/图标）不动态测量 */
var FIXED_KEYS={topbar:1,time_bar:1,quote:1,cal_grid:1,wx_icon:1};
var _mc=document.createElement("canvas").getContext("2d");
function atomSz(k){
  if(FIXED_KEYS[k])return sizes[k]||{w:50,h:16};
  var v=layout[k]||{};
  var fsc=(v.font_scale||layout.font_scale||1.0);
  var px=Math.round((baseFont[k]||14)*fsc);
  var txt=data[k]||"";
  _mc.font="bold "+px+"px SimHei,sans-serif";
  var tw=Math.ceil(_mc.measureText(txt).width);
  return {w:Math.max(tw+8,24),h:Math.max(Math.ceil(px*1.2)+4,18)};
}
var groups=[
["顶栏",["topbar","date","weekday","ganzhi","lunar","wx_time","battery"]],
["日历",["cal_grid"]],
["天气",["wx_icon","temp","wx_desc","feels","wind","temp_range","humidity"]],
["黄历",["yi_label","yi_text","ji_label","ji_text"]],
["网络",["net_google","net_github","net_home","net_lab","net_deepseek","net_baidu","net_nas","net_adguard"]],
["其他",["bal","custom_text","quote","time_bar"]]
];
async function init(){
var lr=await fetch("/api/layout"),dr=await fetch("/api/editor-data");
layout=await lr.json();data=await dr.json();
document.getElementById("chkInvert").checked=!!layout.invert;
document.getElementById("chkRotate").checked=!!layout.rotate_180;
var fs=layout.font_scale||1.0;
document.getElementById("fontSlider").value=fs;
document.getElementById("fontSliderVal").textContent=fs.toFixed(2);
if(layout.custom_text)document.getElementById("customTextInput").value=layout.custom_text.text||"";
renderSidebar();renderAtoms();
document.getElementById("bgImg").src="/api/preview?t="+Date.now();
}
function toggleInvert(){
layout.invert=document.getElementById("chkInvert").checked;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function updateFontScale(){
var v=parseFloat(document.getElementById("fontSlider").value);
document.getElementById("fontSliderVal").textContent=v.toFixed(2);
layout.font_scale=v;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function updateElFontScale(){
if(!selected||!layout[selected])return;
var v=parseFloat(document.getElementById("elFontSlider").value);
document.getElementById("elFontVal").textContent=v.toFixed(2);
layout[selected].font_scale=v;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function resetElFont(){
if(!selected||!layout[selected])return;
delete layout[selected].font_scale;
updateSelectElFont();
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function updateSelectElFont(){
if(selected&&layout[selected]){
var efs=layout[selected].font_scale||layout.font_scale||1.0;
document.getElementById("elFontLabel").style.display="flex";
document.getElementById("elFontSlider").value=efs;
document.getElementById("elFontVal").textContent=efs.toFixed(2);
}else{
document.getElementById("elFontLabel").style.display="none";
}
}
function toggleRotate(){
layout.rotate_180=document.getElementById("chkRotate").checked;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function updateCustomText(){
var txt=document.getElementById("customTextInput").value;
if(!layout.custom_text)layout.custom_text={};
layout.custom_text.text=txt;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function renderSidebar(){
var c=document.getElementById("elList");c.innerHTML="";
for(var gi=0;gi<groups.length;gi++){
var gname=groups[gi][0],keys=groups[gi][1];
var gh=document.createElement("div");gh.style.cssText="font-size:10px;color:#555;margin:6px 0 2px;letter-spacing:1px";gh.textContent=gname;c.appendChild(gh);
for(var ki=0;ki<keys.length;ki++){
var k=keys[ki];
var el=document.createElement("div");el.className="el-item";el.id="si-"+k;
if(layout[k]&&layout[k].hidden){el.style.opacity="0.35";el.style.textDecoration="line-through"}
var txt=(data[k]||k).substring(0,12);
el.innerHTML="<span>"+txt+"</span><span class='pos'>"+k+"</span>";
var del=document.createElement("span");del.className="del";del.title="删除";del.textContent="×";
del.onclick=(function(key){return function(e){e.stopPropagation();deleteEl(key)}})(k);
el.appendChild(del);
el.onclick=(function(key){return function(e){
if(layout[key]&&layout[key].hidden){restoreEl(key);return}
selectEl(key)
}})(k);
c.appendChild(el);
}
}
}
function renderAtoms(){
var c=document.getElementById("canvas");
var olds=c.querySelectorAll(".atom");
for(var i=0;i<olds.length;i++)olds[i].remove();
var fs=layout.font_scale||1.0;
for(var k in layout){
if(k==="topbar"||typeof layout[k]!=="object")continue;
var v=layout[k];
if(v.hidden)continue;
var el=document.createElement("div");el.className="atom "+k;el.id="atom-"+k;
el.style.left=v.x+"px";el.style.top=v.y+"px";
var sz=atomSz(k);
el.style.width=sz.w+"px";el.style.height=sz.h+"px";
el.style.color=(k==="temp")?"#c00":"#111";
if(k==="time_bar")el.style.color="#fff";
el.addEventListener("pointerdown",(function(key){return function(e){onDown(e,key)}})(k));
c.appendChild(el);
}
}
function deleteEl(k){
if(!confirm("删除元素 "+k+" ？"))return;
layout[k].hidden=true;
if(selected===k)selected=null;
renderSidebar();renderAtoms();
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function restoreEl(k){
delete layout[k].hidden;
renderSidebar();renderAtoms();
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
}
function selectEl(k){
selected=k;
var all=document.querySelectorAll(".atom");
for(var i=0;i<all.length;i++)all[i].classList.remove("active");
var als=document.querySelectorAll(".el-item");
for(var i=0;i<als.length;i++)als[i].classList.remove("active");
if(k){
var a=document.getElementById("atom-"+k);if(a)a.classList.add("active");
var s=document.getElementById("si-"+k);if(s)s.classList.add("active");
var v=layout[k];document.getElementById("curEl").textContent=k;
document.getElementById("curX").textContent=v.x;document.getElementById("curY").textContent=v.y;
updateSelectElFont();
}
}
var drag=null,offX=0,offY=0,previewT=null;
function onDown(e,k){e.preventDefault();selectEl(k);
var canvas=document.getElementById("canvas");
var rect=canvas.getBoundingClientRect();
var cs=getComputedStyle(canvas);
var bl=parseFloat(cs.borderLeftWidth),bt=parseFloat(cs.borderTopWidth);
var sx=canvas.clientWidth/(rect.width-bl-parseFloat(cs.borderRightWidth));
var sy=canvas.clientHeight/(rect.height-bt-parseFloat(cs.borderBottomWidth));
offX=(e.clientX-rect.left-bl)*sx-layout[k].x;
offY=(e.clientY-rect.top-bt)*sy-layout[k].y;
document.addEventListener("pointermove",onMove);
document.addEventListener("pointerup",onUp);
document.addEventListener("pointercancel",onUp);
drag={key:k};
}
function onMove(e){
if(!drag)return;
var canvas=document.getElementById("canvas");
var rect=canvas.getBoundingClientRect();
var cs=getComputedStyle(canvas);
var bl=parseFloat(cs.borderLeftWidth),bt=parseFloat(cs.borderTopWidth);
var sx=canvas.clientWidth/(rect.width-bl-parseFloat(cs.borderRightWidth));
var sy=canvas.clientHeight/(rect.height-bt-parseFloat(cs.borderBottomWidth));
var nx=(e.clientX-rect.left-bl)*sx-offX;
var ny=(e.clientY-rect.top-bt)*sy-offY;
var sz=atomSz(drag.key);
nx=Math.max(0,Math.min(nx,400-sz.w));
ny=Math.max(0,Math.min(ny,300-sz.h));
if(drag.key==="wx_time")ny=Math.max(0,Math.min(ny,18));
if(drag.key==="battery")ny=Math.max(0,Math.min(ny,12));
layout[drag.key].x=Math.round(nx);layout[drag.key].y=Math.round(ny);
var el=document.getElementById("atom-"+drag.key);
el.style.left=layout[drag.key].x+"px";el.style.top=layout[drag.key].y+"px";
document.getElementById("curX").textContent=layout[drag.key].x;
document.getElementById("curY").textContent=layout[drag.key].y;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,400);
}
function onUp(e){
if(!drag)return;
document.removeEventListener("pointermove",onMove);
document.removeEventListener("pointerup",onUp);
document.removeEventListener("pointercancel",onUp);
drag=null;
}
document.addEventListener("keydown",function(e){
if(!selected||!layout[selected])return;
var step=e.shiftKey?10:1;
var map={ArrowLeft:[-step,0],ArrowRight:[step,0],ArrowUp:[0,-step],ArrowDown:[0,step]};
if(!map[e.key])return;
e.preventDefault();
var sz=atomSz(selected);
layout[selected].x=Math.max(0,Math.min(400-sz.w,layout[selected].x+map[e.key][0]));
layout[selected].y=Math.max(0,Math.min(300-sz.h,layout[selected].y+map[e.key][1]));
var el=document.getElementById("atom-"+selected);
el.style.left=layout[selected].x+"px";el.style.top=layout[selected].y+"px";
document.getElementById("curX").textContent=layout[selected].x;
document.getElementById("curY").textContent=layout[selected].y;
isDirty=true;
if(previewT)clearTimeout(previewT);
previewT=setTimeout(updatePreview,200);
});
async function updatePreview(){
if(!isDirty)return;
try{
var r=await fetch("/api/editor-preview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(layout)});
var blob=await r.blob();
document.getElementById("bgImg").src=URL.createObjectURL(blob);
isDirty=false;
}catch(e){}
}
async function save(){
await fetch("/api/layout",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(layout)});
var r=await fetch("/api/preview?t="+Date.now());
var blob=await r.blob();
document.getElementById("bgImg").src=URL.createObjectURL(blob);
isDirty=false;
alert("已保存并应用！");
}
async function resetAll(){
if(!confirm("恢复默认布局？"))return;
await fetch("/api/layout",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({})});
location.reload();
}
function togglePreview(){
var box=document.getElementById("previewBox");
if(box.style.display==="block"){
box.style.display="none";
}else{
fetch("/api/preview?t="+Date.now()).then(function(r){return r.blob()}).then(function(b){
document.getElementById("previewImg").src=URL.createObjectURL(b);
box.style.display="block";
});
}
}
window.addEventListener("beforeunload",function(e){if(isDirty){e.preventDefault();e.returnValue=""}});
init();
</script></body></html>'''

if __name__=="__main__":
    print("🚀 v10 @ :8099")
    app.run(host="0.0.0.0",port=8099,debug=False)

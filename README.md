# MSPA3 E-Ink Render Server

自建墨水屏渲染服务，为 Funnycoo MSPA3 三色电子墨水屏（400×300）生成日历 + 天气 + 余额 + 网站监控状态画面。

自带 **WYSIWYG 拖拽布局编辑器**，可视化调整每个元素的显示位置，支持字缩放、颜色反转、旋转 180° 等后处理。

## 效果预览

![preview](https://github.com/user-attachments/assets/placeholder)

画面包含：
- **顶栏**：日期、星期、干支纪年、农历、天气更新时间、电池电量
- **左栏日历**：月历网格，今日红色高亮
- **右栏天气**：PIL 手绘天气图标 + 温度/体感/湿度/风速/温度范围
- **宜忌**：每日轮换（预制文案）
- **DeepSeek API 余额**（可选）
- **网站连通状态**：实时检测 Google/GitHub 等网站 HTTP 可达性
- **一言**：随机格言
- **底栏**：更新时间和时区

## 硬件要求

- Funnycoo MSPA3 墨水屏（COOIOT 系列，400×300 三色屏）
- 固件 1.9.x
- 设备 theme 设置为 **311**（画面API模式）
- 建议同时设置 picApi（中转）和 linkApi（直连备用）

## 快速开始

### 1. 安装依赖

```bash
pip install flask pillow zhdate
```

### 2. 安装中文字体

渲染需要黑体（SimHei）或同等粗细的中文字体：

```bash
# Ubuntu/Debian
sudo apt install fonts-wqy-zenhei

# 或手动下载 SimHei.ttf 放到 ~/.fonts/ 目录
```

也可以通过环境变量指定字体路径：

```bash
export FONT_PATH=/path/to/your/font.ttf
```

### 3. 配置环境变量

```bash
# 必需：Funnycoo 设备 ID（用于获取电量）
export FUNNYCOO_DEVICE_ID="你的设备ID"

# 必需：Funnycoo 设备密码（6位数字）
export FUNNYCOO_DEVICE_PASSWORD="你的设备密码"

# 可选：DeepSeek API Key（显示余额用）
export DEEPSEEK_API_KEY="sk-xxx"

# 可选：天气坐标（默认北京 39.9, 116.4）
export WX_LAT="34.97"
export WX_LNG="102.92"

# 可选：布局文件路径（默认 ./layout.json）
export LAYOUT_FILE="./layout.json"
```

### 4. 启动服务

```bash
python3 server.py
```

服务监听 `http://0.0.0.0:8099`

### 5. 配置设备

在 Funnycoo 平台（http://funnycoo.cn:4000）将设备配置为：

| 配置项 | 值 |
|--------|-----|
| theme | **311**（画面API模式） |
| picApi | `http://你的服务器IP:8099/screen.png`（中转模式，需公网可达） |
| linkApi | `你的服务器IP:8099`（直连模式，局域网内） |

> ⚠️ **中转模式（picApi）**：由 funnycoo 服务器代理请求，所以 picApi **必须是公网可访问的 URL**。如果服务器只有内网 IP，需要通过 Nginx 反代 + Cloudflare Tunnel 等方式暴露到公网。
>
> **直连模式（linkApi）**：设备直接连接你的服务器，局域网 IP 即可，格式为 `IP:端口`（不含 `http://`）。

### 6. 访问编辑器

浏览器打开 `http://你的服务器IP:8099/editor` 即可进入 WYSIWYG 布局编辑器。

## 布局编辑器

![editor](https://github.com/user-attachments/assets/placeholder)

功能：

- **拖拽定位**：鼠标/触摸拖拽任意元素调整位置
- **方向键微调**：选中元素后按方向键 ±1px，Shift+方向键 ±10px
- **全局字号缩放**：0.7x ~ 1.5x 滑块
- **元素独立字号**：选中某个元素后单独调整其字号
- **颜色反转**：黑↔白互换（红色不变）
- **旋转 180°**：画面颠倒（仅设备端生效，编辑器内不旋转）
- **自定义文字**：顶部输入框输入，可拖拽到任意位置显示
- **元素删除/恢复**：hover 显示 × 按钮，删除后变灰可恢复
- **实时预览**：拖拽停止 400ms 后自动重新渲染
- **自动保存提示**：未保存离开页面时提示

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/screen.png` | 渲染 PNG 图片（中转模式用） |
| GET | `/generate-image` | 渲染 BMP 图片（直连模式用） |
| GET | `/` | 预览页面 |
| GET | `/editor` | WYSIWYG 布局编辑器 |
| GET/POST | `/api/layout` | 读取/保存布局 JSON |
| GET | `/api/preview` | 用当前布局渲染完整画面 |
| POST | `/api/editor-preview` | 编辑器实时预览（跳过网络请求） |
| GET | `/api/editor-data` | 获取所有元素的文本内容 |

## 自定义网站监控

修改 `server.py` 中的 `NET_SITES` 列表：

```python
NET_SITES = [
    ("net_google", "Google", "https://www.google.com"),
    ("net_github", "GitHub", "https://github.com"),
    ("net_baidu", "百度", "https://www.baidu.com"),
    # 添加你自己的站点
    ("net_mysite", "我的网站", "https://example.com"),
]
```

同时需要在 `default_layout()` 和 `editor.html` 中的 `sizes`/`groups` 添加对应元素的默认位置和分组。

## systemd 开机自启

```ini
# /etc/systemd/system/mspa3-eink.service
[Unit]
Description=MSPA3 E-Ink Render Server
After=network-online.target

[Service]
Type=simple
User=your-user
ExecStart=/usr/bin/python3 /path/to/server.py
WorkingDirectory=/path/to/mspa3-eink-server
Environment="FUNNYCOO_DEVICE_ID=xxx"
Environment="FUNNYCOO_DEVICE_PASSWORD=xxx"
Environment="DEEPSEEK_API_KEY=xxx"
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now mspa3-eink
```

## 关键技术细节

- **三色强制后处理**：PIL 文字渲染会产生抗锯齿灰边，对所有输出图片应用 `enforce_three_colors()` 将全部像素压缩为纯黑/白/红
- **天气图标**：用 PIL `ImageDraw` 手绘矢量图形（太阳/云/雨/雪/雷暴），因为中文字体不支持 emoji
- **红色值**：必须用纯红 `(255,0,0)`，固件红色检测有阈值，`(200,0,0)` 会被识别为黑色
- **字体**：墨水屏分辨率低，必须用粗体黑体（SimHei），思源黑体 VF 太细不可读
- **电池图标**：PIL 手绘，`width=2` 粗线才能在墨水屏上可见
- **布局合并**：`load_layout()` 区分 dict 和标量值（`font_scale`/`invert` 等），避免标量 `.update()` 崩溃

## 项目结构

```
.
├── server.py       # 主渲染服务
├── editor.html     # WYSIWYG 编辑器（单文件 HTML）
├── layout.json     # 布局配置（自动生成）
└── README.md
```

## License

[MIT + NO CLAUDE (MITNC-1.0)](LICENSE)

## 致谢

- 天气数据：[Open-Meteo](https://open-meteo.com/)（免费，无需 API Key）
- 农历计算：[zhdate](https://github.com/CutePandaSh/zhdate)
- 墨水屏平台：[Funnycoo](http://funnycoo.cn)

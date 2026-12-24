# SaveAny 🎬

SaveAny 基于 `yt-dlp` 和 `FFmpeg`，把有权处理的视频保存到本地，并提供字幕导出、AI 笔记和本地画面分析。

## ✨ 功能特点

- 📥 **视频解析与下载**：粘贴视频链接或含短链接的抖音分享文案，查看可用画质；按资源情况直链下载，或由后端下载和合并音视频。
- 📝 **字幕与笔记**：优先提取平台字幕，支持导出 `SRT`、`VTT` 和 `TXT`；用 `DeepSeek` 生成流式摘要、可导出 `PNG` / `SVG` 的思维导图，以及基于字幕的问答。
- 🔎 **字幕查证**：在浏览器内生成带时间戳的时间线和关键词证据，支持 `TXT` 导出；可选本地字幕索引为问答提供字幕片段来源。
- 🎙️ **无字幕转录**：配置本机 `faster-whisper` 后，可在无可用平台字幕时上传本地音频或视频。
- 🖼️ **视觉分析**：上传本地视频，获取最多三张代表帧及逐帧 OCR；可选用本机 `Ollama` 解读画面，不依赖平台字幕。
- ♻️ **摘要恢复**：同账号、同链接、同语言的已完成摘要可在 7 天内恢复；已保存字幕可在失败重试时复用。
- 💳 **可选会员**：通过 `Stripe Checkout` 购买按月计期、不自动续费的 VIP；未配置支付不影响下载。

## 🏗️ 技术栈

### 后端

- **接口**：`FastAPI` + `Uvicorn`（HTTP 与 SSE）
- **媒体处理**：`yt-dlp` + `FFmpeg` / `ffprobe`（解析、下载、合并与抽帧）
- **AI 编排**：`LangGraph` + `DeepSeek`（摘要、导图和问答）
- **本地识别**：`faster-whisper`、macOS `Vision` 或 `Tesseract`（可选语音转录和画面 OCR）
- **本地模型与索引**：`Ollama` + `Chroma`（可选视觉解读、字幕嵌入与检索）
- **存储与支付**：`SQLite` + `Stripe`（账号、额度、任务与订单）

### 前端

- **界面与构建**：`Vue 3` + `Vite` + `Tailwind CSS`（视频解析结果和笔记面板）
- **笔记渲染**：`Marked` + `Markmap`（Markdown 与交互式思维导图）

## 🏛️ 架构分层

1. **浏览器**：`frontend/src/App.vue` 组织解析结果和账号状态，`VideoSummary.vue` 展示笔记和画面证据。
2. **API**：`backend/main.py` 提供解析与下载接口；`api_summarize.py` 接收笔记和视觉请求；`api_auth.py`、`api_payment.py` 分别处理登录与支付。
3. **处理与存储**：下载走 `downloader.py` 或 `douyin.py`；笔记走 `ai_graphs.py`；画面走 `video_visual.py`。账号、订单和链接摘要由 `database.py` 写入 SQLite，可选字幕索引由 `video_index.py` 管理。

## 📁 项目结构

```text
backend/
├── main.py                 # FastAPI 入口
├── api_summarize.py        # 摘要、问答与本地上传
├── ai_graphs.py            # 笔记工作流
├── video_visual.py         # 代表帧、OCR 和模型解读
├── .env.example            # 可选配置模板
└── fixtures/visual-cards.mp4 # 视觉验收静音样本
frontend/
├── vite.config.js          # 开发服务器与 API 代理
└── src/
    ├── App.vue             # 页面与账号状态
    ├── api/                # 接口与事件流
    └── components/         # 下载与笔记界面
docs/                       # 需求、设计与分阶段验收
```

<a id="quick-start"></a>

## 🚀 快速开始

### 前提条件

使用 **Python 3.11+**、**Node.js 22.12+** 和 `npm`。建议安装 `FFmpeg`，部分高清格式需要合并独立音视频轨。只下载视频不需要 `DeepSeek`、`Ollama` 或 `Stripe`。以下命令适用于 macOS 和 Linux；已有仓库可跳过克隆。

```bash
git clone https://github.com/josk3/ai-video-downloader.git
cd ai-video-downloader
```

### 后端安装

在项目根目录启动第一个终端：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

首次启动会初始化 SQLite。[健康检查](http://127.0.0.1:8000/api/health) 返回 `"status": "ok"` 即表示后端就绪。

### 前端安装

在项目根目录启动第二个终端：

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。Vite 默认将 `/api` 转发到 `http://localhost:8000`；后端地址不同时，可在启动前端时设置 `API_TARGET`。

<a id="config"></a>

### 可选配置

需要账号、AI 或支付功能时，在 `backend/` 下执行 `cp -n .env.example .env`，按 [配置模板](backend/.env.example) 填写所需项并重启后端。不要提交真实密钥。

| 配置 | 用途 |
| --- | --- |
| `JWT_SECRET`、`DEEPSEEK_API_KEY` | 分别用于登录令牌和笔记生成；签名密钥使用独立随机值。 |
| `VIDEO_INDEX_ENABLED=1` | 开启字幕索引；本机 Ollama 须安装 `qwen3-embedding:4b`。 |
| `WHISPER_MODEL_PATH` | 开启本地转录；指向已下载的 CTranslate2 模型目录，并安装 `requirements-transcription.txt` 中的依赖。 |
| `VIDEO_VISUAL_ENABLED=1` | 开启视觉分析；OCR 和视觉模型配置见[分析本地视频](#分析本地视频)。 |
| `STRIPE_SECRET_KEY`、`STRIPE_PRICE_ID_MONTHLY`、`STRIPE_WEBHOOK_SECRET`、`FRONTEND_URL` | 配置会员支付、一次性价格、Webhook 验签和付款回跳地址。 |

### 运行自动化测试

依赖安装后，在项目根目录执行。视觉测试使用真实 FFmpeg 与模拟 OCR、模型；支付测试不会创建真实订单。

```bash
backend/.venv/bin/python backend/test_douyin_share.py
backend/.venv/bin/python backend/test_payment.py
backend/.venv/bin/python backend/test_summary_task.py
backend/.venv/bin/python backend/test_video_index.py
backend/.venv/bin/python backend/test_video_visual.py
node frontend/test-render-markdown.mjs
node frontend/test-subtitle-report.mjs
npm --prefix frontend run build
```

真实识别验收需先启动本机 Ollama，并将 `VISUAL_MODEL`、OCR 所需配置作为环境变量传给测试进程，再给视觉测试加 `--live`；测试脚本不会自动读取 `backend/.env`。本机 Ollama 已安装嵌入模型时，可为索引测试加 `--ollama` 验证真实嵌入。

<a id="usage"></a>

## 📝 使用指南

### 下载视频与整理笔记

1. 粘贴有权下载的视频链接，点击「解析视频」，在左侧选择画质和格式。抖音可直接粘贴含短链接的整段分享文字。
2. 配置并登录后，在右侧查看「总结摘要」「字幕文本」「思维导图」与「AI 问答」。免费账号每日可发起 3 次总结，按 UTC 日期重置；有效期内的 VIP 不受此次数限制。
3. 在「字幕文本」导出字幕，或到「字幕报告」输入关键词，核对原句和时间范围，再下载 `TXT`。
4. 没有可用字幕且已启用转录时，在「总结摘要」点击「选择音频或视频」。上传上限为 64 MiB、10 分钟；FFmpeg 需支持 `fd` 协议。

字幕笔记会把相关字幕发送给 DeepSeek，问答还会发送问题。原始转录文件不发给 DeepSeek。请确认内容允许由第三方处理，API 调用可能产生费用。

### 分析本地视频

1. 确认 `ffmpeg` 和 `ffprobe` 支持 `fd` 协议，在 `backend/.env` 中设置 `VIDEO_VISUAL_ENABLED=1`。
2. 配置 OCR：安装 `Tesseract` 和对应语言包后，用 `VISUAL_OCR_LANG=eng` 或 `chi_sim+eng`。macOS 也可从项目根目录编译系统 Vision 助手，并将 `VISUAL_OCR_HELPER` 设为生成文件的绝对路径：

   ```bash
   clang -fobjc-arc -framework Foundation -framework Vision backend/vision_ocr.m -o "$HOME/.saveany-vision-ocr"
   ```

3. 如需模型解读，启动本机 Ollama，并将 `VISUAL_MODEL` 设为已下载、支持图像的模型，例如 `qwen3.5:4b`；建议以 `OLLAMA_NO_CLOUD=1` 启动 Ollama。未配置模型仍可查看代表帧和 OCR。
4. 重启后端，登录并解析一条链接。在「视觉分析」点击「选择本地视频」，上传 MP4、MOV 或 WebM。文件与当前链接无关，最多 64 MiB、10 分钟，不扣摘要额度；使用远程站点时，文件会上传到该站点后端。

可用 [6 秒静音样本](backend/fixtures/visual-cards.mp4) 验收：在 `0`、`2.4`、`4.8` 秒的采样点应分别看到 `CAT`、`DOG`、`BUS`。

### 本地联调 Stripe

当前页面套餐为 **9.90 元人民币 / 一个月 VIP**，不自动续费。在 Stripe 沙盒创建 **CNY 9.90 的一次性价格**，填入对应测试密钥和价格 ID。另开终端运行：

```bash
stripe login
stripe listen --events checkout.session.completed,checkout.session.async_payment_succeeded \
  --forward-to http://127.0.0.1:8000/api/payment/webhook
```

把监听器的签名密钥填入 `STRIPE_WEBHOOK_SECRET` 并重启后端。登录网站后走「开通 VIP」，在测试收银台用 [Stripe 测试卡](https://docs.stripe.com/testing) 验证。付款回跳不代表开通成功；应核对 Webhook 返回 `200`、订单为 `paid`，以及用户菜单显示 VIP 到期时间。

## 🔧 核心实现

### 字幕、检索与恢复

人工字幕优先于自动字幕；没有可用平台字幕时，可以走本地转录。启用索引后，问答按账号和视频检索字幕证据，检索不可用时回退到普通字幕问答。链接任务把字幕和扣额标记保存到 SQLite，已完成任务可以回放，不重复调用模型或扣额；本地上传摘要不落盘。

### 代表帧与 OCR

`FFmpeg` 从上传文件最多提取三张画面，OCR 逐帧读取可见文字，只有采样图像会送给配置好的本机 Ollama。采样不是镜头切分，可能漏掉短镜头；OCR 或模型不可用时仍保留已提取的画面。视觉结果不写入摘要任务或字幕索引。

## 📚 API 文档

后端启动后可访问 [Swagger UI](http://127.0.0.1:8000/docs)。

| 方法 + 路径 | 说明 |
| --- | --- |
| `GET /api/health` | 检查服务是否就绪 |
| `POST /api/parse` | 解析链接及可选格式 |
| `POST /api/direct-url` | 获取视频直链 |
| `POST /api/download` | 由后端处理并返回文件 |
| `POST /api/summary-task` | 生成、恢复或重试链接摘要，通过 SSE 返回 |
| `POST /api/summarize-upload` | 上传本地音视频并返回转录及笔记事件 |
| `POST /api/chat` | 返回流式问答及可用字幕来源 |
| `POST /api/video-visual` | 上传本地视频，返回代表帧、OCR 和解读 |
| `POST /api/auth/register` / `POST /api/auth/login` | 注册和登录 |
| `POST /api/payment/create-checkout` / `POST /api/payment/webhook` | 创建收银台会话及接收付款通知 |

<a id="faq"></a>

## ❓ 常见问题

**Q1：能解析视频，但没有想要的高清格式？** 画质取决于视频源。若音视频分轨，先用 `ffmpeg -version` 确认后端能找到 FFmpeg，再重新解析。

**Q2：视觉上传显示 `Not Found`？** 确认 Vite 代理指向当前后端，并重启旧进程。打开 `/docs` 核对 `POST /api/video-visual` 是否存在；接口存在但未启用时，检查 `VIDEO_VISUAL_ENABLED=1`。

**Q3：付款回跳后像是退出了登录？** `localhost` 和 `127.0.0.1` 是不同来源。让 `FRONTEND_URL` 与登录地址的协议、主机名和端口一致；若会员仍未生效，再检查 Stripe CLI 是否持续转发通知。

**Q4：数据和下载文件保存在哪里？** 账号、订单及链接摘要任务在 `backend/data/app.db`。`backend/downloads/` 是临时目录，后端正常退出时会清理，请将需保留的文件保存到其他位置。

## 🤝 贡献指南

通过 [Issues](https://github.com/josk3/ai-video-downloader/issues) 反馈问题时，请附上操作步骤、预期结果、实际结果和脱敏日志。提交修复前运行相关测试，并说明验证方式。请仅处理自己有权使用的内容。

## 🙏 文档和资源

- [需求分析](docs/需求分析.md)与[方案设计](docs/方案设计.md) - 功能边界、实现与分阶段验收
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - 解析和下载
- [FFmpeg 文档](https://ffmpeg.org/documentation.html) - 媒体处理
- [Ollama Vision](https://docs.ollama.com/capabilities/vision) - 本地视觉模型输入
- [Stripe CLI](https://docs.stripe.com/stripe-cli) - 沙盒支付和 Webhook 联调

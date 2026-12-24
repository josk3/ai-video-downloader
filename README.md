<a id="top"></a>

<h1 align="center">SaveAny</h1>

<p align="center">
  从一条链接开始，保存视频、导出字幕，或把长视频整理成可追问的笔记。
</p>

<p align="center">
  <a href="#quick-start">快速开始</a> ·
  <a href="#usage">使用示例</a> ·
  <a href="#config">可选配置</a> ·
  <a href="#development">开发与测试</a> ·
  <a href="#faq">常见问题</a> ·
  <a href="https://github.com/josk3/ai-video-downloader/issues">反馈问题</a>
</p>

## 关于项目

SaveAny 是一个可以在本地运行的视频下载与笔记工具。粘贴链接后，左侧列出视频信息、可用画质和下载选项，右侧可以查看带时间戳的字幕、阅读摘要、浏览思维导图，或围绕视频内容提问。

**只想下载视频？** 启动前后端即可，不需要 DeepSeek 或 Stripe 账号。字幕笔记与本地视频视觉分析可按需配置；会员支付不影响下载。

<a id="quick-start"></a>

## 快速开始

准备好 **Python 3.10+**、**Node.js 22.12+** 和 **npm**。建议安装 [FFmpeg](https://ffmpeg.org/download.html)，部分高清格式需要合并独立的音轨和视频轨。以下命令适用于 macOS 和 Linux。

### 1. 获取代码

```bash
git clone https://github.com/josk3/ai-video-downloader.git
cd ai-video-downloader
```

已有本地仓库时，直接进入项目根目录。接下来两个终端都从根目录开始。

### 2. 启动后端

在第一个终端中创建虚拟环境，安装依赖并启动 FastAPI：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

打开 [健康检查](http://127.0.0.1:8000/api/health)，返回 `"status": "ok"` 表示后端就绪。首次启动会自动初始化 SQLite，无需另装数据库服务。

### 3. 启动前端

保持后端运行，在第二个终端中执行：

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

打开 **[http://localhost:5173](http://localhost:5173)**，粘贴一条你有权下载的视频链接，点击「解析视频」。看到标题和可选画质后，选择一种格式下载。如果弹出 AI 总结登录提示，可以先关闭，继续下载。

<a id="usage"></a>

## 使用示例

假设你想把一场技术分享整理成笔记，可以先读摘要，再回到字幕核对细节，最后只保存需要的材料。

| 目标 | 在哪里操作 | 得到什么 |
| --- | --- | --- |
| 离线观看 | 在解析结果中选择画质和格式 | 浏览器下载的视频文件 |
| 找到某句原话 | 切换到「字幕文本」，查看时间戳 | 可导出 SRT、VTT 或 TXT |
| 快速了解内容 | 打开「总结摘要」 | 逐段显示的 Markdown 笔记，长文在面板内滚动 |
| 梳理章节关系 | 打开「思维导图」，拖动、缩放或全屏查看 | 可导出 PNG 或 SVG |
| 核对一个具体观点 | 在「AI 问答」中输入“讲者比较了哪两种方案？各自的限制是什么？” | 基于当前视频字幕生成的回答 |

链接解析使用 [yt-dlp](https://github.com/yt-dlp/yt-dlp)，另有独立的抖音分享文案解析逻辑。使用抖音时可以直接粘贴含短链接的整段分享文字，不必手动删除标题和话题标签。

> AI 分析的是字幕，不会识别画面中的图表或代码。没有可用字幕时仍可尝试下载视频，但无法生成基于字幕的摘要或回答。

<a id="config"></a>

## 可选配置

要使用账号、AI 或支付功能，请在 `backend/` 目录下参考 [.env.example](backend/.env.example) 创建 `.env`。以下命令不会覆盖已有配置：

```bash
cp -n .env.example .env
```

将需要的占位值换成实际配置，未使用的服务留空。**修改后重启后端**。密钥仅保存在后端，不要放进前端代码或提交到 Git。

| 变量 | 用途 | 如何设置 |
| --- | --- | --- |
| `JWT_SECRET` | 签发和验证登录令牌 | 使用独立随机值，可用 `openssl rand -hex 32` 生成 |
| `DEEPSEEK_API_KEY` | 摘要、思维导图和问答 | 从 [DeepSeek 控制台](https://platform.deepseek.com/api_keys) 获取 |
| `STRIPE_SECRET_KEY` | 后端创建收银台会话 | Stripe 沙盒的测试密钥 |
| `STRIPE_PRICE_ID_MONTHLY` | 指定会员商品的价格 | 同一沙盒内的**一次性**价格 ID，以 `price_` 开头 |
| `STRIPE_WEBHOOK_SECRET` | 验证 Stripe 支付通知 | 本地联调时使用当前 `stripe listen` 输出的签名密钥 |
| `FRONTEND_URL` | 支付成功或取消后的返回地址 | 默认 `http://localhost:5173`，应与浏览器访问地址一致 |

### 使用 AI 笔记

配置登录密钥和 DeepSeek 密钥后，注册并登录，选择一个带字幕的视频进行解析。免费账号每天可发起 3 次总结，按 UTC 日期重置；有效期内的 VIP 不受此次数限制。

生成笔记时，后端会把相关字幕文本发给 DeepSeek，问答还会发送你的问题。请确认内容允许交由第三方处理，API 调用可能产生费用。

### 分析本地视频

1. 确认 FFmpeg 和 ffprobe 支持 `fd` 协议，并在 `backend/.env` 设置 `VIDEO_VISUAL_ENABLED=1`。
2. 配置 OCR：macOS 可在项目根目录运行 `clang -fobjc-arc -framework Foundation -framework Vision backend/vision_ocr.m -o "$HOME/.saveany-vision-ocr"`，再设置 `VISUAL_OCR_HELPER` 为生成文件的绝对路径。也可安装 Tesseract 并设置 `VISUAL_OCR_LANG=eng`（中英文可用 `chi_sim+eng`，需安装对应语言包）。
3. 可选：启动本机 Ollama，使用已下载、支持图像的本地模型，例如 `VISUAL_MODEL=qwen3.5:4b`；建议以 `OLLAMA_NO_CLOUD=1` 启动 Ollama，禁用云功能。模型未配置时仍可查看画面和 OCR。
4. 重启后端，登录并解析一条链接，在右侧选择「视觉分析」，上传自己的 MP4、MOV 或 WebM（最多 64 MiB、10 分钟）。所选文件与链接无关，不扣摘要额度。使用自托管远程站点时，文件会上传到该站点的后端。

<details>
<summary><strong>本地测试 Stripe 会员支付</strong></summary>

当前套餐是 **9.90 元人民币购买一个月 VIP**，不会自动续费。已有会员再次付款时，从原到期日顺延一个月。

1. 在 Stripe 沙盒创建一个 **CNY 9.90、一次性付款** 的价格，填入对应的测试密钥和价格 ID。不要创建周期性订阅价格。
2. 安装 [Stripe CLI](https://docs.stripe.com/stripe-cli)，在单独的终端登录同一个沙盒，并把支付通知转发给本地后端：

   ```bash
   stripe login
   stripe listen --events checkout.session.completed,checkout.session.async_payment_succeeded \
     --forward-to http://127.0.0.1:8000/api/payment/webhook
   ```

3. 将监听器输出的签名密钥写入 `STRIPE_WEBHOOK_SECRET`。保持监听器运行，重启后端。
4. 登录网站并点击「开通 VIP」。确认收银台处于测试环境后，使用 [Stripe 测试卡](https://docs.stripe.com/testing) `4242 4242 4242 4242`、未来的有效期和任意三位 CVC 完成测试。
5. 确认 CLI 收到 `checkout.session.completed` 且回调返回 `200`，再核对订单状态为 `paid`、用户菜单显示 VIP 到期时间。

本地联调不需要公网 IP，但需要连接 Stripe。浏览器跳回网站不代表会员已开通，后端收到并验证付款通知后才会更新订单和会员权益。

</details>

<a id="development"></a>

## 开发与测试

前端使用 Vue 3、Vite 和 Tailwind CSS。开发时，Vite 将 `/api` 请求转发到 FastAPI，默认目标为 `http://localhost:8000`。后端端口不同时，可在启动前端时设置 `API_TARGET`。

### 代码导航

```text
backend/
├── main.py               # 应用入口、视频解析和下载接口
├── downloader.py         # yt-dlp 格式选择与 FFmpeg 合并
├── douyin.py             # 抖音分享文案和短链接解析
├── summarizer.py         # 字幕提取和 DeepSeek 调用
├── api_summarize.py      # 通过 SSE 推送摘要、导图和回答
├── api_auth.py           # 注册、登录和用户信息
├── api_payment.py        # Stripe Checkout 和 Webhook
└── database.py           # SQLite 用户、额度与订单
frontend/src/
├── App.vue               # 解析结果、用户状态和支付跳转
├── api/                  # HTTP 请求与事件流读取
└── components/           # 视频信息、笔记面板、账号和套餐界面
```

后端运行后，可在 [FastAPI 交互文档](http://127.0.0.1:8000/docs) 查看请求字段和响应格式。排查摘要显示问题时，可以依次查看 [后端事件发送](backend/api_summarize.py)、[前端事件读取](frontend/src/api/summarize.js) 和 [笔记面板渲染](frontend/src/components/VideoSummary.vue)。

### 运行检查

在项目根目录执行。两个 Python 脚本在依赖安装后均可离线运行：

```bash
backend/.venv/bin/python backend/test_douyin_share.py
backend/.venv/bin/python backend/test_payment.py
npm --prefix frontend run build
```

第一个脚本只检查分享文案和链接识别，不访问视频站点。第二个脚本使用临时数据库，模拟收银台和支付事件，检查下单、签名验证、会员开通及重复通知处理，不会产生真实订单。前端构建产物位于 `frontend/dist/`。

<a id="faq"></a>

## 常见问题

**为什么有些视频能解析，却没有想要的高清格式？**

可选格式取决于视频源。若视频和音频分开提供，先用 `ffmpeg -version` 确认 FFmpeg 可用，再重启后端重新解析。

**支付后回到网站，为什么看起来像是退出了登录？**

`localhost` 和 `127.0.0.1` 是不同的浏览器来源。让 `FRONTEND_URL` 与登录时使用的协议、主机名和端口保持一致，再检查 CLI 是否仍在转发通知。

**下载文件和账号数据存在哪里？**

账号及订单保存在 `backend/data/app.db`。`backend/downloads/` 是临时目录，后端正常退出时会清理其中的文件。请把需要保留的视频保存到其他位置。

## 参与贡献

欢迎通过 [Issues](https://github.com/josk3/ai-video-downloader/issues) 报告问题。请附上站点名称、操作步骤、预期结果、实际结果和脱敏后的报错。提交修复前，运行相关测试，并在提交说明中写明验证方式。

请仅处理自己拥有权利或已获授权的内容，并遵守来源平台的服务条款和当地法律法规。

<p align="right"><a href="#top">返回顶部 ↑</a></p>

# AI 儿童英语口语训练系统

基于 **Flask + Vue 3 + Vite + MySQL** 的多角色英语口语训练应用：摄像头场景/情绪/手势分析、语音转写与对话、发音评测、学习时长与档案统计、家长任务与报表。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Flask、Flask-SQLAlchemy、PyMySQL、python-dotenv |
| 前端 | Vue 3、Vue Router、Vite、Axios、Chart.js |
| 数据 | MySQL（utf8mb4） |
| AI / 语音 | DeepSeek（对话）、OpenAI 兼容 API 或本地 Whisper（转写）、可选 gTTS |
| 视觉 | OpenCV、MediaPipe（不可用时降级） |

## 功能概览

- **儿童端**：口语训练（文本/录音对话）、摄像头视觉分析、对话历史、发音练习与评分、学习心跳与每日/每周时长上限、任务查看与完成状态。
- **家长端**：子账号管理、学习档案与趋势/报表、导出、任务布置与管理、难度/时长等设置。
- **管理员**：用户维护、系统级统计与导出。
- **安全**：JWT（Bearer）、角色权限、登录失败锁定、注册/找回密码流程。

## 环境要求

- **Python** 3.10+（Windows 推荐 3.11，与 `setup_env.ps1` 默认一致）
- **Node.js** 18+（用于前端）
- **MySQL** 5.7+ / 8.x
- **ffmpeg**（推荐）：录音 `webm` 转 `wav` 可提高 Whisper 兼容性；未安装时部分环境仍可工作。
- **可选**：配置 **DEEPSEEK_API_KEY** 用于对话；配置 **OPENAI_API_KEY** 或安装 **openai-whisper** 用于语音转写。

## 快速开始

### 1. 创建数据库

```sql
CREATE DATABASE ai_english DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 后端

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

在 `backend` 目录创建 `.env`（可参考 `.env.example`），至少配置 **MySQL** 与 **DEEPSEEK_API_KEY**。

**Windows 推荐（虚拟环境 + 依赖校验 + 端口与前端代理一致）：**

```powershell
cd backend
.\setup_env.ps1
.\run_backend.ps1
```

脚本会在 **http://127.0.0.1:5001** 启动后端。

**直接运行 `app.py`（默认端口 5000）：**

```bash
python app.py
```

若使用 **5000** 端口，请将 `frontend/vite.config.js` 里 `proxy.target` 改为 `http://127.0.0.1:5000`，或在前端设置 `VITE_API_BASE`（见下文）。

健康检查：`GET http://127.0.0.1:5001/api/health`（端口以后端实际为准）。

### 3. 前端

```bash
cd frontend
npm install
npm run dev
```

开发服务默认 **http://127.0.0.1:5173**，通过 Vite 将 `/api` 代理到 **http://127.0.0.1:5001**。

生产构建：

```bash
npm run build
```

构建产物在 `frontend/dist`。生产环境请求默认指向 `http://127.0.0.1:5001/api`；若后端地址不同，请在构建前设置环境变量 `VITE_API_BASE`（例如 `https://your-domain.com/api`），参见 `frontend/.env.example`。

## 端口说明

| 方式 | 后端端口 | 说明 |
|------|-----------|------|
| `run_backend.ps1` | **5001** | 与当前 `vite.config.js` 代理一致，推荐本地联调 |
| `python app.py` | **5000** | 需改代理或配置 `VITE_API_BASE` |

## 环境变量（后端）

在 `backend/.env` 中配置

| 变量 | 说明 |
|------|------|
| `SECRET_KEY` | Flask 会话/签名密钥 |
| `MYSQL_*` | 数据库连接 |
| `DEEPSEEK_API_KEY` | 对话生成（主流程建议配置） |
| `DEEPSEEK_API_BASE` / `DEEPSEEK_MODEL` | DeepSeek 接口与模型名 |
| `OPENAI_API_KEY` | 可选：Whisper API 等 |
| `WHISPER_MODEL` | 本地 Whisper 模型：`tiny` / `base` / `small` 等 |
| `INIT_ADMIN_*` / `INIT_USER_PASSWORD` | 首次启动默认管理员与家长/儿童初始密码策略相关 |
| `BAIDU_API_KEY` / `BAIDU_SECRET_KEY` | 可选：百度云通用物体识别（仅用于场景），见「视觉与场景」 |
| `BAIDU_SCENE_ENABLED` | 默认开启；设为 `0` / `false` / `off` 时场景仅用本地颜色启发式 |

## 目录结构

```text
backend/
  app.py              # 应用入口与建表、默认管理员
  auth.py             # 密码哈希、JWT
  config.py           # 从环境变量读取配置
  extensions.py       # db 等扩展
  models.py           # ORM 模型
  routes.py           # REST API 蓝图
  services/           # 对话、视觉、发音、学习档案、报表等
  setup_env.ps1       # Windows：创建 venv 并安装依赖
  run_backend.ps1     # Windows：在 5001 端口启动
frontend/
  src/
    api.js            # Axios 封装与接口函数
    views/            # 页面
    components/
    composables/
    router/
    utils/
  vite.config.js      # 开发代理 /api → 5001
```

## API 说明

- 所有业务接口前缀为 **`/api`**，需在请求头携带登录后的 **`Authorization: Bearer <token>`**（公开注册/登录等接口除外）。
- 示例：`POST /api/interaction` 提交 JSON，字段包含 `user_text`、`scene_hint`、`emotion_hint`、`gesture_hint`；儿童账号可传 `session_id` / `new_session` 等以维护对话会话。

主要模块：

- **认证**：`/api/auth/*`、`/api/me`
- **家长**：`/api/parent/children`、`/api/parent/tasks`、子账号学习统计与导出等
- **儿童**：`/api/child/learning-profile`、`/api/child/dialogue-sessions`、`/api/interaction`、`/api/interaction/audio`、`/api/child/pronunciation/evaluate`、`/api/child/tasks`、学习心跳与时长上限等
- **视觉**：`POST /api/vision/analyze`
- **管理员**：`/api/admin/users`、`/api/admin/system-stats`、导出等

调试接口（视环境开启）：`/api/debug/deepseek`、`/api/debug/chat-test` 等。

## 默认管理员

首次启动会根据配置创建或更新默认管理员账号，可在 `.env` 中修改：

- `INIT_ADMIN_USERNAME`（默认 `admin`）
- `INIT_ADMIN_PASSWORD`（默认 `admin123`）
- `INIT_USER_PASSWORD`：用于业务中与「初始密码」相关的约定（默认 `123`）

生产环境请务必修改默认密码与 `SECRET_KEY`。

## 视觉与场景（百度云）

儿童端 `POST /api/vision/analyze`：

- **场景**：在配置 `BAIDU_API_KEY` 与 `BAIDU_SECRET_KEY` 且未关闭 `BAIDU_SCENE_ENABLED` 时，未指定有效 `manual_scene` 则调用**通用物体识别-高级版**（`advanced_general`），将 `keyword` / `root` 等映射为 `kitchen`、`supermarket`、`zoo`；失败或未配置时回退 OpenCV 颜色启发式。
- **手势**、**情绪**：始终由本地 **MediaPipe**（优先）与 **OpenCV**（降级）处理，不调用百度云。

## 语音识别与发音评测

- 转写优先级可参考 `pronunciation_service` / 路由中 `interaction` 相关实现：优先 OpenAI Whisper API（若配置），否则可回退本地 Whisper。
- 发音评测结合转写文本与期望句子比对得分，并给出弱词提示。
- **MediaPipe** 若在本机安装失败，视觉模块可降级，不影响整体启动。

## 常见问题

- **前端报网络错误**：确认后端已启动且端口与 Vite 代理或 `VITE_API_BASE` 一致；开发时请使用 `npm run dev`，不要直接打开 `dist` 除非已配置生产 API 地址。
- **对话无回复**：检查 `DEEPSEEK_API_KEY` 是否有效、网络是否可达 `DEEPSEEK_API_BASE`。
- **录音识别差**：安装 **ffmpeg** 并检查麦克风权限；可适当提高环境音量或缩短背景噪声。

## 后续可扩展方向

1. 将场景识别替换为更强的视觉分类模型（如 CLIP + 自定义标签）。
2. 情绪/手势接入更专业的人脸与姿态估计服务。
3. 发音评测接入音素级对齐或第三方评测 API，丰富成长曲线与报表维度。

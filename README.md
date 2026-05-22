# Music Agent

`Music Agent` 是一个基于 FastAPI 的音乐创作服务，用来把一句模糊的歌曲想法逐步转成：

- 结构化的创作需求
- 可编辑的歌词草稿
- 可用于音乐生成的编曲提示
- 可导出的参考乐谱
- 面向 Suno 兼容服务的渲染任务

这个项目现在已经不只是一个简单的 `compose` 接口封装，而是一套偏“计划模式”的音乐生成工作流，重点是先确认需求，再决定是否消耗渲染额度。

## 项目特点

当前版本支持这些核心能力：

- 先规划、后生成的低成本工作流
- 先出歌词、后生成曲目的两阶段流程
- 项目级修订、续写、局部编辑
- 参考乐谱导出为 MusicXML
- Suno 状态查询临时失败时的温和降级
- 浏览器端逐题确认的计划式交互界面

## 整体设计

系统大致分成两层能力：

### 1. LLM 层

负责“理解和规划”：

- 理解用户的自然语言创意
- 生成结构化 `SongSpec`
- 生成多版歌词候选
- 生成编曲方案 `ArrangementPlan`
- 生成参考乐谱 `ScoreDraft`
- 根据反馈修订现有项目

### 2. 音乐生成层

负责“出音频”：

- 把歌词和编曲提示送给 Suno 兼容服务
- 查询渲染状态
- 延长已生成曲目
- 返回音频下载信息

最外层由 FastAPI 暴露 API，并提供一个轻量的浏览器界面做规划、确认和生成。

## 主要工作流

### 1. 计划优先模式

这是当前最推荐的使用方式。

流程如下：

1. 用户先输入一个模糊想法
2. 调用 `POST /v1/plan`
3. 系统返回创作摘要和结构化问题
4. 用户在前端逐题确认风格、语言、人声、情绪等信息
5. 用户补充最终要求
6. 确认之后才调用 `POST /v1/compose`

这样做的好处是：大部分试错都发生在调用 Suno 之前，更节省成本。

### 2. 先歌词、后出歌

如果你不想一开始就生成音频，可以先只做歌词和编曲规划：

1. 以 `lyrics_only` 模式创建项目
2. 审阅歌词和编曲方向
3. 后续再调用 `POST /v1/projects/{project_id}/render`
4. 基于已有项目正式生成 `full_song` 或 `instrumental`

### 3. 项目修订与继续创作

项目创建后，还可以继续：

- 修订歌词、编曲和整体方向
- 从指定时间点续写歌曲
- 导出歌词 `.txt`
- 导出参考乐谱 `.musicxml`

## 当前功能

- `plan` 阶段：生成需求确认问题
- 结构化歌曲规格生成
- 多候选歌词生成
- 编曲提示生成
- 参考乐谱生成
- MusicXML 导出
- 先歌词后渲染的二次生成入口
- 项目修订和历史记录
- 曲目续写
- mock provider 本地演示模式
- 浏览器端计划式交互界面
- Suno 查询失败时返回可恢复的 `PENDING`

## 快速开始

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. 安装依赖

```powershell
python -m pip install -e .[dev]
```

### 3. 配置环境变量

```powershell
Copy-Item .env.example .env
```

然后根据你的实际情况编辑 `.env`。

### 4. 启动服务

```powershell
music-agent serve --reload
```

启动后可以访问：

- 前端界面：[http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- API 文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 健康检查：[http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

## 环境变量说明

`.env.example` 如下：

```env
MUSIC_AGENT_USE_MOCKS=true
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.1
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_STYLE=auto
SUNO_API_KEY=
SUNO_BASE_URL=https://www.suno-api.io
SUNO_MODEL=suno-v5-5
SUNO_CALLBACK_URL=
SUNO_POLL_INTERVAL_SECONDS=5
SUNO_MAX_WAIT_SECONDS=180
```

说明：

- `MUSIC_AGENT_USE_MOCKS=true` 时，系统会使用 mock LLM 和 mock music provider
- 如果没有配置 OpenAI 或 Suno 的 key，对应 provider 会回退到 mock 模式
- `OPENAI_BASE_URL` 可以指向 OpenAI 兼容代理服务

## Provider 行为说明

### LLM Provider

默认真实实现会调用 OpenAI 兼容接口，并要求模型输出结构化 JSON。

它负责：

- 计划问题生成
- 歌曲规格生成
- 歌词生成
- 编曲生成
- 乐谱生成
- 修订流程

### Suno Provider

当前默认对接的是：

- `https://www.suno-api.io`

它负责：

- 创建完整歌曲或纯伴奏渲染任务
- 查询渲染状态
- 对已有曲目做延长生成

如果上游状态查询接口临时不可用，项目现在不会再直接报 500 崩掉，而是返回一个可恢复的 `PENDING` 状态。这个细节很重要，因为现实里很可能已经消耗了额度，只是状态暂时查不到。

## API 接口

### 规划与生成

- `GET /health`
- `POST /v1/plan`
- `POST /v1/compose`

### 项目生命周期

- `GET /v1/projects/{project_id}`
- `POST /v1/projects/{project_id}/render`
- `POST /v1/projects/{project_id}/revise`
- `POST /v1/projects/{project_id}/replace-section`
- `POST /v1/projects/{project_id}/extend`

### 渲染状态与音频

- `GET /v1/renders/{task_id}`
- `GET /v1/renders/{task_id}/artifacts/{audio_id}/download`

### 导出接口

- `GET /v1/projects/{project_id}/lyrics.txt`
- `GET /v1/projects/{project_id}/score.musicxml`

## 示例请求

### 1. 请求规划选项

```bash
curl -X POST http://127.0.0.1:8000/v1/plan \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "我想先确认需求，再做一首带希望感的中文流行歌，女声，钢琴为主。",
    "language_hint": "zh-CN",
    "references": ["Mandopop", "cinematic piano pop"]
  }'
```

### 2. 直接生成项目

```bash
curl -X POST http://127.0.0.1:8000/v1/compose \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "做一首失恋但有希望感的中文流行歌，女声，钢琴加鼓点，副歌要抓耳。",
    "mode": "full_song",
    "language": "zh-CN",
    "render": true,
    "wait_for_render": false
  }'
```

### 3. 先生成歌词，后续再渲染

```bash
curl -X POST http://127.0.0.1:8000/v1/compose \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "先给我一版中文歌词，确认后再出歌。",
    "mode": "lyrics_only",
    "render": false
  }'
```

之后再调用：

```bash
curl -X POST http://127.0.0.1:8000/v1/projects/<project_id>/render \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "full_song",
    "wait_for_render": false
  }'
```

## 目录结构

- `src/music_agent/agent.py`
  - 核心编排逻辑
- `src/music_agent/api.py`
  - FastAPI 接口定义
- `src/music_agent/models.py`
  - 请求、响应和内部数据模型
- `src/music_agent/prompts.py`
  - 计划、歌词、编曲、修订、乐谱等系统提示词
- `src/music_agent/providers/`
  - provider 抽象与具体实现
- `src/music_agent/score_export.py`
  - MusicXML 导出逻辑
- `src/music_agent/store.py`
  - 内存版项目存储
- `src/music_agent/web/`
  - 浏览器端界面
- `tests/`
  - 自动化测试

## 测试是否保留

保留。

这些测试现在仍然有价值，不是无用文件。它们覆盖了：

- 计划模式接口
- `compose` 和 `revise`
- 先歌词后渲染流程
- MusicXML 导出
- 音频下载接口
- OpenAI provider 回退逻辑
- Suno 状态查询临时失败时的降级行为

运行方式：

```powershell
pytest
```

## 当前限制

- 项目状态目前保存在内存中，服务重启后会丢失
- `replace-section` 在 mock provider 中可演示，但 `suno-api.io` 当前没有公开等价接口
- 渲染状态最终还是依赖上游 provider 恢复可用
- 导出的 MusicXML 是参考乐谱，不是对真实音频的精确扒谱

## 后续建议

- 把内存存储替换成 Redis 或数据库
- 保存完整 render history，而不只是 `latest_render`
- 增加认证与多用户项目持久化
- 缓存最近一次成功查询到的 render 状态，进一步降低上游抖动影响
- 继续优化前端计划模式的动效和编辑体验

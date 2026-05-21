# Music Agent MVP

这是一个轻量级的音乐创作 Agent MVP，目标是把用户的一句话想法逐步转成：

- 结构化的歌曲意图
- 可编辑的歌词草稿
- 可直接用于生成的编曲方案
- 伴奏成品
- 带人声的完整歌曲
- 基于反馈的迭代修改结果

当前实现遵循你前面确定的方案：

- `LLM` 负责理解意图、写歌词、规划编曲、处理修改意见
- `www.suno-api.io` 负责生成伴奏和完整歌曲
- `FastAPI` 负责对外提供编排服务与演示接口

## 已实现能力

- `intent_parser`：把用户的自然语言想法转换为结构化 `SongSpec`
- `lyric_writer`：生成多版歌词候选，并带有清晰段落标签
- `arrangement_planner`：把歌曲规格和歌词转成可渲染的编曲方案
- `render_track`：支持 `instrumental` 和 `full_song`
- `revision_agent`：根据用户反馈迭代修改规格、歌词和编曲
- `project_store`：使用内存保存项目状态，便于多轮编辑
- `mock providers`：在没有配置真实 API key 时也能本地演示完整流程
- `replace-section`：支持局部替换歌曲片段
- `extend`：支持从指定时间点继续延长生成内容

## 快速开始

1. 创建虚拟环境
2. 安装依赖
3. 复制 `.env.example` 为 `.env`
4. 如果你要联调真实服务，填写 OpenAI 和 `www.suno-api.io` 的密钥
5. 启动 API 服务

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
Copy-Item .env.example .env
music-agent serve --reload
```

启动后可以访问接口文档：
[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

图形化界面入口：
[http://127.0.0.1:8000/](http://127.0.0.1:8000/)

## Provider 行为说明

当满足以下任一条件时，服务会自动进入 mock 模式：

- `MUSIC_AGENT_USE_MOCKS=true`
- 没有配置 OpenAI API key
- 没有配置 Suno API key

在 mock 模式下，系统会返回稳定、可预测的示例结果，方便你先验证整条业务链路。

当关闭 mock 且已正确配置密钥后：

- 文本生成部分会调用 OpenAI 兼容的 `Responses API`
- 音乐生成部分会调用 `www.suno-api.io` 的创建、查询和扩展接口

## 示例请求

```bash
curl -X POST http://127.0.0.1:8000/v1/compose \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "我想要一首失恋但带希望感的中文流行歌，女声，钢琴加鼓点，副歌要很抓耳。",
    "mode": "full_song",
    "language": "zh-CN",
    "render": true,
    "wait_for_render": false
  }'
```

## 主要接口

- `GET /health`
- `POST /v1/compose`
- `GET /v1/projects/{project_id}`
- `POST /v1/projects/{project_id}/revise`
- `POST /v1/projects/{project_id}/replace-section`
- `POST /v1/projects/{project_id}/extend`
- `GET /v1/renders/{task_id}`

## 项目结构说明

- `src/music_agent/agent.py`：主编排逻辑，负责串联意图解析、歌词生成、编曲、渲染和修订
- `src/music_agent/api.py`：FastAPI 接口定义
- `src/music_agent/models.py`：核心数据模型与请求响应结构
- `src/music_agent/providers/`：LLM 和音乐生成 Provider 封装
- `src/music_agent/store.py`：内存版项目存储
- `tests/`：基础单元测试与 API 测试

## 当前限制与注意事项

- 当前默认对接的是 `https://www.suno-api.io`
- 该上游采用轮询查询模式，当前实现不依赖 `SUNO_CALLBACK_URL`
- 目前项目状态保存在内存中，服务重启后数据不会保留
- 当前 revision 流程偏保守，会尽量保留原始创意，只针对用户反馈做局部调整
- `replace-section` 接口在 mock 模式下可演示，但 `www.suno-api.io` 当前公开文档里没有等价的“局部替换片段”接口；真实上游下建议使用 `extend` 或重新 `revise + compose`
- 如果后面要走生产环境，建议把内存存储替换为 Redis 或数据库

## 建议的下一步

- 增加一个简单前端页面，便于直接输入创意并试听结果
- 补充真实 Suno 回调处理逻辑
- 增加用户登录、项目持久化和历史版本管理
- 后续如果要做语音共创，可以再接入实时音频会话层

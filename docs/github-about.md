# GitHub 仓库展示文案（V2）

## 仓库名称建议

`virtual-teacher`

## About / Description

可配置角色与独立知识库的通用虚拟人 Agent 平台，支持 RAG/联网路由、本地 ASR、Qwen TTS 与 FLOAT 说话视频生成。

## Topics

`virtual-avatar` `ai-agent` `langgraph` `rag` `qwen` `tts` `asr` `talking-head` `fastapi` `react` `multimodal` `education`

## V2.0.0 Release 标题

`V2.0.0 · 通用虚拟人 Agent 平台`

## V2.0.0 Release 说明

- 从单一虚拟教师扩展为可创建角色的通用虚拟人平台，保留原课程、问答和互动练习能力。
- 每个场景自动维护独立知识库，多份 PDF 统一进入 BM25 + BGE + RRF 检索，场景之间不混用资料。
- Agent 根据问题选择直接回答、场景 RAG、官网检索或融合路线；内置教师、健康教育护士和招生宣传示例。
- 新增按需生成与自动视频两档。用户可以选择历史 AI 回复的局部文字生成，也可以直接输入指定台词。
- Qwen TTS 与独立 FLOAT Worker 支持长文本分段、排队、预加载、媒体缓存和完整 MP4 导出。
- 支持本地/远程 GPU Worker、本地 SenseVoice ASR、历史会话和可审核 PDF 课程生成。

V1 保留在 `virtual-teacher-v1-before-platform-20261128` 标签。V2 定位为本地可信用户的研究演示，不是公网多租户服务，也不提供医疗诊断或录取承诺。

源码不包含第三方模型、私人教材、API Key、历史对话或视频缓存。真实设备性能与云服务延迟会影响体验；接入 FLOAT 时需遵守上游非商业等限制。

仓库首页使用最新平台截图。后续可在 Release 附一段短演示视频，但不要上传个人账户、教材正文或真实 SSH 配置截图。

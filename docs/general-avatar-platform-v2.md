# 通用虚拟人 Agent 平台 V2

## 目标

在保留原虚拟教师全部功能的基础上，把固定的“教师”拆成三个可组合维度：

1. 场景角色：名称、形象、职责、安全边界、默认问候语和语音风格。
2. 场景知识库：每个场景拥有一个可为空的逻辑总库，多份 PDF 分别建立 BM25 + BGE + RRF 索引，查询时统一召回。
3. 平台 Agent：RAG 与联网检索不属于某个特定角色；所有场景均可使用，场景只决定资料范围、联网域名与回答边界。

一次聊天请求使用 `persona_id + enable_web_search` 选择场景与联网授权，后端自动读取该场景绑定的全部知识资料。固定课程仍只属于教师示例，避免旧状态机被其他场景误用。

## 内置场景

| 场景 | 角色 | 知识来源 | 联网规则 |
|---|---|---|---|
| 学习与课程讲授 | 林老师 | 场景 PDF、固定课程 | 默认关闭，可开启 |
| 糖尿病健康教育 | 安宁护士 | 场景健康资料（可为空） | 默认关闭，可开启；不得诊断、开药或调药 |
| 江南大学本科招生 | 江南小助理 | 学校官网 | 默认开启，仅限 `admission.jiangnan.edu.cn` |

护士演示材料位于 `demo-materials/糖尿病健康教育演示资料.pdf`。在护士场景中上传并建立索引后，资料会自动加入护士场景知识库。未上传资料时仍允许一般问答，但系统提示词继续限制诊断、处方与调药建议。

## 新增场景范式

1. 点击“新增应用场景”，上传 PNG/JPG/WebP 人物形象。
2. 填写名称、应用场景、角色与安全指令、欢迎语和语音风格。
3. 可选填写允许联网的域名；留空时可检索公开网页，也可以关闭联网授权。
4. 创建时可以不上传资料。进入新场景后上传 PDF 并建立索引，资料自动加入该场景总知识库。
5. 多份资料统一检索；在知识库管理区可将单份资料从当前场景移除。

场景创建后有两种内容入口：“智能对话”由 Agent、知识库和联网能力生成回答；“台词创作”完全使用用户输入的文字，不调用文本大模型，直接进入 TTS 与 FLOAT。智能对话提供“按需生成”和“自动视频”两档：前者先显示文字，可选择任意 AI 回复的整条或局部内容生成；后者为每次回复生成视频。FLOAT 离线时按需模式自然作为纯文本模式使用。两种内容入口共用人物形象、音色、分段队列、播放和视频导出能力。多段视频由本机 FFmpeg 合并为一个可下载的 MP4。

智能对话视频按会话和回复持久化到本机，历史窗口恢复后会先检查人物、文本、音色、语速及 FLOAT 配置完全一致的已有结果，命中时不再调用 TTS/FLOAT。删除历史窗口会级联删除该窗口的媒体目录。固定课程继续使用独立的确定性课程缓存，固定课程回复优先读取该缓存，且课程缓存不会随历史窗口删除。

## 旧版恢复

本次升级前的源代码状态：

- Git 标签：`virtual-teacher-v1-before-platform-20261128`
- Git 备份分支：`backup/virtual-teacher-v1-20261128`
- 本地运行数据备份：`G:\Hallo\virtual-teacher-backups\v1-before-general-platform-20261128-155422`

仅查看旧版：

```powershell
git -c safe.directory=G:/Hallo/virtual-teacher switch backup/virtual-teacher-v1-20261128
```

回到 V2 开发分支：

```powershell
git -c safe.directory=G:/Hallo/virtual-teacher switch feature/general-avatar-platform
```

不要用 `git reset --hard` 覆盖当前工作。若要完整恢复旧运行数据，先停止服务，再把备份目录中的 `.env`、`local.settings.bat`、`data` 和 `assets-private` 复制回项目；恢复前应再备份当前 V2 数据。

## 联网模型

普通问答继续使用 `VT_QWEN_MODEL`。工具路线判断默认使用 `VT_QWEN_ROUTER_MODEL=qwen-flash`；寒暄、明确资料问题和时效问题先由规则处理，冲突或无法判断时才调用轻量模型。场景存在知识资料时，普通专业问题优先走本场景 RAG。页面开关表示“允许 Agent 联网”，并不代表每轮强制搜索；配置了域名的场景只检索相应站点。

## 分角色语音

同一个TTS适配器按请求切换系统音色和自然语言表达指令：教师默认 `xieshurou_v3.1`，护士默认 `wenhuaiqing_v3.1`，招生讲解员默认 `yuxiaoyun_v3.1`。可分别通过 `VT_QWEN_TTS_VOICE`、`VT_QWEN_TTS_NURSE_VOICE` 和 `VT_QWEN_TTS_JIANGNAN_VOICE` 覆盖；护士语速略慢，招生讲解员略快。

## 当前边界

- 内置三个角色模板；自定义场景配置与人物形象保存在本机 `data/personas`，不会进入源码仓库。
- 非教师角色尚未配专属待机循环视频，没有视频时页面使用该角色静态图；说话视频由 FLOAT 按角色参考图生成。
- 医疗场景只用于健康教育演示，不属于互联网医疗或诊疗系统。
- 联网结果具有时效性，招生结论必须以学校当年正式招生章程为准。

## 远程 FLOAT Worker 升级

V2 的远程传输会先按内容指纹上传并缓存角色参考图，再提交音频；旧 Worker 只接收音频，
会错误地继续使用服务器默认教师图。因此远程 4090 也需要同步本版本 Worker：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\maintenance\build_remote_worker_bundle.ps1
```

把新生成的 `deploy/dist/remote_float_worker-*` 内容覆盖到服务器
`/workspace/virtual-teacher-worker`（保留服务器自己的 `worker.env`），然后执行
`bash stop_worker.sh` 和 `bash start_worker.sh`。本地共享路径模式无需此升级。

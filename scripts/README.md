# 启动脚本导航

日常使用只需要进入对应模式目录，按文件名前的编号依次执行。

| 模式 | 目录 | 用途 |
| --- | --- | --- |
| 无 FLOAT | `no_float` | 只启动平台网页；按需模式自动作为纯文本对话，课程、PDF、RAG、联网与ASR可用。 |
| 本地 FLOAT | `local_float` | 在本机启动 FLOAT Worker，再启动网页；可使用按需生成或自动视频。 |
| 远程 FLOAT | `remote_float` | 连接远程 GPU Worker并建立SSH隧道，再启动网页；可使用按需生成或自动视频。 |
| 维护工具 | `maintenance` | 部署、诊断、PDF拆分、素材生成和发布检查；不是日常启动步骤。 |

为了兼容之前使用过的命令，根目录暂时保留
`start_remote_float_session.ps1`，它会转发到远程FLOAT组的新入口。

所有命令都应从项目根目录执行。网页端口可以作为最后一个参数传入，默认是 `8000`，
例如：`scripts\no_float\01_start_web.bat 8001`。

## 三种入口

### 1. 无 FLOAT（不占显存）

只需运行：

```bat
scripts\no_float\01_start_web.bat
```

打开 `http://127.0.0.1:8000/`。页面显示 FLOAT 离线，自动使用纯文本对话；AI 回复旁的视频按钮不可用。

### 2. 本地 FLOAT

依次运行，并保持两个窗口开启：

```bat
scripts\local_float\01_start_worker.bat
scripts\local_float\02_start_web.bat
```

Worker 默认使用 `8011`，网页默认使用 `8000`。网页可选择“按需生成”或“自动视频”。

### 3. 远程 FLOAT

先在 PowerShell 中启动远程 Worker 与 SSH 隧道：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\remote_float\01_start_session.ps1 `
  -SshHost <服务器地址> `
  -SshPort <SSH端口> `
  -SshUser <用户名>
```

保持该窗口开启，确认 `http://127.0.0.1:18011/health` 返回 `ready`，再运行：

```bat
scripts\remote_float\02_start_web.bat
```

不用远程 GPU 时用相同连接参数停止 Worker，释放服务器显存：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\remote_float\03_stop_worker.ps1 `
  -SshHost <服务器地址> `
  -SshPort <SSH端口> `
  -SshUser <用户名>
```

如果曾经用 `8001` 或其他端口启动过旧页面，请以当前脚本窗口打印的地址为准。更新前端后应先关闭旧 Web 窗口并重新启动；浏览器仍显示旧布局时使用 `Ctrl+F5` 强制刷新。

# 龙眸 · DragonEye Lite

在 Mac 上剪一段视频、拆出音轨，或让 AI 按时间顺序读懂一段录屏。龙眸把这些操作放在同一个本地工具里，提供 SwiftUI 界面、命令行和 MCP 三个入口。

**macOS 15+ · Apple 芯片预编译版 · MIT**

[下载 0.8.1 预览版](https://github.com/1120wu/DragonEye-Lite/releases/tag/v0.8.1) · [从源码构建](#从源码构建) · [反馈问题](https://github.com/1120wu/DragonEye-Lite/issues)

> 首个公开预览版已编译，尚未完成功能测试或 Apple 公证。约 1.2 MB 是应用压缩包大小，Python、FFmpeg 等依赖需要另行安装。

## 可以用它做什么

| 场景 | 操作 |
| --- | --- |
| 分享一段录屏 | 裁剪、拼接、压缩、转换格式、烧录字幕 |
| 整理素材 | 批量处理、拆分音画、提取音频、配对可独立读取的本地缓存 |
| 看教程或榜单 | 预览图按时间分页，遇到小字可从本地原片回抓单帧，按 OCR 文字变化归并画面 |
| 整理访谈 | 可选安装本地语音模型，生成带时间戳的文字与字幕 |
| 把视频交给 AI | 通过 MCP 读取画面和语音，按时间回看，分析结束后清理临时文件 |

### 一段竖屏教程的阅读流程

1. 将有权处理的视频放到 `~/Movies/DragonEye Lite/inbox`，或导入授权链接。读小字时可用 `quality=readable`，优先选择短边至少 480 像素的最小档。
2. 日常观看按每秒一帧采样并补充切镜，再去除相似画面。需要检查快速动作时，可改用每秒三帧的精细模式。
3. 文字模式复用采样时间，从下载的原片读取原尺寸图像。遇到疑点可以回看指定秒数。识别结果可能有误，重要数字建议核对原图。

## 安装

1. 准备 [Homebrew](https://brew.sh)。解压后保留同目录的脚本与 share-requirements.txt。
2. 在该文件夹打开终端，运行 `bash Setup.command`。脚本会联网，按需安装 Homebrew 的 Python 3.13 和 FFmpeg，在独立 Python 环境安装 yt-dlp。第三方组件会额外占用磁盘。FFmpeg 需要支持 libx264、AAC、libmp3lame 和 mpdecimate。
3. 打开 DragonEye Lite.app，也可以移至「应用程序」。应用采用本地临时签名，未经 Apple 公证，系统可能阻止启动。只运行你信任的构建，亦可自行从源码编译。
4. 可选运行 `bash SetupSpeech.command`，联网安装 pywhispercpp、Whisper Base 和 Silero VAD，两个模型合计约 142 MiB。未安装时可使用普通媒体处理，MCP 看视频建议传 speech=false。

## 从源码构建

安装 Xcode 命令行工具后，在源码根目录运行 `bash Build.command`。脚本使用 Swift 编译本机架构的应用，输出到 dist。重复构建前移走旧产物。构建无需下载模型，运行前按上述步骤配置依赖。编译所需源码、图标生成器、安装脚本均已包含。

## 使用

- 拖入视频，选择裁剪、拼接、音画分离、压缩、格式转换、字幕烧录或抽帧。分享导入支持授权的 B 站公开单视频和 HTTPS 媒体直链，仅处理有权使用的素材。链接解析和下载需要联网，不尝试绕过登录、付费或加密。
- 数据位于 ~/Movies/DragonEye Lite，inbox 保存主动下载，out 保存导出结果。侧栏「AI 缓存管理」可清理临时观看文件。独立依赖与模型位于 ~/Library/Application Support/DragonEye Lite。与完整版分开存储。
- CLI 示例为 `"$HOME/Library/Application Support/DragonEye Lite/venv/bin/python" -B "dist/DragonEye Lite.app/Contents/Resources/eye.py" info "/完整路径/视频.mp4"`。预编译版按实际位置修改应用路径。
- MCP 客户端可将以下示例中的路径替换为脚本绝对路径。脚本保持在可信目录内。服务只在客户端启动时运行，不自动注册或上传视频。

```json
{"mcpServers":{"dragon-eye-lite":{"command":"/bin/bash","args":["/绝对路径/DragonEye-MCP.command"]}}}
```

本地视频放入 inbox。dragon_watch 默认每秒一帧并补切镜，dragon_read 分页查看。仅看链接时 dragon_import 传 temporary=true。读字可传 quality=readable，使用 dragon_media 的 analyze 和 analysis_mode=ui 按原片分辨率识别。dragon_frame 可回抓单帧。分析结束后调用 dragon_finish 清理临时片源，24 小时未使用的缓存会在下次调用时清理。连接外部 AI 时，工具返回的画面、识别文字及路径可能发送给该客户端或其模型服务。只连接可信客户端。

## 第三方组件

MIT 许可适用于龙眸项目源码。Python、FFmpeg、yt-dlp、pywhispercpp、Whisper 和 Silero 由用户按需另行获取，各自适用其上游许可。包内不含这些运行库或模型，也不含账号配置、API 密钥和示例媒体。

## 反馈与贡献

欢迎提交 Issue 或 Pull Request。请注明 macOS 版本、芯片、操作步骤和实际结果。提交日志前请删除私人路径、带令牌的链接和个人媒体信息。

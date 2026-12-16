# Vantage的视频剪辑Skill

把一条横版或竖版口播原片交给 Agent。它先听懂每句话，再决定哪里保留真人、哪里需要实拍、哪里值得做一段新画面，最后把镜头、口播、音乐与音效剪在同一条时间线上。

例如，讲「周报做得越来越漂亮，业务却没动」时，可以让文件一张张堆满桌面，屏幕上的业务曲线始终不变。纸声跟着文件落下，在反问前停住。

## 能做什么

- **主动找图、找视频**：查本地素材和公开来源，检查动作、构图、时长及许可，把采用的片段、出处和时间码留在工程里。
- **按文案创作补镜**：需要特定场景时直接生成图片或视频；没有视频模型时，用 Remotion 制作有前后变化的原创动画。保留真人融合、人物后大字、数据图解和录屏演示，不加抬头小标签。
- **按原声设计声音**：把音效的起音或峰值对到画面动作，带口播对听不同音乐编排，分别导出人声、音效与配乐。
- **从开头到整片**：先在主时间线上制作约 30 秒的有声开头，检查后继续完成整片。已有字幕保留，没有字幕时制作中英双语字幕。交付 MP4、无配乐版、独立封面、剪辑脚本、分镜、素材来源表和 Remotion 源工程。

## 安装或更新

把仓库放入支持运行代码的 Agent 的技能目录，目录名为 `vantage-video-editing`。以 Codex 为例，首次安装：

```bash
git clone https://github.com/Aiysae/vantage-video-editing.git ~/.codex/skills/vantage-video-editing
```

已经用上面命令安装的用户，可在确认没有未提交的本地改动后更新：

```bash
git -C ~/.codex/skills/vantage-video-editing pull --ff-only
```

## 怎么用

把视频交给 Agent，指定 `$vantage-video-editing`，例如：

> 完整剪辑这条横版口播，保留我的原声和重要停顿。需要解释的地方主动找实拍或创作场景，音效跟着动作走。给我带配乐和无配乐两个版本，以及可编辑工程。

需要盲剪时，可追加「只从原片开始，不看旧成片、旧转写或分镜。新版导出锁定后才做对比」。只想先看脚本或开头时也可以直接说明。

## 运行环境

- 主引擎为 [Remotion](references/remotion-workflow.md)（React / TypeScript）。准备 Node.js 和 npm、Python 3.10+、zsh、FFmpeg 和 ffprobe。模板锁定 Remotion 4.0.519、React 18.3.1；在新建的项目内安装依赖。旧版 HyperFrames 工具只用于维护已有工程。
- Python 辅助工具按需使用 `numpy`、`soundfile`、`Pillow`、`PyYAML`；网页录屏与旧工程字号检查使用 `puppeteer-core`。Swift 人物分割与桌面录制脚本面向 macOS，其他系统可提供透明人物层和录屏。
- 网络检索需要联网；AI 图片、视频生成依赖当前 Agent 可调用的工具，仓库不提供模型或 API 密钥。可指定仅用本地素材。背景音乐由项目提供或按需选取，[选曲记录](sound/bgm/LICENSES.md)不含音乐原件。剪映导出或云空间交付按需使用本机对应能力。
- 可选接入 [Shotcraft 镜头库](references/shotcraft-integration.md)，扩展 124 张镜头配方卡、150 个动效样式。无需安装扩展即可使用基础分镜、取材和混音流程。

## 制作入口

从 [SKILL.md](SKILL.md) 开始，按任务读取 [分镜模板](references/script-template.md)、[主动取材与创作](references/visual-production.md)、[声音对听](references/cut-room.md)、[混音与母带](sound/mix-spec.md) 和 [交付说明](references/delivery.md)。初始化脚本生成工程骨架，具体分镜与镜头由 Agent 结合本片创作。

由 Vantage万极开源。代码与原创文档采用 [MIT License](LICENSE)，字体、图标和音效保留各自许可。

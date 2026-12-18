# Vantage的视频剪辑Skill

https://github.com/user-attachments/assets/d9f54aeb-94a7-4e08-bf81-79eaeaa78659

**完整介绍片 · 02:50**　点开播放器的扬声器听 AI 配音。 [单独观看](https://github.com/Aiysae/vantage-video-editing/releases/tag/demo-b-20261218) · [下载 1080p 原片（294.9 MB）](https://github.com/Aiysae/vantage-video-editing/releases/download/demo-b-20261218/vantage-intro-b-1080p.mp4)

把横版或竖版口播交给 Agent，它会根据每句话安排镜头、字幕、配乐和音效，交付成片与可编辑的 Remotion 工程。

[安装或更新](#安装或更新) · [给 Agent 的提示词](#怎么用) · [在 Mac 上试渲染 3 秒](references/hybrid-render.md)

## Mac 混合渲染

在 2 分 50 秒的 Vantage 介绍片里，混合版加了 8 类动效，整片画面渲染用时仍然减少了 **8.8%**。看下图中间一排：宇航员冲出画框时，左边用几条直线表现速度，右边的星尘沿运动方向拉长。

**左：原版 Remotion + x264　｜　右：Remotion + Metal + VideoToolbox**

![Vantage 介绍片同帧对照。左列为原版，右列为混合版。从上到下依次是片名扫光、宇航员出框时的速度线、失重镜头的环绕光轨。](assets/preview-hybrid-20261218.jpg)

每行左右取自两版成片的相同帧。由上至下：**00:10:06** 片名扫光、**00:14:05** 冲出画框、**00:17:00** 失重光轨（分:秒:帧，30 fps）。

- **Remotion** 决定什么时候切镜头、人物挡住哪些字、字幕和声音如何对齐。
- **Metal** 按镜头计划处理高光、星尘、流光丝带、环绕光轨、辉光、径向动感模糊、边缘反射和涟漪折射。可单独保护字幕、面部或产品读数。
- **VideoToolbox** 在支持的 Mac 上用硬件编码 H.264。没有光效计划时只做转色和编码，不给整条片子套滤镜。

### 2 分 50 秒介绍片实测

同一台 Mac、同一份 1080p 工程，两个版本都从头渲染 5,100 帧。混合版在其中 3,946 帧启用了新效果，画面渲染平均节省 **24.7 秒**。

| 指标 | A · 原版 | B · 混合光效版 |
| --- | ---: | ---: |
| 画面渲染与编码（两次平均） | 4 分 41.3 秒 | 4 分 16.6 秒 |
| 加上原音轨和章节封装（两次平均） | 4 分 45.1 秒 | 4 分 26.3 秒 |
| 成片大小 | 184.4 MB | 294.9 MB |
| 抽样 SSIM（越接近 1，越接近各自的编码前画面） | 0.99603 | 0.99345 |

算上音轨和章节封装，平均少等 18.8 秒（6.6%）。混合版的光轨和速度感更明显，但文件大了约 60%，编码保真度略低。SSIM 不衡量动效是否好看。

<details>
<summary>查看测试条件、逐轮耗时和对照方法</summary>

- Mac mini（Apple M6、24 GB、macOS 27.0），Remotion 4.0.519，1920 × 1080，30 fps，PNG 取帧，4 路并发。计入打包、画面绘制、转色和编码，不含首次编译准备、素材制作、配音或验片。
- A 使用原工程的 x264 fast / CRF 15。B 用 Metal 做 8 类效果和 BT.709 转色，再用 VideoToolbox 硬件 H.264 质量模式（`--quality=0.79`）编码。两种编码配置不同，结果是两套工作流的差异，不是 Metal 单项加速比。
- 运行顺序：A 283.2 秒 → B 266.7 秒 → 关闭光效的混合版 251.4 秒 → B 246.5 秒 → A 279.5 秒。中间的无光效对照单独统计，不计入两侧平均值。
- 文件大小和 SSIM 取首组 A/B。每 17 帧取 1 帧，共 300 帧，分别对照各自独立重渲的编码前画面。两版均完整解码，音频数据和时间戳、14 个章节均与原片一致。

</details>

**已有 MP4，只想加光效？** 另一次测试直接读取这条成片，套用同一套光效并导出无声画面，用时 **17.4 秒**。这条路径会再次压缩视频，不能修改原图层，也不包含时间线重绘或音轨封装。它不是上表的整片渲染时间。

## 能做什么

例如，讲「周报做得越来越漂亮，业务却没动」时，可以让文件一张张堆满桌面，屏幕上的业务曲线始终不变。纸声跟着文件落下，在反问前停住。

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

想试混合渲染，可以这样说：

> 用 Mac 混合渲染。片名出现时让高光从左向右扫过，人物冲出画框时加速度线，字幕区域不加光。先给我看同一段 3 秒的开关对比，确认硬件编码成功后再导出全片。

<details>
<summary>查看可复现的 3 秒光效示例</summary>

![暗色网格上的暖色扫光、星尘和蓝色环绕光轨](assets/hybrid-demo.webp)

这是用[示例计划](assets/hybrid-demo.json)实际渲染的画面，已缩小并转成循环动图。按[三秒试片指南](references/hybrid-render.md)生成测试网格，无需下载介绍片或准备自己的视频。

</details>

在新工程中，`npm run render` 会自动探测硬件；不支持时提示原因并改用普通 Remotion，**不包含 Metal 光效**。需要光效时，用 `npm run render:hybrid -- --plan=effects.json` 指定镜头计划。运行 `npm run render:probe` 可单独检查硬件。旧工程不用重建，详见[三秒试片、参数和旧工程用法](references/hybrid-render.md)。

## 运行环境

- 主引擎为 [Remotion](references/remotion-workflow.md)（React / TypeScript）。准备 Node.js 和 npm、Python 3.10+、zsh、FFmpeg 和 ffprobe。模板锁定 Remotion 4.0.519、React 18.3.1；在新建的项目内安装依赖。旧版 HyperFrames 工具只用于维护已有工程。
- Mac 混合渲染另需 Xcode 命令行工具、Metal 和硬件 H.264 编码支持。普通 Remotion 路径无需 Metal。两条路径都先输出无声画面，再按[混音与封装流程](references/remotion-workflow.md)合成声音。
- Python 辅助工具按需使用 `numpy`、`soundfile`、`Pillow`、`PyYAML`；网页录屏与旧工程字号检查使用 `puppeteer-core`。Swift 人物分割与桌面录制脚本面向 macOS，其他系统可提供透明人物层和录屏。
- 网络检索需要联网；AI 图片、视频生成依赖当前 Agent 可调用的工具，仓库不提供模型或 API 密钥。可指定仅用本地素材。背景音乐由项目提供或按需选取，[选曲记录](sound/bgm/LICENSES.md)不含音乐原件。剪映导出或云空间交付按需使用本机对应能力。
- 可选接入 [Shotcraft 镜头库](references/shotcraft-integration.md)，扩展 124 张镜头配方卡、150 个动效样式。无需安装扩展即可使用基础分镜、取材和混音流程。

## 制作入口

从 [SKILL.md](SKILL.md) 开始，按任务读取 [分镜模板](references/script-template.md)、[主动取材与创作](references/visual-production.md)、[声音对听](references/cut-room.md)、[混音与母带](sound/mix-spec.md) 和 [交付说明](references/delivery.md)。初始化脚本生成工程骨架，具体分镜与镜头由 Agent 结合本片创作。

由 Vantage万极开源。代码与原创文档采用 [MIT License](LICENSE)，字体、图标和音效保留各自许可。

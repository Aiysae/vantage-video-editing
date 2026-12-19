# Mac 混合渲染

Remotion 负责时间线、排版、人物遮挡和节拍。Metal 按全局帧号处理指定镜头，再把画面转成 BT.709 限幅 NV12。VideoToolbox 在同一次编码会话中要求并回读 H.264 硬件加速状态，AVAssetWriter 按时间戳封装。这里生成的是**无声画面**，配音、音效与配乐最后只封装一次。

## 先跑一组 3 秒对照

![试片预览：高光移动，接着出现星尘和环绕光轨。](../assets/hybrid-demo.webp)

这是以下示例的缩小版循环预览。

需要 macOS、Xcode 命令行工具、Metal 和可用的硬件 H.264 编码器，以及 Node.js、npm、Python 3.10+、zsh、FFmpeg 和 ffprobe。首次运行会本地编译并缓存原生程序，Metal 着色器由系统在运行时编译。缓存与源码、系统版本和处理器架构相关，不随仓库分发。

下面的命令使用临时目录和 FFmpeg 生成的测试画面，不要求准备素材。假设你按 [README](../README.md) 的方式安装了 Skill。首次获取项目依赖和浏览器需要联网。请在同一个终端中执行：

```bash
SKILL_DIR="$HOME/.codex/skills/vantage-video-editing"
WORK="$(mktemp -d)"
"$SKILL_DIR/scripts/new_project.sh" "$WORK/demo" 16x9
cd "$WORK/demo"
npm install
npm run check
npm run render:probe
ffmpeg -v error -n -f lavfi -i "color=c=0x081426:s=1920x1080:r=30:d=3" \
  -vf "drawgrid=w=120:h=120:t=1:c=0x36516e@0.45" \
  -c:v libx264 -pix_fmt yuv420p -an public/assets/source.mp4
npm run render:hybrid -- --plan=none --frames=0-89 --out=out/plain.mp4
npm run render:hybrid -- --plan="$SKILL_DIR/assets/hybrid-demo.json" --frames=0-89 --out=out/light.mp4
pwd
```

在上面打印的目录打开 `out/plain.mp4` 和 `out/light.mp4`。前者只有暗色网格，后者先扫过暖色高光，再出现星尘和蓝色光轨。两条都走硬件路径，这样能单看光效的差异。示例只渲染 0–89 帧，模板其余帧不在测试范围内。[示例计划](../assets/hybrid-demo.json) 适用 1920 × 1080、30 fps，不会自动叠加到新工程。

看导出日志：`hardware=true required=true` 表示实际编码会话已确认硬件加速；`metal420=90` 表示 90 帧都经过 Metal 转色。原版网格应是 `fxFrames=0`，光效版应是 `fxFrames=76`（片头和淡入淡出的零强度帧不计入）。最后查找 `Completed Metal+VT`。只看到探测成功不代表成片使用了硬件。

如果硬件探测通过但浏览器连接超时，请把工程、临时目录和浏览器缓存放在本地可读写的磁盘，再重试。也可传入 `--browser-executable=/path/to/browser` 指定已安装的浏览器。不要把其他工程的 `node_modules` 一起放进发布包。

## 正式工程怎么选

| 目的 | 在新工程根目录运行 | 行为 |
| --- | --- | --- |
| 自动选择 | `npm run render` | 尝试混合渲染；硬件不可用时提示并切换到普通 Remotion，不保留 Metal 效果 |
| 必须走硬件并指定计划 | `npm run render:hybrid -- --plan=effects.json --out=out/film.mp4` | 无硬件或计划文件不存在时失败，不用无光效版本替代 |
| 只转色、硬编 | `npm run render:hybrid -- --plan=none --out=out/plain-full.mp4` | 不读取默认光效计划 |
| 软件对照 | `npm run render -- --portable --plan=none --out=out/base.mp4` | PNG、x264 fast、CRF 15；适合同输入对照 |
| 沿用旧模板 | `npm run render:classic` | 原来的 Remotion CLI（CRF 18、2 路并发），不是介绍片测速时的 A 配置 |

`render:hybrid` 强制的是硬件路径，**不自动设计光效**。不传 `--plan` 时按需读取工程根目录下的 `effects.json`，没有计划就只做转色和编码。先检查关键帧和字幕，再用实际导出的 2–5 秒片段检查光效和运动；Studio 和 `remotion still` 不含 Metal 后期。

### 已有工程

无需重建时间线。进入原工程根目录，确认 `@remotion/renderer`、`@remotion/bundler` 与项目的 `remotion` 版本一致。设置好上面的 `SKILL_DIR`，把入口、合成名和计划换成本片的值：

```bash
node "$SKILL_DIR/assets/remotion-template/vantage/render.cjs" \
  --entry=src/main.tsx --id=MotionUpgrade --require-hybrid \
  --plan=effects.json --out=out/hybrid.mp4
```

### 只有成片，想再做一次光效

在输入视频所在目录执行。输入应为恒定帧率的本地 SDR 视频，需要 FFmpeg 和 ffprobe。计划的 `composition` 如果填写，须为 `Video`。这条路径请求 VideoToolbox 解码，不再执行 React，不能回头调整字层或遮挡关系。它会重新编码画面；有源工程时优先从源工程导出。

```bash
node "$SKILL_DIR/assets/remotion-template/vantage/render.cjs" \
  --video=input.mp4 --plan=effects.json --out=out/post.mp4
ffmpeg -n -i out/post.mp4 -i input.mp4 -map 0:v:0 -map '1:a:0?' \
  -map_chapters 1 -c copy -movflags +faststart out/with-audio.mp4
```

第二条命令适用于与画面等长且能直接封装进 MP4 的原音轨，例如 AAC。若变更了片长或剪辑点，换用[混音与封装流程](remotion-workflow.md)。当前混合输出支持偶数宽高、8 位 SDR、不透明 H.264；旋转、可变帧率、广色域、HDR 或透明层需要专门处理。

### 参数与画质

- 新入口默认写入 `out/picture.mp4`，已有同名文件时拒绝覆盖。另选 `--out` 文件名，使用可写的本地临时目录。
- `--frames=0-89` 包含末帧，`--props=props.json` 传入合成参数，`--concurrency=4` 设置并发，`--browser-executable=/path/to/browser` 指定浏览器。默认全分辨率 PNG，`--capture=jpeg` 是质量 98 的预览选项；对比编码质量时请固定 PNG。
- Apple Silicon 默认 `--quality=0.79`，它是编码器控制量，不是画质百分比。需要控制体积时可改用 `--bitrate=10000000`（目标平均 bit/s），二者互斥。对比不同项目时记录实际码率、并发和文件大小。

## 分镜 → 光效

在 storyboard 对应镜头记录视觉动词和要加强的部分，然后把**本片**计划写入工程根目录的 `effects.json`，或用 `--plan=文件.json` 指向它。以下是 30 fps、1080p、前 3 秒的例子，不是固定模板：

```json
{"version":1,"composition":"MotionUpgrade","size":[1920,1080],"fps":30,"cues":[
  {"kind":"flare","start":12,"end":45,"rect":[0,0,1,0.8],"center":[0.38,0.36],"to":[0.64,0.43],"color":"#ffc877","strength":0.65,"in":8,"out":12,"angle":-5,"feather":0.05},
  {"kind":"dust","start":37,"end":86,"rect":[0,0,1,0.8],"center":[0.54,0.46],"dark":1,"strength":0.67,"speed":0.8,"seed":12}
]}
```

- 计划 `start` 含、`end` 不含，统一使用全局帧号；分段时不平移。这里与命令行 `--frames` 含末帧的规则不同。写 composition、size、fps 可避免误用旧计划；已合成视频的 composition 是 Video。一次不超过 24 条重叠。in/out 是淡入淡出帧数，cycle 是可选循环帧数。有淡入时首帧强度为 0，有淡出时末帧强度为 0，`fxFrames` 也会计入只执行保护遮罩的帧；统计可见效果覆盖范围时要另行扣除。要求 1 秒整即亮起，30 fps 下用 `start:30,in:0`；需要保持到最后一帧用 `out:0`。
- rect = [左,上,宽,高] 占**整帧**的比例；center 和可选 to 是**相对 rect** 的坐标。跟随真实光源和消失点；安全区换画幅后重算。若竖版字幕从高度 72% 处开始，可先试 `rect:[0,0,1,0.70]`，不要照搬横版的 0.8。angle 单位度；色值 #RRGGBB。scale 控制范围，stretch 控制伸长或椭圆短轴，speed 是速度倍率，seed 固定随机相位，strength 0–3，dark 0–1 决定避开亮区的力度，feather 0–0.5 按短边羽化。dark 不是遮罩；人物、读数、仓库地址、字幕要从矩形上避开。会穿过前景时再加 `kind:"protect"`，指定保护范围 rect、strength:1、dark:0、in:0、out:0；feather 在矩形内向边缘淡化保护。它在所有光效之后恢复原图，不产生额外光效。
- 对应动作：高光掠过用 flare；出画框、加速用 dust、zoom；声纹/流动用 silk；沿轨迹环绕用 orbit；亮部扩散用 bloom；卡片边缘反射用 rim（会向框外延伸约短边的 9%）；接触点向外扩散用 ripple。静止阅读段不默认套滤镜。源图层没有的几何形变、字幕更改要回 React，不在成片上修补。

### 3.0 动态保护

`director.py protect direction.json authored.json --actor pose.json --out effects.json`，先把表演跟踪映射到最终帧号与画面坐标。无有效轨迹的真人区间保守还原。字幕控制框、证据读数和运动手势只在光效出现的相交片段处理；片段内的恢复命令可能延伸到无其他光效的帧。`fxFrames` 和 `cuePasses` 是引擎处理帧和指令次数，**包含保护指令**，不是实际看到的光效帧、效果数量或质量。必须看导出帧。`--portable` 忽略 Metal 计划，不会替你修正 React 层遮挡。

## 验收

新工程写好自己的 `effects.json` 后，先运行 `npm run render:hybrid -- --plan=effects.json --frames=0-89 --out=out/look.mp4`，查看实际导出（Studio 和 still 不含后期），检查主体、字幕、明暗衔接、光源位置和静音停顿。分段统一参数、全局时间码，输出按源帧数逐段解码检查；封装声音见 [Remotion 工作流](remotion-workflow.md)。

实测分为旧路径、同画面混合、混合加光效。固定输入、分辨率、帧率、图像格式、并发和热身，轮换顺序，区分渲染、封装、缓存与编译时间；报告实际码率和体积。需要抽查编码误差，可另跑 `--references=新目录 --reference-step=30` 留取采样帧，文件名为全局帧号、格式 BGRA8；每张 1080p 约 8 MB。用各自编码前画面作参照，SSIM/PSNR 不衡量设计感。对照前后同一帧，复核音轨、关键文字、颜色和输出帧数。

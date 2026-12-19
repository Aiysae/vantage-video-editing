# Remotion 整片制作

新项目从原生工程开始；已有 HyperFrames 成片和工程保留，只有继续维护旧项目时才读其 HTML/GSAP 工具。

## 3.0 新建和素材

先看[统一导演](director.md)。以下二选一；`D` 为本技能 `scripts/director.py` 的绝对路径。

```bash
"$D" route --script script.txt --voice vo.wav --captions subtitles.srt --layout 16x9 --project film
# 或用已有定剪真人片： "$D" route --source speaker.mov --project film
"$D" plan storyboard.json --mode script --goal explain --root film --out direction.json
"$D" bind film direction.json
cd film
npm install
npm run check
```

真人时更换 `--mode live --goal trust`，混合明确 `clock`。`route --project` 读取实际时长、保留原扩展名，复制必要素材、字体许可、tokens 和模板。`src/Stage.tsx` 按动作预演和避让，`src/main.tsx` 可把本片 graphic、behind、person、hud、captions 传入 Layers。先检查已有字幕；不要重复叠字。看实际画面，不把骨架当成品。

兼容的 `scripts/new_project.sh 新目录 9x16 [script|live|mixed]` 只创建脚手架，不复制历史片。旧两参数仍给 `assets/source.mp4` 槽位；无原片用 `script`，`source` 为空。900 帧仅占位，手工工程必须校时，补实际媒体与 `project.json` 设置后再使用。已有非空工程不重建。

首版锁定样片验证过的 Remotion 4.0.519 / React 18.3.1；保存 npm 生成的 package-lock.json。额外 Remotion 包保持相同版本，其他依赖按所选卡的实际 import 添加。字体与媒体使用 staticFile 指向本地 public 资产；图标按需从 `components/icons/` 复制，并保留来源许可。

## 帧、媒体和动作

- 总片用整数帧；秒转帧用本片 fps。Sequence 的 from 是出场帧，durationInFrames 明确持续时间；内部 useCurrentFrame 是局部帧。跨镜对象只用一份状态和明确的全局帧，避免不同 Sequence 重置造成跳变。
- 剪切媒体、透明人物帧、VO 与字幕共用源时间→成片时间映射。显式旁白铺底时底片静音。Studio 可预听主声；导出使用 `--muted` 画面母版，避免独立口播重复。连续原片的 PNG 人物序列可按 frame 索引；有剪切/变速则先重映射。
- Shotcraft 默认 `remotion-native`，准确 TSX 与递归依赖直接入主 Composition；不要求每镜头预渲染。必要的 `remotion-clip` 用 Sequence + OffthreadVideo 挂载，核对媒体起点、持续帧数及 fps。详见 [镜头库接入](shotcraft-integration.md)。
- 人物透明视频先检查 alpha；不支持时用透明 PNG 序列（样片已验证）。黑底 H.264 不作透明层。
- 旧 MU/KX/FX/融合/真实素材舞台仍作为语义与动作参考，按镜头需要迁为 React/SVG，不预先重写全部旧函数。原有 tokens、P 模式、字幕安全区及真人融合分层继续有效。
- `power2.out`/`power3.inOut` 等旧缓动名字按意图换成 Easing.out/inOut + poly 或 spring；所有状态由帧确定，种子随机数固定，不靠实时 CSS/JS 循环播放。

## 静帧和画面渲染

新版工程的 `npm run render` 自动探测 Mac 硬件，默认输出无声的 `out/picture.mp4`。仅当工程有 `effects.json` 或显式传入计划时才添加光效。硬件不可用时会提示并退回普通 Remotion，此时不含 Metal 光效。需要指定光效或实测时，请先读[混合渲染与三秒试片](hybrid-render.md)，用 `npm run render:hybrid` 查看实际导出；Studio 和 still 仅预览基础画面。

```bash
npm run check
npm run still -- checks/keyframe.png --frame=60
npm run render
```

帧号换成本片关键帧。模板仅提供快速预演与图层骨架，渲染成功不表示分镜已完成。静帧校准后，从全片 Composition 用 `--frames=0-末帧` 先渲染开头画面（30 fps 下整 30 秒取 0–899）。把同一成片时间范围的口播和已设计的声音封装进 `opening-preview.mp4`，原速审看后再按主 Skill 第 4 步续做。若使用已安装的 Chromium，可给 CLI 传 `--browser-executable=/absolute/path/to/browser`；缓存目录名称不决定渲染引擎。

长片先按内存降低并发，需要分段时用**全局帧号**，例如30fps片段0–63.966秒为0–1919帧，下一段从 1920 帧开始；末帧是总帧数−1。

下例是原来的 **Remotion CLI** 路径，不执行 Metal 光效。要保留光效，改用 `npm run render:hybrid -- --plan=effects.json --frames=0-1919 --out=out/part-00.mp4`，下一段从 1920 开始，仍然使用同一份全局计划。

```bash
npx --no-install remotion render src/main.tsx MotionUpgrade out/part-00.mp4 --frames=0-1919 --codec=h264 --crf=18 --concurrency=2 --muted
npx --no-install remotion render src/main.tsx MotionUpgrade out/part-01.mp4 --frames=1920-3839 --codec=h264 --crf=18 --concurrency=2 --muted
```

只为实际存在的帧范围生成命令，各段保持相同编码参数，拼接后统一封装音轨。无需修改 Composition 起点、复制HTML或执行 tl.seek。临时文件多时将 TMPDIR 指向外置盘已有可写目录。

## 配音效和输出

按[直接选音与混音](../sound/mix-spec.md)从原作页取得本片用的声音，检查实帧、原音锚点与口播，用 [cut-room 分轨流程](cut-room.md) 或 FFmpeg 生成独立的 `audio/sfx.wav`。混合渲染器直接输出无声画面；使用 Remotion CLI 时要加 `--muted`。开头和全片分别使用与画面等长的音轨；保留 VO、SFX、BGM 分轨与音效时间表。片头自查通过后从同一工程续剪。

三轨对齐后，从项目根目录混合至无损中间文件，再用主 Skill 的 `scripts/master.sh` 封装 AAC 成片。先设置 `SKILL_DIR="$HOME/.codex/skills/vantage-video-editing"`；其他安装方式请替换为本技能所在目录。

```bash
ffmpeg -v error -y -i out/picture.mp4 -i audio/vo.wav -i audio/sfx.wav -i audio/bgm.wav \
  -filter_complex '[1:a][2:a][3:a]amix=inputs=3:duration=first:normalize=0[a]' \
  -map 0:v:0 -map '[a]' -c:v copy -c:a pcm_s24le -ar 48000 out/premaster.mov
"$SKILL_DIR/scripts/master.sh" out/premaster.mov final.mp4
```

无配乐版使用同一画面及 VO、SFX 两轨，将混音改成 `[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]`，分别输出 `out/premaster-no-bgm.mov` 和 `final-no-bgm.mp4`。核对两版时长、开头接点、音画同步及输出 AAC 的实测响度与真峰值。若工程已由 Remotion Audio 合成某条音轨，封装时只取该轨一次。

## 复用边界

可复用运动语法和音效对点方法，不直接挪用其他项目的画面、音轨和许可。可选镜头库按 `shotcraft-usage.json` 的语义检索。

API 核对以官方文档为准：[Sequence](https://www.remotion.dev/docs/sequence)、[OffthreadVideo](https://www.remotion.dev/docs/offthreadvideo)、[CLI 渲染](https://www.remotion.dev/docs/cli/render)。

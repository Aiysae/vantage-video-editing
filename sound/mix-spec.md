# 直接选音与混音

当前 Agent 在[剪辑脚本](../references/script-template.md)里规划声音，自行检索作者发布的录音、剪切对点并混音。开头样片和完整成片共用同一条时间线。

先执行[叙事、取材与对听](../references/cut-room.md)。以下为来源、对点与母带技术细节。

对照原版的表现力检查两个落点：动作能否听出重量、材质和变化，音乐能否接住画面转折。以听清口播为前提，遮字时先修冲突的那一层、那几个字，不整体降低音乐和音效。用同画面、同口播、相近总响度复核；如果新版只变得更轻，却丢了关键反馈，保留原编排。

## 按动作找声音

结合实际口播的重音、停顿和画面，决定哪里需要观点强调、动作反馈、情绪推进，哪里只听人声和配乐。检索词写出发声物、材质和动作，例如 `wooden latch closing`、`coin bouncing on wooden table`。声音也可以表达隐喻，如用一声合书衬托观点落定。每条片按自己的画面选材。

可直接搜 Freesound、OpenGameArt 或作者自己的发布页，也可通过 Openverse 找到原作。核对作品的作者、许可和使用条件，获取原站提供的音频文件；采用素材包时记下包内实际文件。把选中原音保存到 `audio/sources/`。优先使用 CC0；采用需要署名的作品时，把作者、作品链接、许可和剪辑说明带入片尾或发布说明。候选下架或听感不合适时换词或换源。

## 裁切、对点、调强弱

沿用 `storyboard.json` 每场的 `sfx` 意图。看片定位真正的入画、碰撞、触底或回弹帧，或用实际听到的关键词作落点；记录成片秒数 `t`。检查原录音，选择要截取的起止秒数，并找到想对齐的起音或峰值。片段放置位置为 **成片落点 −（原音锚点 − 原音截取起点）**。时间为负时，从片段开头裁去超出成片的部分。重复碰撞可单独定位、调轻回弹。

在 `audio/sfx-timeline.json` 记录动作、成片落点、所用文件、原音截取区间、原音锚点及实际增益。各声源保留作品名、作者、原页、许可、项目内文件路径及 SHA-256。试听时以附近有效口播为参照，分别调轻响、背景纹理和重落点；叠层按一个动作合计。压字时先查起音、尾音及频段，再调该处增益。设问、阅读和收句按叙事留白。

用 FFmpeg 按本片的记录生成独立 `audio/sfx.wav`。下面演示两个落点：门闩在 19.900 秒扣上，合书声对齐第 715 帧（30 fps）。输入文件、增益、时码和全长采样数都随本片替换；示例的 845 帧对应 1,352,000 个 48 kHz 采样。每个采用的声音按相同方法加入混音，静默段自然留空。

```bash
ffmpeg -v error -y -i audio/sources/latch.mp3 -i audio/sources/book.mp3 \
  -filter_complex '
    [0:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=start=0.170:end=0.440,asetpts=PTS-STARTPTS,volume=-9dB,afade=t=out:st=0.240:d=0.030,adelay=950880S:all=1[latch];
    [1:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=start=0:end=0.300,asetpts=PTS-STARTPTS,volume=-6dB,afade=t=out:st=0.270:d=0.030,adelay=1143760S:all=1[book];
    [latch][book]amix=inputs=2:normalize=0,apad,atrim=end_sample=1352000[sfx]' \
  -map '[sfx]' -c:a pcm_s24le audio/sfx.wav
```

## 三轨、母带和检查

从干净的独立口播（VO）、本片音效（SFX）和选定配乐（BGM）合成，三轨跟随剪辑后的画面时长。旧铺底工具只作兼容，不按轮换定曲，底乐通常比口播低约 15–16 dB，用户指定配乐时优先。仅替换音效做对比时，复用原画面、已对齐的原人声与配乐，匹配试听版本的整体响度。

按 [Remotion 输出](../references/remotion-workflow.md#配音效和输出)封装配乐版与无配乐版（VO＋SFX）。用 `scripts/master.sh` 做两遍响度处理，常规成片约 −14 LUFS，母带先留 −1.5 dBTP，复测最终 AAC 真峰值 ≤ −1 dBTP。原速核对重点词、实物反馈、尾音、留白和片头接正文处；在审片记录中区分实际听审与解码、电平、音画同步的测量结果。

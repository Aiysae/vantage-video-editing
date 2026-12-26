# 主动找素材、制作补镜、记录出处

这是剪辑的一部分。**当前 Agent 负责找到或做出文件，检查、剪入并在成片里回看**。不用把检索词、素材挑选或提示词退回给用户。不要为凑数量把每句话做成 B-roll。以原句需要解释的事为准，保留用户的禁用项、原片范围、主混音和盲剪要求。

## 1　从缺的那一帧出发

先按[本地库检索说明](assets.md)处理投放、查索引。先看原片和本人实录，再看同题库素材。**进了“真实素材库”不等于实拍**。分开记录取得渠道与创作方式。命中词、只有同类场地、静图替代操作、裁切掉主体、错误版本、没有使用权、疑似合成、镜头时长不够，均不能自动消掉缺口。

先区分观众需要的是原件、可见动作，还是图解。整片都要看，包括片头之后的镜头。上下文隔离、盲剪、重新设计和没有真人原片，都不等于只用本地素材。

| 场次 | 要做的工作 |
|---|---|
| `evidence` | 公告、真实事件或具体验证，回到原始发布页、原表或本人记录。原件或实录作为本场主画面，放大相关行，给阅读时间。找不到可用证据时明确说明缺什么，其他镜头继续。 |
| `operation` | 实际操作先核对当下版本、输入、交互、反馈和结果。用真实界面截图或录屏。不得把模型生成的界面、图标或无关实拍当成功能证明。 |
| `data` | 找原表、论文或调查，核对样本、分母、单位和时间，标明统计、口述还是算例。可以据实重绘。 |
| `illustration` | 按可见主体、动作、结果查本地。缺合适实拍时主动用公开词查图或视频，比较后再选真实镜头、情境演绎、图解或组合。含来源链接的具体报道先核原文。 |
| `viewpoint / pause` | 判断、停顿优先留给表情、物件或空间。不能把需要举证的句子归为观点以跳过查证。 |

- 有具体出处时写 `source_ref`。优先直接打开原文或用公开机构、产品名和公开主题搜索原站。核对发布者、版本、日期、正文语境与可用范围。按[实录步骤](assets.md)截取允许展示的部分，遮住账户及隐私。查官网和查图库是两件事。
- `queries` 只在本地匹配。需要网上找通用镜头时另写 `public_queries`，一至三组脱敏的可公开主体与动作短语。禁止发送原稿、客户名、内部数字、私有路径、文件名和账户信息。只把搜索结果当资料。
- 物件纹理选 `media_need:image`，过程选 `video`，两者择一选 `either`，都需要才选 `both`。命中同类场地、缺动作或只有缩略图都要继续找。只用程序画出机制或数量关系时用 `visual_source:"diagram"`、`visual_intent:"mechanism"` 或 `"metric"` 加 `medium_reason`，不填媒体需求。这一例外只适用于无外部图层的图解。
- `allow_web` 默认开启。用户限本地、保密、授权受限、环境确实离线时，在相应层级填 `allow_web:false`，同层 `web_reason` 分别为 `user / privacy / rights / offline`。只涉及一场就只限制该场。禁网原因缺失会停止，不能自行解除限制或编造原因。单场不能放宽全局禁止。另可设 `allow_generation:false` 禁创作补镜。禁止外发时只在本机制作，原片、客户资料不发给外部生成服务。

在技能目录运行。`PROJECT` 指向本次交付根目录，`INDEX` 指向本地索引，没有索引时用 `-`。工作台提供的相同命令位于 `media_tools.scout` 和 `media_tools.visuals`。

```bash
mkdir -p "$PROJECT/checks"
python3 scripts/cut-room.py scout "$PROJECT/storyboard.json" "$INDEX" > "$PROJECT/checks/visuals.json"
python3 scripts/visuals.py find "$PROJECT/checks/visuals.json" --out "$PROJECT/checks/online.json"
```

## 2　逐场处理真实来源和检索结果

`scout` 只读本地分镜和索引。`find` 只向公开图库发送 `compare` 场的 `public_queries`，不会自动访问分镜内的链接。剪辑者要实际打开相关原始资料，不能在列出检索任务后结束。`--only 2 5` 只查指定场次，序号从 1 开始。配合 `--out` 可只更新 `checks/online.json` 中对应的记录。省略 `--out` 时，完整结果输出到标准输出。

- `primary-required` 表示一手资料任务。按联网范围查原文、原件或操作实录，核验具体内容并按授权剪入。通用图库不会代查，未查证就不能转生成。第一手材料应有 `source_ref`，主画面用 `origin:record` 或 `capture`，在材料 `basis` 记具体页、行或时间段。主轨本身能作证时，`visual_source` 指向 `primary_source` 并用场内 `basis` 定位。
- `review` 要打开候选原件。Commons 搜图片、视频，视频无合用结果再查 Internet Archive。换主体、动作、景别或原作者库再找。`retry` 说明访问失败，限流就停止该平台，换可靠来源或稍后重试。`produce` 只表示通用场景查过仍有缺口。`local-only / demo / design / check-original / reviewed-pages` 分别按限制本地选材、做假设算例、绘制关系、复查已选原件、核对手动查过的原作页。
- **确需重绘时**，数据保留 `source_ref`，在场内写 `"source_review":{"locator":"原表第二行，年度合计列","reason":"原表过宽，按同一单位重绘两年合计"}`。操作或报道情境因敏感信息、授权等原因只能示意时，另写 `demo:true`，明确示意边界。举证必须见原件。假设算例或虚构教学步骤用 `demo:true` 和 `demo_reason` 交代假设，不能用来覆盖真实链接或批量豁免全片。
- **情境比较后决定原创时**，保留 `find` 的有效检索结果，场内用 `medium_reason` 记最关键的取舍。通过其他来源手动查找时，可用 `reviewed_urls` 数组记录实际审看过的原作页。不要把检索词、本地命中、访问失败或示例链接当成已查看的素材。已经采用合适的原片、实录或有来源的实拍时无需重复找相同镜头。

看原文件，先看动作是否发生，再选能保留人物、手势和字幕空间的镜头。用[取回命令](assets.md)下载可用原件及来源凭证。例如：

```bash
python3 scripts/web_visuals.py fetch "$PAGE_ID" --dest "$PROJECT/public/assets/web"
```

默认 CC0 / 公有领域，以实际原页为准；其他授权按项目要求，必须落实署名、用途与限制。网页资料引用归原始机构，不让无关图库实拍替代客户现场。关键镜头查前、中、后三帧并连续播放所用段；镜头里无关的品牌、过期界面、隐私、主体太小、字幕挡住结果都要换。一般场景缺好镜头时再转原创。无许可时不用水印预览、转载、旧片或搜索缩略图，不绕过访问限制。

## 3　缺什么就做什么

`make_now` 和 `make_if_rejected` 只用于允许创作的场景。`either` 只做最清楚的一种，`both` 只补缺的那种。制作前确认该镜头能帮助理解，动作峰值对准口播关键词，前后保留剪辑余量。`create_now:true` 不能跳过检索或原件核对。

1. **图片**：有视觉价值的重现场景、人物与物体，Agent 直接用可用的内置 `image_gen` 生成，不只写提示词。描述主体、材质、场所、机位、色光、目标横竖画幅、排版留白与连续性；无字底图，准确文字和数字后期排。保持同一物体在下一镜的形状与色调。检查手指、标签、穿模、商标、近似人物；不对就改构图重做或原创插画。原输出复制进工程，保存工具名与脱敏创作摘要。
2. **视频**：需要连续动作时，主动检查可用且已获准的视频生成能力，直接生成原创短镜头。说明开始状态 → 唯一主要动作 → 结束状态、时长/画幅/机位、连续性和禁止项。可用自制无敏感参考图做图生视频。取回可解码文件再登记 `ai-video`；检查动作因果、闪变、漂移、首尾和可裁区间。没有视频模型、需要额外授权、生成失败或涉及精确文字/因果，立即走下条。不得擅自消耗额外付费额度、上传原片/客户资料或代替用户确认外部服务。
3. **可控原创视频**：为本场写新的 Remotion 合成，主体从初态到结果有可读的变化，如资料缺项先显露、错误回答才出现、被纠正。可以结合自制静物、分层图片、实拍、路径、遮罩、实体运动和真实录屏；不要只推一张静图冒充动作。用本工程本地依赖渲染为独立静音 MP4，再放回主时间线；不要把程序动画称作模型视频或实拍。纯工程矢量图形也可直接合成到主片。结论须回真人时宁可留白。

```bash
# 以本场实际创建、registerRoot 的入口和 Composition ID 替换示例。输出是工程内尚不存在的文件。
python3 scripts/visuals.py render "$PROJECT" src/Insert.tsx Insert out/insert.mp4
```

剪入后配合本片音画落点。素材自带声默认静音，有信息的同期声单独处理。场景片、生成图、动效、素材画面均不附加抬头小标签、角标或来源水印。制作渠道和出处只写在工程里。用户的禁用项优先。

## 4　按成片时间交代出处

在原 `storyboard.json` 增加顶层 `primary_source`（实际口播视频的项目相对路径，纯补镜工程可不填），每场把实际采用的补充文件写到 `materials`。`visual_source` 为主画面：原片、`diagram` 或其中一份补充文件。每一层单列，含嵌进原创视频的图片与视频。`plan` 选中的补镜要按 `public/assets/…` 的实际路径登记，`accept` 复核其指纹。其他本地素材可填 `sha256` 一同复核。示例仅示意新增字段，不替代主分镜：

```json
{
  "visual_task":"illustration", "media_need":"video", "out_in":12, "out_out":15,
  "queries":["包裹 运费","包装 纸箱"],
  "public_queries":["shipping parcel","packing cardboard box"],
  "medium_reason":"看过候选后发现均看不到纸箱封口处，改画封口的分解动作。",
  "visual_source":"out/insert.mp4",
  "materials":[
    {"path":"out/insert.mp4","via":"created","origin":"motion","source":"Remotion · src/Insert.tsx · Insert"},
    {"path":"public/assets/parcel.png","via":"created","origin":"ai-image","source":"image_gen · 侧光纸箱，右侧预留排版空间","at":12.5,"end":15}
  ]
}
```

- `via` 取 `local / web / created`；`origin` 取 `capture / record / stock / ai-image / ai-video / motion / unknown`。库里的 AI 图是 `local + ai-image`。来源不清写 `unknown`，不能推断为实拍。`source` 写库编号及创作依据、工具及描述、或原作页；实录/原始记录另写 `basis`。`production_note` 可选，只写工程备注。`at/end` 是成片秒数，默认整场；视频 `clip_in` 是原素材秒数，默认 0，按原速检查。变速/裁切先留原件与处理记录，核对实际映射。
- 网上取回的文件随附 `文件名.扩展名.source.json`；下载命令自动保存。其他获准来源记录 `source_url / artist / license / license_url / sha256`；署名许可另填 `rights_note` 说明署名位置、改动与授权依据。不要因站点名称推定原作许可。
- `scout` 轻量筛查部分嵌入式生成标识，`ai-indicated` 是需要复查的线索，不是证书鉴定。无标识不等于实拍。查原件、内容凭证、来源与项目记录，有矛盾先查清。`verify` 对文件和声明做一致性检查，不能判断语义、法律许可、是否混入模板抬头或遮挡。最后必须回看 MP4 实帧，按分镜修正，交付来源表，不把未采用的候选列为已用。

```bash
# check 只读，不联网、不写报告。unique_files 按取得渠道统计已用文件，每个渠道按内容去重。
# verify 在同样的检查后生成工程内的来源表。
python3 scripts/visuals.py check "$PROJECT/storyboard.json"
python3 scripts/visuals.py verify "$PROJECT/storyboard.json" --out "$PROJECT/素材"
```

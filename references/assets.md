# 真实素材：什么时候放、从哪来、怎么展示

遇到产品演示或具体步骤，可以直接放真实录屏、界面截图或网页截图，用小窗或演示舞台呈现。

## 1. 触发：哪些句子要放真实素材

下列内容先查原文、原件或真实操作。用能读清关键内容的片段，必要时局部放大。
- 讲**怎么用**某个工具 / 网站 / 软件（教程、操作步骤、“打开…点击…”）。
- 展示**具体页面或产品界面**（“仓库页”“飞书妙记的转写页面”“后台数据”）。
- 提到**可验证的事实来源**（官方公告、文档、规则页、榜单、数据）——放截图当证据。

来源留在项目记录，不在片上加任何小标签。见[代码场景](scenes.md)。

## 2. 依口播选取来源

整片默认先按[主动取材与制作](visual-production.md)批量分流，`find` 只用脱敏的公开词做候选检索。以下是单独换词、原作取回和实录步骤。一般场景查过仍不合用才考虑原创。缺少一手依据时保留缺项，不能转成虚构举证。

- **用户自己的画面。** 培训现场、客户案例和本人操作先看项目投放。设置 `VANTAGE_MEDIA_ROOT` 或提供素材库路径（默认 `./素材库`）。可用 `python3 scripts/asset_index.py --pending` 查看新投放，处理后再用 `python3 scripts/asset_index.py --search "主体 动作 场景"` 搜索，选中的片段复制到工程。没有本地库时，在 [补镜流程](visual-production.md) 中将索引参数设为 `-`。
- **互联网通用画面。** 讲机房、设备、制造、自然、人群或行业场景时，本地缺合适镜头时，Agent 主动在 Wikimedia Commons 等公开来源找照片或视频。用口播提炼检索词，优先使用能看见的主体与动作，换同义词和中英文再选。候选有文件页、预览、作者、尺寸、时长和许可。需要移动过程就看视频片段，需要说明对象细节可以选图片。
- **特定事实或操作。** 讲具体公告、数字或产品功能时，去该机构原文或当前真实界面。网页操作复用 `scripts/record_web.mjs`、页面截图用动作 `shot`、桌面用 `scripts/record_app.sh`。需要登录本人账号、内部数据或未公开现场素材且库中缺失时，把缺项汇总给用户，其他镜头继续制作。

在动效升级技能目录运行。搜索只列候选，下载时由 Agent 传入选中的真实文件编号。

```bash
python3 scripts/web_visuals.py search --kind video "computer lab" --limit 5
python3 scripts/web_visuals.py search --kind image "server rack" --limit 5
python3 scripts/web_visuals.py fetch "$PAGE_ID" --dest "$PROJECT/public/assets/web"
```

默认入选有明确 CC0 或公有领域标记的作品，使用 Commons 官方接口，无需密钥。项目明确采用署名素材时，在搜索和下载两步都加 `--allow-attribution`，可选 CC BY。以发布时实际可见的片尾或平台简介承接署名，列作品名、作者或指定署名、原作链接、许可链接和实际改动。各作品许可见其文件页。[官方 API](https://commons.wikimedia.org/wiki/Commons:API) · [文件复用说明](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)

下载工具核对原件文件指纹并试解码，保存媒体与同名 `.source.json`。长视频可在 fetch 时加 `--max-height 1080` 取 Commons 已发布的合适尺寸转码，凭证会同时保留原件和实际采用版本，核验转码的宽高、时长及本地哈希。服务端限流时按 Retry-After 等待，其他分镜可继续。选用前打开原图或实际片段核对语义和构图，用工程相对路径引用，来源清单记录该凭证和采用区间。通用机房画面可以交代行业环境；涉及具体客户或特定企业时，镜头要有该主体的真实证据。没有合适结果时可换关键词、换媒介或用真人配示意图。Commons 暂时限流或缺少合适实拍时，可直接按同一画面任务换到 Internet Archive 的 stock_footage 馆藏。先看检索结果和作品视频清单，再下载其中一个镜头。该入口同样逐件复核开放许可、保留 `.source.json`。需要公开署名时三个命令都传 `--allow-attribution`。

```bash
python3 scripts/archive_visuals.py search "bus stop"
python3 scripts/archive_visuals.py files BusStopInMyDandenongAustralia
python3 scripts/archive_visuals.py fetch BusStopInMyDandenongAustralia BusStop2012.mp4 --dest "$PROJECT/public/assets/web"
```

已有 Pexels／Pixabay API 凭据的项目也可从这些来源筛选素材。不要将凭据写入分镜、素材记录或仓库。

## 3. Agent 实录规范

- **只录工具本身**：网页用无头浏览器视口；桌面软件只录该窗口矩形，录前开勿扰、置顶窗口、关闭无关标签页。
- **按口播节奏写动作脚本**：先算这段口播有几秒，再安排滚动、点击、输入的时间（例：GitHub 样片 7 秒内完成浏览 → 点 Code → 复制链接）。首个页面在开录前加载好，不录白屏。
- **节奏**：鼠标移动 0.5–0.9 秒带缓动；点击后停 0.4–1 秒让结果出现；输入 12 字/秒左右。
- **隐私检查**：录完抽帧检查有没有账号名、邮箱、手机号、私人文件名；有就重录或打码。
- **记录来源**：每段素材在项目 `assets/SOURCES.md` 记一行（网址、录制时间、谁录的、用途）。
- 已知限制：无头浏览器录屏是 1280×800 原始分辨率，推近超过 2 倍会略软；桌面录屏会录到该区域内弹出的任何东西。

## 4. 展示（`components/media.js`）

| 形态 | 组件 | 何时用 |
|---|---|---|
| 素材小窗（PiP） | `MU.media.window` + `video`/`image` | 素材第一次出现：从相关图标/对象“弹出”，保留素材本身，不加标题栏、网址或来源标贴；真人在角落时放画面中上部。 |
| 演示舞台 | 小窗放大 + `steps` + `stepsSync` + `cursor` + `autoZoom` | 讲操作步骤时：放大光标＋点击波纹，跟随点击推近到按钮/结果，结束拉回全景。 |
| 证据截图卡 | `MU.media.window`（image）或 `MU.hudCard` + 截图 | 规则页、公告、数据表；放大需要读的那一行。长截图用 `autoZoom`/位移慢速滚动。 |
| 跨章承接 | 让同一个主体、动作或声音引出下一段 | 不添加顶栏、章节小标或进度条。 |

规则：
- 素材窗出现时，背景图形退到 5–10% 不透明度，焦点只有一个。
- 素材窗大小：9:16 宽 900–1000px；16:9 宽 1100–1400px（人物在一侧时放另一侧）。
- 光标和点击都来自真实录制的 `events.json`，不手动编造点击位置。
- 素材窗不压字幕安全区，不盖人物的脸。

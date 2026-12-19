# Character Asset Card · 人物资产卡 Skill

把人物参考照制作成可复用的六宫格资产卡：**每格独立新生图，整套实际看图复检，再以原像素拼合完整PNG**。

本仓库专门维护可安装 Skill、提示词参考、拼合与像素校验脚本。具体人物制作、原始参考和私人记录留在使用方项目。

## 默认六宫格

| 正面 | 侧面 | 背面 |
|---|---|---|
| 01 正面头部 | 02 侧面头部 | 03 背面头部 |
| 04 正面身体 | 05 侧面身体 | 06 背面身体 |

- 上排是1:1紧凑头部近照：头顶至下巴约占图高80%，完整保留头部与自然脖子，底部只带少量肩根和衣领，减少胸肩占比。
- 下排默认是2:3竖幅全身参考：从完整头顶到完整鞋底全部入画，头顶留约1%–3%空隙、鞋底下方少量地面，身体占画面高度约90%以上，双臂自然垂于体侧。默认下排不传 body 白模。
- 旧“上边界切脖子、头部在画外”的下排改为显式可选方案 `--body-layout neck-crop`，属高风险：多个图像模型反复在顶部1%–3%漏出下巴、唇或后脑发际；风险证据与降级阶梯见 [六宫格模板](skills/character-asset-card/references/six-grid-template.md)。
- 三列两排上下画框等宽，只留六个编号/视图短标签。卡面不加大标题、版本、比例或制作说明。
- 每格分别生成，默认不编辑旧图、不从整张多宫格裁出假原图。身体候选生成后先用 `inspect_output_framing.py` 查看顶部/底部放大条与余量报告，复检发现问题时只定向重生相关格子。
- 完整卡和六张采用原图共同保留；PNG无损、原图1:1整数坐标置入。技术检查与人物相似度/观感验收分别记录。

用户明确要四视图时，仍支持“头部肩颈近照＋正侧背完整全身”；复杂版按需增加表情、服装或配饰模块。详情见 [SKILL.md](skills/character-asset-card/SKILL.md)。

## 六宫格案例

| 老马 · 便服无字黑T紧身牛仔裤 | 老黄 · 黑皮衣 |
|---|---|
| [![老马 · 便服无字黑T紧身牛仔裤六宫格](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/elon-casual--card.png)](examples/elon-casual/README.md) | [![老黄 · 黑皮衣六宫格](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/jensen-black-leather--card.png)](examples/jensen-black-leather/README.md) |
| [整卡PNG](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/elon-casual--card.png) · [六张原图](examples/elon-casual/README.md) | [整卡PNG](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/jensen-black-leather--card.png) · [六张原图](examples/jensen-black-leather/README.md) |

| 奥特曼 · 黑西装 | 达里奥 · 深蓝开领西装 |
|---|---|
| [![奥特曼 · 黑西装六宫格](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/sam-black-suit--card.png)](examples/sam-black-suit/README.md) | [![达里奥 · 深蓝开领西装六宫格](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/dario-open-collar--card.png)](examples/dario-open-collar/README.md) |
| [整卡PNG](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/sam-black-suit--card.png) · [六张原图](examples/sam-black-suit/README.md) | [整卡PNG](https://github.com/GaryLauLGY/character-asset-card/releases/download/examples-2026-11-06-six-grid/dario-open-collar--card.png) · [六张原图](examples/dario-open-collar/README.md) |
[浏览四套案例与原图](examples/README.md) · [原始PNG下载](https://github.com/GaryLauLGY/character-asset-card/releases/tag/examples-2026-11-06-six-grid) · [素材使用说明](examples/USAGE.md)

> 以上四套为 2026-11 旧默认（下排颈部截断、头部在画外）留档样例，原样保留不改写；新制作默认使用下排全身。

## 内置白模构图参考

Skill随附六张原生PNG，见 [参考目录与SHA](skills/character-asset-card/assets/framing/manifest.json)。上排三张 `head-*.png` 为紧凑头部特写白模，保留自然脖子与少量衣领，逐格实际传入。下排默认全身不传白模（`body_default: full`）：旧 `body-*.png` 收在清单的 `legacy_neck_crop` 下，仅当显式 `--body-layout neck-crop` 时传入，避免把“无头/截颈”先验带进默认全身格；生成前检查会拒绝默认布局夹带 legacy 白模。侧面统一为整个人转满90度，头、颈、肩胸与骨盆同向。

[正面头部](skills/character-asset-card/assets/framing/head-front.png) · [侧面头部](skills/character-asset-card/assets/framing/head-left.png) · [背面头部](skills/character-asset-card/assets/framing/head-back.png)

六宫格每次先用 [单视角请求准备器](skills/character-asset-card/scripts/prepare_six_grid_request.py) 写出本格参数，再用 [生成前检查脚本](skills/character-asset-card/scripts/check_framing_reference.py) 核对单主体／唯一视角、已知歧义、布局冲突和真实白模输入。背视图明确“纯背面、相机在人物正后方”，其他视角、整卡排版和制作备注不进入本次提示词。步骤见 [单次请求模板](skills/character-asset-card/references/prompt-and-record.md)。旧的无单主体开头请求需先重新准备；历史实际请求原样保留，不自动重跑。

下排默认全身格首轮使用正向全身取景句（完整头顶至完整鞋底、头顶上方约1%–3%空隙），提示词不写“头部在画外／不得出现头部／上边界切颈部”等旧截断句——默认布局下检查脚本会直接拒绝这些冲突和 legacy 白模；只有显式 `--body-layout neck-crop` 才使用旧方案（准备与检查两步带同一标志）。无论哪种布局，生成后都要运行 [输出取景检查脚本](skills/character-asset-card/scripts/inspect_output_framing.py)：

```bash
python3 skills/character-asset-card/scripts/inspect_output_framing.py 候选图.png --layout full --out-dir 复检预览目录
```

脚本只读候选图，输出 `<名称>_top_band.jpg`（顶部8%放大）、`<名称>_bottom_band.jpg`、`<名称>_full_preview.jpg` 和 `framing_report.json`（按边框泛洪估计顶部/底部/左右余量与主体占高，超过阈值返回退出码1）。余量是启发式，柔边、地面阴影与复杂背景可能带来误差，必须实际打开放大条确认；默认全身格要求顶部只有背景与完整头顶、鞋底完整且不贴边，旧 neck-crop 格要求顶部只出现颈段皮肤且完全没有头部碎片。报告与放大条随制作记录留档。

## 安装

将 `skills/character-asset-card` 复制到目标项目的 `.agents/skills/`。已有同名Skill时先比较，保留本地修改。

```bash
git clone https://github.com/GaryLauLGY/character-asset-card.git
mkdir -p /path/to/your-project/.agents/skills
cp -R character-asset-card/skills/character-asset-card /path/to/your-project/.agents/skills/
```

生图需要宿主实际提供支持参考图的图像工具；本仓库不捆绑模型、API或凭据。没有工具时只能准备构图、提示词和记录，不能伪造成图。

## 使用

> 使用 $character-asset-card，根据我的身份与服装参考分别生成六张新图。上排正侧背为1:1头部肩颈近照，下排为完整头顶至鞋底的2:3全身参考。上下等宽，只留编号和视图标签，原像素拼合并保留全部原图。

详细构图与参考职责见 [六宫格模板](skills/character-asset-card/references/six-grid-template.md)；生成后按 [AI一致性复检](skills/character-asset-card/references/consistency-review.md) 对照整套图片。未见的背面或鞋履细节标为设计补全，不把低清参考推定当精确还原。

## 原像素等宽拼合

只加画布，不缩放、拉伸、裁切、调色或重采样原图。例如头部1254×1254、身体1024×1536时，身体两侧各补115像素背景，上下外框同宽，原始1024×1536区域完全不变。实际尺寸按输出核对，不依赖提示词中的请求值。

```bash
python3 -m pip install -r requirements.txt
python3 skills/character-asset-card/scripts/compose_six_grid.py 01_正面头部.png 02_侧面头部.png 03_背面头部.png 04_正面身体.png 05_侧面身体.png 06_背面身体.png --output 完整卡.png --mapping 像素区域映射.json
python3 skills/character-asset-card/scripts/verify_native_pixels.py 完整卡.png 像素区域映射.json --report 原像素校验.json
```

脚本自动查找macOS/Linux中文字体；其他环境用 `--font` 指定字体。默认补边复制外侧背景像素，边缘含主体时加 `--padding neutral`。已有输出不会被覆盖。校验逐通道比较六个原图区域，不把文件大小、PNG后缀或几倍导出当画质证明。

## 只取当前版本

已有资产库使用 [当前采用索引](skills/character-asset-card/references/current-selection.md) 按人物和造型取图；[取图脚本](skills/character-asset-card/scripts/find_current_asset.py) 验证路径与SHA，歧义或缺文件时报错。用户授权清旧版本后，将退役卡移出可选库并同步管理入口，保住当前采用原图，不重建旧卡兼容链接。

## 目录与维护

```text
skills/character-asset-card/  可安装Skill与脚本
examples/                    四套当前六宫格案例与原图下载清单
AGENTS.md                    本仓库维护边界与检查要求
```

可安装源码以本仓库的 `skills/character-asset-card/` 为准。使用方的安装副本按需要比较同步，不将私人项目路径或素材复制进公开源码。

- [构图与提示词记录](skills/character-asset-card/references/prompt-and-record.md)
- [通用制作及映射示例](skills/character-asset-card/references/project-examples.md)
- [输出取景放大条与余量检查](skills/character-asset-card/scripts/inspect_output_framing.py)
- [原像素拼合脚本](skills/character-asset-card/scripts/compose_six_grid.py)
- [逐像素校验脚本](skills/character-asset-card/scripts/verify_native_pixels.py)

代码与文档采用 [MIT License](LICENSE)；案例图片另见[素材使用说明](examples/USAGE.md)。

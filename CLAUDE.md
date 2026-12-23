<!-- ryantey2003 · project rules for Claude Code -->
# Ryanzzy 贸易库 · 加密网站（项目规则）

本仓库是**公开**的 GitHub Pages 网站：https://ryanzy21.github.io/ryanzzy-trade/ 。和知识库 https://ryanzy21.github.io/ryanzzy-research/ 、成本库 https://ryanzy21.github.io/ryanzzy-cost/ 是三个互相联动的网址。网站主人 Ryan 不熟悉终端和 git，**跟他说话用中文，一次只给一个命令，说明做什么、看到什么算成功**。

完整架构、同步流程在私有仓库 `RyanZY21/smm-library_ryantey2003` 的 `CLAUDE.md`；本库的数据由那边的 `tools/build_trade_lib_ryantey2003.py` 生成。

## 文件

| 路径 | 内容 |
|---|---|
| `index.html` | 整个网站，**由 `tools/assemble_ryantey2003.py` 生成，不要手改** |
| `tools/app_ryantey2003.src.html` | 贸易库自己的页面（首页、产品、产品 × 国家、国家、公司、平台、数据说明），改页面改这个文件 |
| `tools/assemble_ryantey2003.py` | `python3 tools/assemble_ryantey2003.py <ryanzzy-research 目录>`：从知识库 `index.html` 抄样式、解密、Excel（XL2003）和腾道 / GTT 贸易情报平台（`tiMake`），填进 `.src.html` 的 `/*@@CSS@@*/` 等标记，写出 `index.html`。知识库这几部分改了，重跑一次 |
| `assets/world_ryantey2003.json` | 世界地图（和知识库同一份） |
| `data/key_ryantey2003.json` | 用密码包好的数据钥匙，和知识库同一份内容（没有原始钥匙 `k`） |
| `data/lib_ryantey2003.enc` | 贸易库汇总：JSON → gzip → AES-GCM（格式见私有仓库 builder 开头） |
| `data/page_trade-tendata_ryantey2003.enc`、`page_trade-gtt_ryantey2003.enc` | 两个贸易情报平台的数据（和知识库同一份明文，同一把钥匙） |
| `tests/test_site_ryantey2003.py` | 浏览器测试，用 `tests/fixtures_ryantey2003/` 的假数据和测试密码，不碰 `data/` |
| `.github/workflows/site-test_ryantey2003.yml` | 每次推送自动跑测试 |

**数据在哪**（2026-12-16 改）：每小时同步只能推知识库仓库，所以贸易数据写在 `ryanzzy-research` 的 `data/trade/`（`lib_ryantey2003.enc`、`page_trade-*.enc`），钥匙文件用知识库的 `data/key_ryantey2003.json`。页面打开时先探 `../ryanzzy-research/data/trade/`（`BASE_READY`），有就用它；没有才用本仓库的 `data/`（上线当天手工生成的一版，不再更新）。测试 `test_reads_data_from_the_knowledge_repository`。开工前先 `git pull`。

## 必须遵守

1. **这个仓库是公开的。** 只能放网页代码和加密后的数据。原始钥匙 `k`、明文汇总、mirror.json 都不能提交。提交前 `git diff --cached` 看一眼。
2. **水印**：文件名和代码里带 `ryantey2003`，页面看得见的文字里不出现。
3. **Ryan 让改的，直接上线**：测试全过、确认没有钥匙和明文，就推 `main`，然后告诉他改了什么。
4. **改完先跑测试**：`python3 -m unittest discover -s tests -v`。
5. **主色是深青绿**（2026-12-23，Ryan 要三个库一眼能分清）：样式从知识库抄，`.src.html` 里 `<style>` 开头的 `:root` 把蓝色改成青绿（浅色 `#0B6672`，深色 `#63CBD3`），左栏和首页横幅 `#0A3A42`（`color-scheme:dark`，里面的颜色自动取深色那套）。产品颜色 `PCOL`、涨跌红绿不变。次要文字对比度约 7:1，不要调浅。

## 三个库怎么连（约定，不要改）

- 产品 id：silicon 工业硅、poly 多晶硅、wafer 硅片、cell 电池片、module 组件、aux 辅材、inverter 逆变器、ore 锂矿、lithium 锂盐、material 电池材料、battery 锂电池（私有仓库 `dims/products_ryantey2003.json`）。国家 ISO 三位代码（`dims/countries_ryantey2003.json`），公司短名（`dims/companies_ryantey2003.json`）。
- 贸易库：`#/p/<产品>`、`#/p/<产品>/<ISO3>`、`#/c/<ISO3>`、`#/co/<公司>`，`?m=YYYY-MM` 指定月份；另有 `#/c`、`#/co` 总表、`#/x/gtt[/<产品>]`、`#/x/tendata[/<产品>]` 平台、`#/about` 数据说明。
- 成本库：`#/p/<产品>`、`#/p/<产品>/<ISO3>`（到岸成本）。知识库：`#/n/<环节>`、`#/e/<条目>`、`#/g/<ISO3>`、`#/f/c/<A股代码>`、`#/x/<来源>/<产品>`。网址写在 `LIBS`。
- 登录共用：同一个钥匙文件、同一个「记住」键 `rz2003-research-key`，在任一库勾过「在这台设备记住」，另外两个直接进；解锁后还写本标签页的 `sessionStorage` `rz2003-session-key`（同样格式），所以没勾「记住」时在同一标签里切库也不用重输（先试它，再试「记住」）；三个库之间的链接都在同一标签打开；主题键 `rz2003-theme` 共用，另一个标签页切换时这里跟着变。侧栏最上面是三个库的切换。

## 页面

- 首页：11 个产品卡（GTT 有的 7 个：中国出口最新月金额、环比、同比、前三大目的地；工业硅、辅材、锂矿、电池材料用 SMM 海关数据的第一组月度出口序列），出口目的地世界地图（七类产品近 12 个月合计），前 15 大目的地。
- 产品页：四个数字、出口金额柱图、单价线、前 15 大目的地（链到产品 × 国家、成本库到岸成本）、目的地地图、全球主要进口国（各国自己报的进口与其中来自中国）、中国主要出口企业（腾道）、SMM 海关数据、相关贸易政策（链到知识库条目）。
- 产品 × 国家：中国出口到该国走势和单价、该国自己报的进口（来自中国 / 其他）、出口到该国的企业、SMM 分国别序列、该国政策（欧盟政策也算给欧盟成员国）。
- 国家页：各产品出口到该国、按产品堆叠的月度柱图、出口到该国的企业、政策。公司页：月度出口（按产品）、分产品、发货国、分目的地；有 A 股代码的链到知识库财报。
- 品目分组（2026-12-16，Ryan：「分品目-环节，光伏-子项，锂-子项」）：国家、公司都按「光伏 → 多晶硅…逆变器」「锂 → 锂矿、锂盐（碳酸锂 / 氢氧化锂 / 硫酸锂）、电池材料、锂电池」分组带小计（`GROUPS`、`groupedRows`）。`#/c`「国家对比」、`#/co`「公司对比」是对比表（`cmpTable`）：`?ch=pv|li` 只看一条链并展开子项，`?s=<列>` 按该列排序。锂盐子项的数据键是 `lithium/<HS6>`（builder 的 `HS2SUB`）。
- 每页「导出 Excel」，每张表上方也有。
- 图（2026-12-23 重画，Ryan：「走势图画的实在是有点太难看了」）：`RZPLOT`（折线，和成本库 index.html 里同一段，改一处要改两处）、`barChart`（月度柱，单序列时往月浅、最新完整月实色并标数，数据未齐的月更浅）。图在页面放好以后按实际宽度画（`plotBox` 占位、`drawPlots()`），窗口变化重画；鼠标或手指移到图上显示当月全部数值。腾道 / GTT 平台的图仍是知识库那套。

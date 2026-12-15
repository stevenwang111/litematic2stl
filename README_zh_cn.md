# Litematica 转 STL

将 Minecraft Litematica 原理图转换为可用于 3D 打印的 STL 文件，并附带实时 3D 预览。

## 功能特性

- **转换** `.litematic` / `.schematic` / `.schem` 文件为二进制 `.stl` 格式（含旧版 WorldEdit 创世神蓝图）
- **预览** 在交互式 3D 查看器中预览模型（旋转 / 缩放 / 平移）
- **三种显示模式** – 纯色 / 方块色（一种方块一种颜色）/ MC 贴图（还原游戏内材质）
- **彩色导出** – 导出带颜色的 `.3mf` 文件（3D 打印彩色打印的事实标准）
- **支撑检查** – 自动找出**浮空**（与地面不连通）和**悬垂**（下方是空气）的方块，
  <br>面板开关控制半透明高亮，可透视模型
- **分层切片** – 右侧竖向双滑杆设定 Y 层闭区间，只显示该范围内的层，便于逐层观察内部结构
- **高级导出** – 只导出闭区间 `[a, b]` 内的所有层（STL / 3MF），默认吸附到热床
- **导出比例可调** – 「每方块毫米数」在面板中设置并写入 `config.ini`，
  STL 与 3MF 同时生效，面板实时换算打印尺寸（例如 690 × 560 × 570 mm）
- **渲染设置面板** – 材质粗糙度、金属度、曝光、环境光 / 主光 / 补光 / 轮廓光强度、阴影、网格、地面、线框，全部实时可调
- **Minecraft 资源自动识别** – 指定 `.minecraft` 目录或客户端 jar，自动识别材质包与贴图
- **主题配色** – 查看器支持深色与浅色模式
- **模型信息** – 面数、顶点数、包围盒尺寸、材质数
- **拖放支持** – 直接将 `.stl` 文件拖入查看器
- **打开已有 STL 文件** – 加载并查看任意 `.stl` 文件

## 工作原理

本工程由两部分组成：

- **后端**（`server.py`）– 一个 Flask 服务器，使用 `litemapy` 读取 Litematica 原理图文件、`schematic_io.py` 读取 WorldEdit 蓝图，将可识别的方块转换为三角面片网格，并输出二进制 STL 文件。
- **前端**（`static/`）– 基于 Three.js 的 3D 查看器，在浏览器中渲染 STL，支持完整的光照、阴影和轨道控制。

### 支持的方块

方块几何全部对齐 **Minecraft 官方客户端模型**（`blockstates/*.json` + `models/block/*.json`），因此所有朝向、半层、转角组合都与游戏内完全一致。

| 类别                | 几何形状                                                     |
|---------------------|--------------------------------------------------------------|
| 完整方块（约 526 种） | 立方体（1×1×1）                                             |
| 台阶（约 82 种）      | 半台阶（下半 / 上半 / 双层）                                 |
| 楼梯（约 58 种）      | 楼梯几何，带朝向、半层和转角形状（直行 / 内角 / 外角），共 40 种组合 |
| 墙体（约 26 种）      | 中心立柱 + 按连接方向生成的面板                             |
| 栅栏（约 17 种）      | 中心立柱 + 按连接方向生成的横臂                             |
| 栅栏门（12 种）       | 门框（关闭 / 开启）                                         |
| 玻璃板 / 铁栏（38 种） | 细立柱 + 按连接方向生成的面板                              |
| 门（21 种）           | 门扇（含左右铰链与开合状态）                                 |
| 活板门（21 种）       | 水平盖板（上 / 下 / 开启）                                   |
| 地毯（25 种）         | 1/16 高的薄层                                                |

约 340 种装饰性方块（火把、藤蔓、告示牌、按钮、活塞等）会被跳过 —— 它们没有实体碰撞形状，不适合 3D 打印。

几何数据来源：

- `stairs_geometry.py` – 楼梯模型与 40 种变体的旋转参数
- `block_geometry.py` – 方块 ID 到几何类别的映射

两者均由 Minecraft 1.21.11 客户端 jar 中的官方模型自动生成。

### WorldEdit 蓝图（`.schematic` / `.schem`）

上传按钮同样接受旧版 WorldEdit / 创世神蓝图的两种布局，按 NBT 根结构自动区分，不看扩展名：

| 布局 | 来源 | 存储方式 |
|------|------|----------|
| 经典（classic） | MCEdit / WorldEdit ≤ 6，Minecraft ≤ 1.12 | `Blocks` 数字 ID 字节数组 + `Data` 元数据字节数组（可带 `AddBlocks` 高位半字节） |
| Sponge v1/v2/v3 | WorldEdit 7+ / FAWE，也常写作 `.schem` | `Palette` 状态字符串 + `BlockData` 变长整数流（v3 嵌在 `Blocks` 里） |

经典 ID 表（`legacy_blocks.py`，1682 条）取自 WorldEdit 的 `legacy.json`（同为 GPL-3.0），
是 Minecraft 官方扁平化数据的再发布，因此**朝向不用猜**：楼梯的 facing/half、台阶的
上下、原木与石英柱的轴向、门的 facing/hinge/open、活板门的上下开合、羊毛/陶瓦的颜色
一步到位。旧格式没存的两样东西在这里重建：

- **栅栏 / 玻璃板 / 墙的连接方向**：按邻居是否为实心立方体或同类细方块计算四边
- **楼梯的拐角形状**始终是 `shape=straight`（原版运行时按相邻楼梯推导，经典蓝图与
  Sponge v2 都不存），四分之一转角楼梯看起来会像直梯

体积保护：单次请求超过 **3000 万格**或 **150 万非空方块**会被拒绝并返回 HTTP 413
`{"error":"schematic_too_large","cells":…,"blocks":…,"maxCells":…,"maxBlocks":…}`，
界面弹出提示，不会卡死服务或拖垮标签页。请求带 `layer_min` / `layer_max` 时按所选闭区间
计体积，经典格式只解码这一段（Sponge 的变长整数流不能随机访问，体积判定按整图）。

### 兼容转换工具产出的 litematic

很多人手里没有原始 `.litematic`，只有旧版 WorldEdit 的 `.schematic` 蓝图，于是先用
第三方工具（MCSTools / WorldEdit / 网页转换器）转成 litematic 再拖进来。这类文件
**格式合法**，但会省略写入方认为"空"的区域列表（最常见是 `PendingBlockTicks`、
`PendingFluidTicks`），而 `litemapy` 读这两个键时不做存在性判断，直接抛
`KeyError: 'PendingBlockTicks'`，一个方块都还没解析就失败。

`litematic_compat.py` 在交给 `litemapy` 之前补上缺失的空列表（"没有待处理刻"本来
就等于空列表），并把转换器照抄的旧方块名改成现代名（例如 `grass_path` →
`dirt_path`，否则现代客户端 jar 里没有对应模型，整块会被静默丢弃）。

一个限制需要知道：转换只能搬运方块 ID，**元数据里记录的朝向会丢失**，所以这类蓝图
里的楼梯、栅栏、墙、门会全部回到默认朝向（楼梯全朝北、栅栏互不连接）。要保留朝向，
请直接用 Litematica 导出 `.litematic`，而不是从 `.schematic` 转换。

### 超大蓝图

网格量随方块数线性增长：约 50 万方块 ≈ 620 万三角形 ≈ 600MB 顶点数据。这类模型仍能
预览（本机 30 秒内加载完成，可正常切片、导出），为此做了两处取舍：

- 三角形缓冲用 `array('f')` 存放并按字节写出，50 万方块构建时的峰值内存从约 5GB
  降到 700MB 以下（此前用 Python `list` 存浮点，每个浮点 32 字节）
- 只有 ≤200 万三角形才在加载后顺手缓存 STL；更大的模型点"下载 STL"时才现场生成，
  否则加载时间要翻倍、还要在浏览器里常驻几百 MB 的 Blob

### 关于颜色

STL 格式本身只存储几何数据，不携带颜色。**3MF** 格式支持每个三角面绑定颜色材质，
因此彩色导出走 3MF：

- **MC 贴图模式** – 从 Minecraft 客户端 jar / 材质包运行时提取原版贴图，
  按官方模型的逐面 UV 还原游戏内外观。运行时动态提取，仓库本身不携带任何贴图。
- **方块色模式** – 每种方块取其贴图的平均色（被 biome 染色的方块如草地、树叶，
  使用代表性 tint 颜色而非灰度贴图的平均值）。
- **纯色模式** – 整个模型使用同一种颜色。

贴图分辨率默认缩放到 16×16，可在设置面板切换为不缩放（使用原始分辨率）。

> **关于切片器兼容性**：3MF 按标准写入 `basematerials` + 逐三角面 `pid`/`p1`。
> PrusaSlicer / OrcaSlicer 会按材质拆分；**Bambu Studio 会忽略逐面材质**，
> 导入后整个模型作为单个对象、全部使用 1 号耗材（色彩保留在材质定义里，
> 但需要手动分配）。几何本身完全可切片，实测可正常生成 G-code。

## 环境要求

- Python 3.8+
- Flask
- litemapy
- Pillow（贴图处理，可选安装）

## 安装

```bash
pip install flask litemapy pillow
```

## 使用方法

```bash
python server.py
```

打开浏览器并访问 `http://localhost:8080`。

- 点击 **上传 Litematic** 选择 `.litematic` 文件 – 文件将被转换并在查看器中显示。
- 点击 **打开 STL** 加载已有 `.stl` 文件进行预览。
- 点击 **下载 STL** / **下载 3MF** 保存转换后的文件。
- 点击 **渲染设置** 打开设置面板，切换显示模式并调整光照与材质参数。
- 将 `.stl` 文件直接拖放到画布上。

### 配置 Minecraft 资源

在设置面板的 **Minecraft 资源** 区域填入 `.minecraft` 目录（如 `D:\minecraft\.minecraft`）
或直接指定客户端 jar 路径，然后点击 **保存**。配置写入项目根目录的 `config.ini` 供下次复用。

设置面板会自动列出该目录下的材质包供选择，贴图分辨率可选 16×16 / 32×32 / 不缩放。

### 导出单位（导出比例）

STL 与 3MF 都按 **毫米** 输出，`config.ini` 中的 `export.unit_mm`（设置面板「导出 → 每方块尺寸 (mm)」）
控制 1 个 Minecraft 方块对应多少毫米，默认 10mm（1 个方块 ≈ 现实 1 米，即 1:100）。

修改后点「应用并重新导出」：配置写入 `config.ini`，同时重新生成 STL，
保证「下载 STL」拿到的是新比例的文件（否则缓存里还是旧比例的）。面板会实时显示打印尺寸。

### 支撑检查

空心建筑、树冠、屋顶内部下方都是空气，直接打印会塌。面板「支撑检查」区域提供：

- **浮空**（红色）：与模型最底层不连通的方块，打印机无法从任何方向建起
- **悬垂**（橙色）：与地面连通，但正下方一格是空气，需要支撑材料或桥接

高亮使用 `depthTest: false` 的半透明面片，**可以透过模型看到内部**；悬垂只绘制暴露的
那个底面（打印机真正需要支撑的表面），浮空绘制整块。
检测在后端与网格生成同一趟完成（`support_check.py`），结果随 `mesh.bin` 以二进制尾部追加，
不增加解析开销。

### 分层切片与分层导出

模型加载后，视口右侧会出现一条贯穿画面的竖向滑杆（Minecraft 的 Y 轴 = 画面中的竖直轴）：

- 上下两个滑杆设定一个**闭区间** `[低层, 高层]`，滑杆旁实时显示 `Y 12 – 45 · 34 层`
- 拖动两个滑杆改变边界，拖动中间色带整体平移，点击轨道空白处跳转最近的边界，双击轨道或点 ⟳ 恢复全部层
- 区间外的方块直接不绘制；网格/地面会跟着移动到切片底面上，切片看起来像放在平台上，而不是悬空

后端生成网格时**按 Y 层顺序输出三角形**，因此"显示第 a–b 层"只是 `geometry.setDrawRange()`
挪一段区间，拖动时不重建网格、不请求后端。支撑高亮同样按层记录区间，一起被裁剪。

面板 **高级导出** 区域与滑杆共享同一个区间（所见即所导出）：

- 起始 / 结束层 Y 可直接输入，改完立即同步到视口
- **导出该范围 STL / 3MF** 只输出 `[a, b]` 闭区间内的所有层，文件名带 `_y{a}-{b}` 后缀
- 区间内没有方块时返回 `400 {"error":"empty_layer_range"}`

默认 **吸附热床**：导出时把最低层移到 Y=0。否则中间层段会带着原始高度悬在空中，
切片软件会把平台判成空的（`no object fully inside plate`）。取消勾选可保留原始坐标。

### API 接口

**POST** `/convert` – 上传原理图（`.litematic` / `.schematic` / `.schem`）并返回二进制 `.stl` 响应。

- 请求：`multipart/form-data`，字段名为 `file`
- 可选：`layer_min` / `layer_max` 为闭区间层范围，`seat=0` 关闭吸附热床（默认吸附）
- 响应：`application/octet-stream`（二进制 STL，单位毫米）

**POST** `/api/mesh` – 上传原理图并返回带材质与 UV 的网格 zip。

- 请求：`multipart/form-data`，字段名为 `file`
- 响应：`application/zip`，内含 `mesh.bin`（顶点/法线/UV/面索引 + 支撑标记）与 `atlas.png`（贴图图集）
- `mesh.bin` 尾部可选追加：`uint32 条数` + 每条 `int32 x, y, z, kind`（kind 0=浮空，1=悬垂）
- 头部 JSON 含 `layers: [[y, 三角形数], ...]`（按 Y 升序）与 `layerRange: [最低层, 最高层]`

**POST** `/api/export/3mf` – 上传原理图并返回彩色 `.3mf` 文件。

- 请求：`multipart/form-data`，字段名为 `file`
- 可选：`layer_min` / `layer_max` / `seat=0`，含义同上
- 响应：`application/octet-stream`（3MF，单位毫米，含逐面颜色材质）

**GET** `/api/config` – 读取当前配置（`config.ini`）。

**POST** `/api/config` – 写入配置，JSON body 形如：

```json
{
  "minecraft": { "path": "D:/minecraft/.minecraft", "resourcepack": "", "texture_size": "16" },
  "export": { "unit_mm": "10" }
}
```

## 项目结构

```
litematic2stl/
├── server.py              # Flask 后端 – 路由与 STL 转换
├── config_store.py        # config.ini 读写
├── render_service.py      # 贴图图集、带材质网格构建、3MF 导出
├── mc_textures.py         # Minecraft 模型/贴图解析器（jar + 材质包）
├── model_geometry.py      # 官方模型 → 逐面几何 + UV
├── mesh_builder.py        # 网格二进制编码
├── litematic_compat.py    # 宽松的 litematic 读取（兼容转换工具产出）
├── schematic_io.py        # WorldEdit 蓝图读取（经典数字 ID / Sponge 调色板）
├── legacy_blocks.py       # 旧版 id:meta → 现代方块状态表（1682 条）
├── threemf.py             # 3MF 彩色导出
├── support_check.py       # 浮空 / 悬垂方块检测
├── block_geometry.py      # 方块 ID → 几何类别
├── stairs_geometry.py     # 楼梯模型与旋转参数
├── static/
│   ├── index.html         # 3D 查看器 UI
│   ├── css/style.css
│   └── js/
│       ├── app.js         # Three.js 查看器应用
│       └── i18n.js        # 中英文案
└── config.ini             # 运行时配置（自动生成）
```

## 待办事项
- [x] 修复光照与阴影问题（开放完整渲染设置面板）
- [x] 支持更多方块（现覆盖约 98% 的常见建筑方块）
- [x] 修复体积计算问题（修正了立方体顶面法向绕序，体积偏差由 -67% 降至 0）
- [x] 彩色渲染与彩色导出（MC 贴图 / 方块色 / 纯色三种模式，3MF 彩色导出）
- [x] 支撑检查（浮空 / 悬垂高亮，可透视）
- [x] 导出比例（每方块毫米数）在界面可设并持久化
- [ ] 贴图打包进导出文件（3MF 支持内嵌贴图，目前为纯色材质）
- [ ] 半透明方块单独成网格（玻璃 / 树叶目前按不透明渲染）

## 关于 STEP 导出（已评估，未实现）

Bambu Studio 确实自带 OpenCASCADE（`TKSTEP.dll` / `TKXDESTEP.dll`），能读 STEP，
官方也推荐 CAD 模型走 STEP。但对本工具**没有收益**：

- STEP 是 B-rep 格式，几何必须是解析曲面。体素模型没有解析曲面，只能退化成
  `FACETED_BREP`（每个面 N 个点 + 平面 + 环），按本项目的面数估算单个模型就是
  **50–90 MB 纯文本**（同样内容的 3MF 只有 2.3 MB），OCC 导入还需重新缝合、三角化，
  耗时以分钟计。
- STEP 的价值在于「可编辑、可再布尔运算」。Minecraft 建筑拆成 18 万个平面片后，
  在 CAD 里既不可读也不可编辑，没人会那样改。
- 打印端真正的要求是**网格干净**，而不是格式是不是 STEP。本项目导出的 3MF 在
  Bambu Studio 里实测 `edges_fixed=0 / degenerate_facets=0 / backwards_edges=0`
  （零修复），已能直接切片出 G-code。

如果将来真要支持，正确做法是按连通体导出「每方块一个实体」，只对小模型（<5000 方块）
开放，并且依赖 OCP/OCC（为 Web 服务引入 100MB+ 原生库）。当前性价比不成立。


## Credits

- **[Three.js](https://threejs.org/)** by [mrdoob](https://github.com/mrdoob) and contributors  
  Licensed under the MIT License.  
  Copyright © 2010-2026 three.js authors.

- **[litemapy](https://github.com/SmylerMC/litemapy)** by [SmylerMC](https://github.com/SmylerMC) and contributors  
  Licensed under the GPL-3.0 License.  

- **[vue3-mcpixelart](https://github.com/TgkRuobin/vue3-mcpixelart)** by [TgkRuobin](https://github.com/TgkRuobin) 
  - Inspired the web preview page.

- **旧版方块映射数据** 来自 [WorldEdit](https://github.com/EngineHub/WorldEdit) 的
  `legacy.json`（GPL-3.0），由 Minecraft 官方扁平化数据生成。

特别感谢开源社区的宝贵见解。

## 动机
我一直对 3D 建模和 3D 打印很感兴趣，但像 Blender 这样的专业工具学习曲线陡峭，令人望而却步。而 Minecraft 是我非常熟悉的游戏——它的方块式建造直观、简单又充满乐趣。于是我想到：为什么不把 Minecraft 当作我的"建模软件"，然后将这些建造转换为标准的 STL 格式用于 3D 打印呢？这个工具正是源于这个想法——它让我绕过复杂的建模软件，用我已经熟悉的方式将创意变为现实。（其实我没有3D打印机，如果生成的模型打印有问题，请自行调节，或者提交issue）

## AI 使用声明

本项目广泛使用了 AI 工具。

- **主要工具**：DeepSeek
- **使用范围**：绝大多数前端代码（HTML、CSS、JavaScript）最初由 AI 生成，因为我不是 JavaScript 专家。部分后端 Python 代码也由 AI 生成。
- **人工验证**：所有 AI 生成的代码均已经过人工审查、测试并在目标环境中验证其正确性。

我坚信AI使用应该透明公开，也鼓励其他人这样做。如果你使用 AI 辅助你的贡献，请按照我们的贡献指南进行披露。

## 许可协议

GPL-3.0 license

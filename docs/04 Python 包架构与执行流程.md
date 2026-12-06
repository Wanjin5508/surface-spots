---
title: Python 包架构与执行流程
aliases:
  - Python Package Architecture
tags:
  - python
  - architecture
  - cli
status: maintained
updated: 2026-06-23
---

# Python 包架构与执行流程

导航：[[docs/03 参数调优与结果验证|上一篇]] | [[项目技术文档|首页]] | [[docs/05 pyproject 与 Python 构建系统|下一篇]]

## 1. 模块边界

当前架构按数据变换阶段拆分：

```mermaid
flowchart LR
    TXT[(TXT)] --> IO[io.py]
    IO --> Surface[SurfaceMap]
    Surface --> Detection[detection.py]
    Config[DetectionConfig] --> Detection
    Detection --> Result[DetectionResult]
    Result --> Outputs[outputs.py]
    Outputs --> CSV[(CSV)]
    Outputs --> PNG[(PNG)]
    CLI[cli.py] --> IO
    CLI --> Detection
    CLI --> Outputs
```

### `io.py`

职责：外部文件格式到内部领域模型。

- 识别元数据与表头。
- 解析浮点表格。
- 验证规则网格。
- 构造 `SurfaceMap`。

它不负责检测，也不负责绘图。这样可以独立测试错误输入。

### `detection.py`

职责：纯计算核心。

- 输入 `SurfaceMap + DetectionConfig`。
- 输出 `DetectionResult`。
- 不读取命令行，不决定输出文件名。

这是最容易复用的层：Notebook、CLI、API 或 Pyodide 都应直接调用它。

### `outputs.py`

职责：把领域结果序列化为用户产物。

- CSV 是机器可读结果。
- 直方图是统计摘要。
- 叠加图是人工质量检查。

`matplotlib.use("Agg")` 选择无图形界面的渲染后端，使服务器和 CI 也能保存 PNG。

### `cli.py`

职责：适配命令行协议。

- 把字符串参数转换为类型。
- 构造 `DetectionConfig`。
- 编排读取、检测、输出。
- 把预期错误转为退出码 2。

CLI 不是算法层。未来增加 Web API 时，不应通过子进程调用 CLI，而应直接调用 Python API。

CLI 的完整开发教程、参数设计、退出码约定、批处理方式和工业产品定位见 [[docs/10 Python CLI 开发教程]]。

## 2. 领域数据对象

### 为什么使用 dataclass

`SurfaceMap`、`DetectionConfig`、`Peak`、`DetectionResult` 都是结构化记录。`@dataclass(frozen=True)` 提供：

- 自动生成构造器和可读表示。
- 类型标注作为接口文档。
- `frozen=True` 防止引用者意外修改字段绑定。

注意：冻结 dataclass 不会让内部 NumPy 数组变成只读；`surface.z[...] = ...` 仍可能修改数组内容。真正不可变需要设置数组 `writeable=False` 或复制边界。

## 3. 公共 API 与私有实现

`src/surface_spots/__init__.py` 重导出：

```python
from surface_spots import (
    DetectionConfig,
    DetectionResult,
    Peak,
    SurfaceMap,
    detect_spots,
    read_surface_txt,
)
```

以下划线开头的 `_robust_location_scale`、`_remove_small_components` 等属于模块内部实现，不承诺向用户保持兼容。

这与 TypeScript 中 `export`/非 `export` 的意图类似，但 Python 下划线主要是约定，不是运行时强制访问控制。

## 4. 两个入口如何工作

### 安装后的命令

`pyproject.toml`：

```toml
[project.scripts]
surface-spots = "surface_spots.cli:main"
```

安装工具会在环境的可执行目录生成一个小包装脚本。用户执行：

```bash
surface-spots --help
```

实际调用 `surface_spots.cli.main()`。

### 模块入口

`__main__.py` 允许：

```bash
python -m surface_spots --help
```

Python 会寻找并执行 `surface_spots/__main__.py`。这条路径不依赖 console script 名称，调试时很有用。

## 5. 为什么 outputs 延迟导入

`cli.py` 在 `run()` 内部导入绘图输出：

```python
def run(args):
    from .outputs import write_detection_overlay, write_histogram, write_peaks_csv
```

这样 `surface-spots --help` 不需要初始化 Matplotlib 和字体缓存。它体现一条通用原则：重型可选能力尽量在真正需要时加载。

TypeScript/Node.js 中对应手段包括动态 `import()`、按路由 lazy loading 或 bundler code splitting。

## 6. src layout 的意义

包代码位于 `src/surface_spots`，而不是仓库根目录的 `surface_spots`：

```text
repo/
├── pyproject.toml
└── src/
    └── surface_spots/
```

好处：

1. 在仓库根目录运行测试时，不会偶然导入未安装的源码目录。
2. 测试更接近用户从环境中导入安装包的行为。
3. 构建工具必须明确发现并打包 `src` 下的包，减少把根目录杂项误打包的风险。

当前配置：

```toml
[tool.setuptools.packages.find]
where = ["src"]
```

TypeScript 也常用 `src/`，但原因略有不同：`tsconfig.json` 的 `rootDir`/`outDir` 控制编译输入输出结构，而 Python 的 src layout 主要解决导入与打包边界。

## 7. 依赖方向

良好的依赖方向是：

```text
cli -> io, detection, outputs
outputs -> io, detection
detection -> io
io -> numpy
```

核心层不应反向依赖 CLI。若 `detection.py` 开始读取 `sys.argv`，Web、测试和库调用都会被命令行细节污染。

## 8. 错误边界

`SurfaceFormatError` 表示用户可理解的输入格式错误。CLI 捕获：

```python
(FileNotFoundError, SurfaceFormatError, ValueError)
```

并返回 2。未预料的程序错误不应被宽泛的 `except Exception` 吞掉，否则 CI 和开发者只能看到“失败”，看不到堆栈。

建议未来建立更明确的错误层次：

```text
SurfaceSpotsError
├── SurfaceFormatError
├── DetectionParameterError
└── OutputError
```

## 9. 可扩展架构

未来新增 API 或 Web 适配层：

```mermaid
flowchart TD
    Core[io + detection + outputs]
    CLI[CLI adapter] --> Core
    API[FastAPI adapter] --> Core
    Web[Pyodide web adapter] --> Core
    Notebook[Notebook adapter] --> Core
```

这类结构常称为“核心逻辑 + 多个适配器”。不需要为了使用架构名词而引入复杂框架，关键是保持核心不依赖传输协议。

## 对比思考

> [!question] Python 包与 Node.js package 是同一个“包”概念吗？

都承担命名、依赖和分发职责，但运行时布局不同。Python distribution 安装后把 import package 放入 `site-packages`；npm package 通常完整放入 `node_modules/<name>`。Python distribution 名可以是 `surface-spots`，import package 则是合法标识符 `surface_spots`；npm package 名本身通常也是导入解析名。

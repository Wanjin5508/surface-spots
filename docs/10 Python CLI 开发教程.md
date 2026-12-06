---
title: Python CLI 开发教程
aliases:
  - Python Command Line Interface Tutorial
  - CLI 开发教程
tags:
  - python
  - cli
  - packaging
  - product-engineering
status: maintained
updated: 2026-06-23
---

# Python CLI 开发教程

导航：[[docs/09 术语表与官方资料|上一篇]] | [[项目技术文档|首页]]

## 1. 先定义 CLI 在本项目中的角色

CLI 是 **Command Line Interface**，也就是命令行接口。它不是算法本身，而是把用户在*终端输入的字符串*转换成*程序内部对象*，然后调用核心逻辑。

当前项目的核心目标是：

```text
TXT 扫描数据 -> 检测亮斑 -> 提取每个亮斑最高原始 Z -> CSV + 直方图 + 检测叠加图
```

CLI 的目标是把这个流程变成一个稳定命令：

```bash
surface-spots 144+12-1.txt --output-dir results
```

这个命令背后的职责分层是：

```mermaid
flowchart LR
    User[用户终端] --> CLI[cli.py]
    CLI --> Parser[argparse 参数解析]
    Parser --> Config[DetectionConfig]
    CLI --> IO[read_surface_txt]
    CLI --> Detect[detect_spots]
    CLI --> Outputs[CSV/PNG 输出]
    Outputs --> Files[结果文件]
```

> [!important] CLI 是适配器，不是业务核心
> `cli.py` 负责命令行协议；`detection.py` 负责材料数据算法。成熟工程中必须把这两层分开，否则以后增加 Web API、GUI、批处理服务或 Pyodide 前端时，只能复用一段脆弱的子进程调用。

## 2. 当前项目的 CLI 文件在哪里

相关文件：

```text
src/surface_spots/
├── __main__.py      # 支持 python -m surface_spots
├── cli.py           # 命令行适配层
├── io.py            # TXT 解析
├── detection.py     # 检测算法
└── outputs.py       # CSV/PNG 输出
```

项目配置：

```toml
[project.scripts]
surface-spots = "surface_spots.cli:main"
```

这行配置的含义是：安装本包时，Python 安装工具会生成一个名为 `surface-spots` 的命令；用户运行该命令时，实际调用 `surface_spots.cli.main()`。

等价的 Node.js 概念是：

```json
{
  "bin": {
    "surface-spots": "./dist/cli.js"
  }
}
```

但 Node CLI 的目标文件通常还要包含：

```javascript
#!/usr/bin/env node
```

Python 的 console script wrapper 由安装工具生成，因此当前项目不需要在 `cli.py` 顶部写 shebang。

## 3. 两种启动方式

### 3.1 安装后的正式命令

开发安装：

```bash
python -m pip install -e .
```

运行：

```bash
surface-spots --help
surface-spots 144+12-1.txt --output-dir results
```

这种方式最接近最终用户体验。只要用户的环境中安装了本包，命令就可以在任意工作目录调用。

### 3.2 模块入口

未安装时，也可以在仓库根目录运行：

```bash
PYTHONPATH=src python -m surface_spots --help
```

它依赖：

```python
from .cli import main

raise SystemExit(main())
```

`python -m surface_spots` 会执行 `surface_spots/__main__.py`。这条路径适合开发调试，也适合排查 console script wrapper 是否异常。

## 4. 命令设计：先设计用户协议

不要一上来写 `argparse`，先写用户要输入什么、得到什么。

当前命令协议：

```bash
surface-spots INPUT [OPTIONS]
```

最重要的输入是一个位置参数：

```text
INPUT：扫描仪 TXT 文件
```

重要输出：

```text
<prefix>_peaks.csv
<prefix>_histogram.png
<prefix>_detections.png
```

常用参数：

| 参数 | 类型 | 作用 | 当前默认 |
|---|---:|---|---:|
| `--output-dir` | 路径 | 输出目录 | 当前目录 |
| `--prefix` | 字符串 | 输出文件名前缀 | 输入文件名 stem |
| `--background-sigma` | float | 局部背景尺度 | 35.0 |
| `--threshold-k` | float | 鲁棒阈值系数 | 1.8 |
| `--threshold` | float | 手动残差阈值 | 未设置 |
| `--min-area` | int | 候选亮斑最小面积 | 9 |
| `--marker-sigma` | float | marker 检测平滑尺度 | 4.0 |
| `--marker-prominence` | float | marker 最小突出高度 | 未设置 |
| `--marker-prominence-factor` | float | 自动突出高度系数 | 0.65 |
| `--histogram-value` | choice | 直方图绘制值 | `corrected` |
| `--bins` | int | 直方图 bin 数 | 20 |
| `--dpi` | int | 图片分辨率 | 180 |
| `--no-overlay` | flag | 不生成检测叠加图 | false |

> [!tip] 好 CLI 的参数不是越多越好
> 参数应该暴露稳定的业务决策点。内部实现细节不应随手暴露，否则后续算法重构会被旧参数锁死。

## 5. argparse：把字符串转换为结构化参数

当前项目使用标准库 `argparse`：

```python
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="surface-spots",
        description="Extract the brightest Z pixel from every spot in an X/Y/Z surface scan.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Scanner TXT file")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path.cwd(), help="Output directory")
    parser.add_argument("--prefix", help="Output filename prefix (default: input filename stem)")
    ...
    return parser
```

这里有几个值得保留的设计：

1. `prog="surface-spots"` 让 help 输出与真实命令一致。
2. `ArgumentDefaultsHelpFormatter` 自动显示默认值，降低文档维护成本。
3. `type=Path`、`type=float`、`type=int` 在解析期完成基础转换。
4. `choices=("corrected", "raw")` 限制直方图值，避免用户传入任意字符串。
5. `action="store_true"` 表达布尔开关，不需要用户写 `--no-overlay true`。

### Python 与 Node.js 对照

| 需求 | Python 当前做法 | Node.js 常见做法 |
|---|---|---|
| 标准库解析 | `argparse` | Node 标准库能力较弱 |
| 常用第三方 | Typer、Click | Commander、Yargs、Oclif |
| 类型转换 | `type=float` | 通常由库或手写转换 |
| help 输出 | `argparse` 自动生成 | CLI 框架自动生成 |
| 入口声明 | `[project.scripts]` | `package.json.bin` |

当前项目规模不需要引入 Click/Typer。`argparse` 足够稳定，并且减少了额外运行依赖。

## 6. main 与 run 分离

当前结构：

```python
def run(args: argparse.Namespace) -> list[Path]:
    ...


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args)
    except (FileNotFoundError, SurfaceFormatError, ValueError) as exc:
        print(f"surface-spots: error: {exc}", file=sys.stderr)
        return 2
    return 0
```

这个拆分很关键：

| 函数 | 职责 | 是否关心退出码 |
|---|---|---|
| `build_parser()` | 定义命令协议 | 否 |
| `run(args)` | 执行业务流程 | 否 |
| `main(argv)` | 解析参数、捕获预期错误、返回退出码 | 是 |

为什么 `main(argv=None)` 要接受 `argv`？

因为测试时可以直接调用：

```python
exit_code = main(["144+12-1.txt", "-o", "results"])
```

如果在 `main()` 内部直接读 `sys.argv` 且不允许传参，测试就必须启动子进程，成本更高。

> [!note] `run()` 返回输出路径
> 当前 `run()` 返回 `list[Path]`，这使它不只是“打印一些东西”，而是能被上层调用者检查输出结果。以后增加集成测试时，可以验证这些路径是否存在。

## 7. CLI 如何调用核心算法

当前 `run()` 的关键流程：

```python
surface = read_surface_txt(args.input)
config = DetectionConfig(
    background_sigma=args.background_sigma,
    threshold_k=args.threshold_k,
    threshold=args.threshold,
    min_area=args.min_area,
    marker_sigma=args.marker_sigma,
    marker_prominence=args.marker_prominence,
    marker_prominence_factor=args.marker_prominence_factor,
)
result = detect_spots(surface, config)
```

这体现了一个好的 CLI 设计：

```text
终端字符串 -> argparse Namespace -> 领域配置 DetectionConfig -> 核心函数 detect_spots
```

不要让 `detect_spots()` 自己读取命令行参数。否则它会变成只能在终端环境下使用的函数，Notebook、测试、Web 服务和 Pyodide 都会被迫模拟命令行。

## 8. 输出命名是一种接口契约

当前输出路径：

```python
prefix = args.prefix or args.input.stem
output_dir = args.output_dir.expanduser().resolve()
csv_path = write_peaks_csv(output_dir / f"{prefix}_peaks.csv", surface, result)
histogram_path = write_histogram(output_dir / f"{prefix}_histogram.png", ...)
```

这不是简单的文件名拼接，而是用户可依赖的契约：

```text
输入：144+12-1.txt
默认输出：
  144+12-1_peaks.csv
  144+12-1_histogram.png
  144+12-1_detections.png
```

用户可以在脚本中依赖这个规则：

```bash
surface-spots 144+12-1.txt -o results
python downstream_analysis.py results/144+12-1_peaks.csv
```

因此成熟项目中不要轻易修改默认输出命名。必须修改时，应提供迁移期或版本说明。

## 9. stdout、stderr 与退出码

当前成功时打印：

```text
Input: ...
Grid: ...
Residual threshold: ...
Marker prominence: ...
Detected spots: ...
Wrote: ...
```

失败时打印到 `stderr`：

```python
print(f"surface-spots: error: {exc}", file=sys.stderr)
return 2
```

推荐约定：

| 场景 | 输出位置 | 退出码 |
|---|---|---:|
| 成功摘要 | stdout | 0 |
| 用户输入错误、文件格式错误、参数无效 | stderr | 2 |
| 未预料程序错误 | stderr + traceback | 非 0 |

当前代码捕获：

```python
(FileNotFoundError, SurfaceFormatError, ValueError)
```

这比 `except Exception` 更好。宽泛捕获会把真正的 bug 伪装成普通用户错误，CI 和开发者都难以定位。

> [!warning] 退出码是机器接口
> 人看的是错误消息，脚本看的是退出码。成熟 CLI 必须让 shell、CI、批处理系统能通过退出码判断成功或失败。

## 10. 延迟导入：让 help 足够轻

当前 `run()` 内部导入输出函数：

```python
def run(args: argparse.Namespace) -> list[Path]:
    from .outputs import write_detection_overlay, write_histogram, write_peaks_csv
```

原因：`outputs.py` 会使用 Matplotlib。Matplotlib 初始化可能较慢，还可能触发字体缓存。用户只是执行：

```bash
surface-spots --help
```

这时不应该承担绘图库初始化成本。

这对应 Node.js 中的：

```javascript
const { heavyFunction } = await import("./heavy-module.js");
```

原则是：CLI 启动路径越轻，用户体验越好，自动补全和帮助查询也更稳定。

## 11. 参数设计要考虑科学含义

当前项目不是通用图片找点工具，而是材料扫描数据分析工具。参数名必须和算法含义对应。

例如：

```bash
surface-spots 2-1.txt -o results \
  --prefix 2-1_tuned \
  --threshold-k 6.5 \
  --min-area 80 \
  --marker-prominence 0.3
```

这组参数表达：

| 参数 | 调整方向 | 科学含义 |
|---|---|---|
| `--threshold-k 6.5` | 提高候选阈值 | 排除背景起伏和条纹噪声 |
| `--min-area 80` | 提高最小面积 | 排除小面积非样本区域 |
| `--marker-prominence 0.3` | 控制拆分敏感度 | 防止一个候选区被微弱起伏拆成多个样本 |

如果参数叫 `--magic 6.5` 或 `--filter-level 80`，用户无法建立调参直觉。成熟 CLI 的参数名应该帮助用户形成正确模型。

## 12. 为批处理设计命令

CLI 的优势之一是可组合。比如批量处理当前目录所有 TXT：

```bash
for f in *.txt; do
  surface-spots "$f" -o results --threshold-k 6.5 --min-area 80 --marker-prominence 0.3
done
```

或者只生成 CSV 和直方图：

```bash
surface-spots 2-1.txt -o results --no-overlay
```

成熟 CLI 应额外考虑：

- 输入路径包含空格时，文档示例应使用引号。
- 输出目录不存在时，是自动创建还是报错；当前由输出层处理。
- 多文件输入时，是循环调用单文件命令，还是 CLI 内建 batch 模式。
- 参数很多时，是否支持配置文件，如 `--config params.toml`。

> [!note] 当前边界
> 现阶段 `surface-spots` 是单文件 CLI。批处理可以由 shell、Makefile、Snakemake、Nextflow 或 Python 脚本编排。只有当批处理规则稳定后，才值得把多文件模式内建进 CLI。

## 13. 测试 CLI：不要只测试算法

当前测试主要覆盖 TXT 解析和检测算法：

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

下一步应补 CLI 集成测试。一个合理测试是：

```python
def test_cli_writes_expected_files(self) -> None:
    with tempfile.TemporaryDirectory() as directory:
        input_path = Path(directory) / "surface.txt"
        output_dir = Path(directory) / "out"
        input_path.write_text(SYNTHETIC_SURFACE_TEXT, encoding="utf-8")

        exit_code = main([
            str(input_path),
            "-o",
            str(output_dir),
            "--threshold",
            "0.5",
            "--min-area",
            "1",
        ])

        self.assertEqual(exit_code, 0)
        self.assertTrue((output_dir / "surface_peaks.csv").exists())
        self.assertTrue((output_dir / "surface_histogram.png").exists())
        self.assertTrue((output_dir / "surface_detections.png").exists())
```

还应测试失败路径：

```python
def test_cli_returns_2_for_missing_input(self) -> None:
    exit_code = main(["missing.txt"])
    self.assertEqual(exit_code, 2)
```

如果要测试安装后的真实命令，可以用子进程：

```python
subprocess.run(
    ["surface-spots", str(input_path), "-o", str(output_dir)],
    check=True,
    capture_output=True,
    text=True,
)
```

子进程测试更接近用户环境，但更慢，也更依赖当前环境是否已安装 console script。单元测试优先直接调用 `main(argv)`，发布前再补少量子进程测试。

## 14. CLI 的能力边界

CLI 很强，但它不是所有交互问题的答案。

### 14.1 CLI 擅长什么

| 场景 | 为什么适合 CLI |
|---|---|
| 本地科研数据处理 | 用户已有文件，结果也是文件 |
| 批处理 | shell/CI/HPC 调度器容易调用 |
| 可复现分析 | 命令、版本、参数可以记录 |
| 管道组合 | 可以接入 Makefile、Snakemake、Nextflow |
| 离线环境 | 不依赖浏览器或服务器 |
| 低成本分发 | wheel/PyPI/pipx 即可安装 |
| 自动化质量检查 | 退出码和文件产物适合 CI |

本项目就是典型 CLI 适用场景：输入是 TXT 文件，输出是 CSV/PNG 文件，中间没有强交互需求。

### 14.2 CLI 不擅长什么

| 场景 | CLI 的问题 | 更合适形态 |
|---|---|---|
| 人工框选、交互修正亮斑 | 终端缺少图形交互 | GUI/Web 应用 |
| 多用户共享任务队列 | 终端进程没有用户、权限和队列模型 | Web 服务 + 数据库 + worker |
| 参数实时预览 | 反复跑命令成本高 | Notebook、Web UI、桌面应用 |
| 浏览器直接运行 | 普通 Python CLI 不能在 GitHub Pages 服务器端执行 | Pyodide 或 JS 前端 |
| 大规模生产调度 | 单次命令缺少任务状态、重试和审计系统 | Workflow engine |
| 权限、账号、审计 | CLI 本身没有身份系统 | 平台服务 |
| 对非技术用户交付 | 安装 Python 环境可能成为门槛 | 桌面安装包或 Web 产品 |

> [!warning] CLI 不是产品体验的终点
> CLI 可以是成熟产品的一部分，但很少独自承担完整工业产品。它缺少权限、任务状态、交互式纠错、中心化审计和多人协作能力。

## 15. CLI 在成熟工业级产品中的定位

成熟工业级产品通常不是“一个 CLI 脚本”，而是多层系统：

```mermaid
flowchart TD
    Core[核心算法库 surface_spots] --> CLI[本地/运维 CLI]
    Core --> API[服务端 API]
    Core --> Worker[批处理 worker]
    API --> Web[Web UI]
    Worker --> Storage[对象存储/数据库]
    CLI --> Files[本地文件系统]
```

在这种结构中，CLI 的定位通常有四类。

### 15.1 研发与科学家的工作入口

科研用户可以直接运行：

```bash
surface-spots sample.txt -o results --threshold-k 6.5 --min-area 80
```

这适合快速验证算法、处理少量实验文件、复现实验结果。

### 15.2 生产流水线中的可执行步骤

CI 或 workflow engine 可以调用：

```bash
surface-spots "$INPUT" -o "$OUTPUT_DIR" --prefix "$RUN_ID"
```

此时 CLI 是 pipeline step。它的输入输出必须稳定，退出码必须可靠，日志必须能被机器收集。

### 15.3 运维和诊断工具

工业系统中即使已有 Web 服务，也常保留 CLI：

```bash
surface-spots inspect input.txt
surface-spots validate input.txt
surface-spots version
```

这类命令帮助运维或开发者在服务器上排查数据格式、依赖版本、参数配置。

当前项目还没有子命令，但未来如果能力变多，可以从单命令：

```bash
surface-spots input.txt
```

演进为：

```bash
surface-spots detect input.txt
surface-spots validate input.txt
surface-spots describe input.txt
```

### 15.4 API 与 UI 的参考实现

CLI 很适合作为“最薄的端到端路径”。如果 CLI 的流程清晰，Web API 可以复用同样的核心：

```python
surface = read_surface_txt(path)
result = detect_spots(surface, config)
write_peaks_csv(...)
```

成熟工程中不应该让 Web 服务调用：

```python
subprocess.run(["surface-spots", ...])
```

除非这是明确的隔离策略。更常见的做法是 API 层直接调用 Python 函数，以获得更好的错误处理、类型约束、性能和测试能力。

## 16. 工业级 CLI 还缺哪些能力

当前 `surface-spots` 已经是可用 CLI，但还不是工业级 CLI。补齐方向如下：

| 能力 | 当前状态 | 工业级要求 |
|---|---|---|
| 版本输出 | 未提供 | `surface-spots --version` |
| 机器可读日志 | 未提供 | `--json` 或结构化日志 |
| 运行清单 | 未提供 | 保存输入 hash、版本、参数、时间 |
| 参数配置文件 | 未提供 | `--config params.toml` |
| dry-run | 未提供 | 只验证输入和参数，不写结果 |
| 覆盖策略 | 隐式覆盖风险需确认 | `--overwrite` / 默认拒绝覆盖 |
| 多文件批处理 | shell 外部编排 | 内建 batch 或推荐 workflow |
| 进度条 | 未提供 | 大文件时显示阶段和耗时 |
| 性能指标 | 未提供 | 记录网格大小、内存、耗时 |
| 插件机制 | 未提供 | 允许替换检测策略或输出格式 |
| 稳定错误码 | 只有 0/2 | 按错误类别细分或文档化 |

其中最应该优先做的是 `--write-manifest`。它直接提高科研可复现性。

示例 manifest：

```json
{
  "tool": "surface-spots",
  "version": "0.1.0",
  "input_path": "2-1.txt",
  "input_sha256": "...",
  "parameters": {
    "background_sigma": 35.0,
    "threshold_k": 6.5,
    "min_area": 80,
    "marker_prominence": 0.3
  },
  "outputs": [
    "results/2-1_tuned_peaks.csv",
    "results/2-1_tuned_histogram.png",
    "results/2-1_tuned_detections.png"
  ]
}
```

## 17. 何时从 argparse 迁移到 Click/Typer

当前项目继续使用 `argparse` 是合理的。只有出现以下情况才值得迁移：

- 子命令很多，如 `detect`、`validate`、`batch`、`benchmark`、`report`。
- 参数分组复杂，需要更好的 help 排版。
- 需要 shell 自动补全。
- 希望用类型注解生成命令参数。
- 命令之间有大量共享选项和上下文对象。

迁移成本包括：

- 新增运行依赖。
- 修改 help 输出和错误格式。
- 测试可能需要重写。
- 用户脚本可能依赖旧错误消息或参数行为。

所以成熟工程不是追求“更流行的 CLI 框架”，而是在复杂度真的超过标准库后再迁移。

## 18. CLI 设计检查清单

开发或修改 `surface-spots` CLI 时，逐项检查：

- [ ] 这个参数是否代表稳定业务概念，而不是临时内部变量？
- [ ] 默认值是否能被 `--help` 清楚展示？
- [ ] 输入错误是否返回非 0 退出码？
- [ ] 错误消息是否写到 stderr？
- [ ] 输出文件名是否稳定、可预测？
- [ ] 核心算法是否仍能在不经过 CLI 的情况下被导入调用？
- [ ] `--help` 是否足够快，是否避免加载重型依赖？
- [ ] 参数变化是否同步更新 [[docs/03 参数调优与结果验证]]？
- [ ] 输出契约变化是否同步更新 README 和本文档？
- [ ] 是否有至少一个端到端测试覆盖真实输出文件？

## 19. 学习练习

按难度递增：

1. 给 CLI 增加 `--version`，版本来自包元数据，而不是手写字符串。
2. 增加 `--write-manifest`，保存输入文件 hash、参数、输出路径和版本。
3. 增加 CLI 集成测试，验证输出 CSV 与 PNG 存在。
4. 增加 `--json`，让成功摘要以 JSON 输出，方便脚本读取。
5. 设计 `surface-spots validate input.txt` 子命令，只检查 TXT 格式和网格结构。
6. 设计 `surface-spots batch inputs/*.txt -o results`，并明确失败一个文件时是否继续处理后续文件。

> [!question] 为什么先做 `--write-manifest` 而不是先做 Web UI？
> 因为 manifest 直接强化当前 CLI 的核心价值：可复现、可审计、可自动化。Web UI 解决的是交互体验，但不会自动解决结果可追踪性。

## 20. 本章结论

`surface-spots` 当前的 CLI 是一个合理的科研工程入口：结构清晰、依赖核心 API、参数能表达算法含义、输出适合批处理。它的能力边界也很明确：适合文件型、本地型、自动化型任务；不适合承担多用户平台、图形交互、任务队列和权限审计。

成熟工业级产品中，CLI 的最佳定位通常是：

```text
核心算法库的一个稳定适配器
生产流水线的一个可执行步骤
研发和运维的一个诊断入口
API/UI 的端到端参考实现
```

只要保持这个定位，CLI 就能在项目早期提供高效率，在项目成熟后继续作为可靠基础设施存在。

---
title: pyproject 与 Python 构建系统
aliases:
  - Python Build System
  - pyproject.toml
tags:
  - python
  - packaging
  - setuptools
  - pyproject
status: maintained
updated: 2026-06-22
---

# pyproject 与 Python 构建系统

导航：[[docs/04 Python 包架构与执行流程|上一篇]] | [[项目技术文档|首页]] | [[docs/06 测试构建与发布|下一篇]]

## 1. 先区分四个角色

Python 构建术语容易混淆，先建立模型：

| 角色 | 当前项目中的实例 | 责任 |
|---|---|---|
| 项目配置 | `pyproject.toml` | 声明元数据、依赖、构建后端和工具配置 |
| build frontend | `python -m build`、pip | 创建隔离环境并请求后端构建 |
| build backend | `setuptools.build_meta` | 读取配置、发现包、生成 wheel/sdist |
| install frontend | pip | 解析依赖，把 wheel 安装进环境 |

```mermaid
flowchart LR
    Source[源码 + pyproject.toml] --> Frontend[build frontend]
    Frontend -->|PEP 517 hook| Backend[setuptools backend]
    Backend --> Sdist[.tar.gz sdist]
    Backend --> Wheel[.whl wheel]
    Wheel --> Pip[pip]
    Pip --> Site[site-packages + console script]
```

> [!important]
> `pyproject.toml` 是协议和配置的交汇点，不是一个可执行构建工具。类似地，`package.json` 也不会自己编译 TypeScript，真正执行的是 npm script 调用的 `tsc` 或 bundler。

Python Packaging User Guide 将 `[build-system]`、`[project]`、`[tool.*]` 作为三个主要配置区域，参见 [Writing your pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/)。

## 2. 逐段解释当前 pyproject.toml

### 2.1 build-system

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
```

含义：

- `requires` 是**构建时依赖**，不是用户运行算法的依赖。
- frontend 创建隔离构建环境，在其中安装 setuptools。
- `build-backend` 告诉 frontend 调用 setuptools 暴露的标准构建 hook。

构建隔离解决“构建项目之前，怎么知道该安装哪个构建工具版本”的引导问题。它也降低开发机里偶然安装的包污染构建结果的概率。

### 2.2 project 元数据

```toml
[project]
name = "surface-spots"
version = "0.1.0"
description = "Detect and measure bright spots in scanned material surface maps"
readme = "README.md"
requires-python = ">=3.10"
```

| 字段 | 作用 | 当前设计含义 |
|---|---|---|
| `name` | distribution name | pip/PyPI 使用 `surface-spots` |
| `version` | 发布版本 | 当前是早期 `0.1.0` |
| `description` | 包索引摘要 | 描述用户价值，而非内部实现 |
| `readme` | 长描述来源 | wheel 元数据和 PyPI 页面可使用 |
| `requires-python` | Python 兼容范围 | 使用了 `X | None` 等语法，最低 3.10 |

> [!note] distribution name 与 import name
> 用户安装 `pip install surface-spots`，代码导入 `import surface_spots`。连字符不是 Python 标识符，所以 distribution 与 import package 名不同是正常的。

当前缺少但正式发布通常应补充：

```toml
authors = [{ name = "...", email = "..." }]
license = "..."  # 按当前元数据规范填写 SPDX 表达式
keywords = ["materials-science", "surface-analysis", "watershed"]
classifiers = [
  "Programming Language :: Python :: 3",
  "Operating System :: OS Independent",
]

[project.urls]
Homepage = "https://github.com/<owner>/<repo>"
Issues = "https://github.com/<owner>/<repo>/issues"
```

不要在尚未选择许可证时随意填写 `MIT`。许可证决定他人复制、修改和分发代码的权利。

### 2.3 运行时依赖

```toml
dependencies = [
    "matplotlib>=3.8",
    "numpy>=1.26",
    "scikit-image>=0.22",
    "scipy>=1.11",
]
```

这些声明会进入 wheel 的 `Requires-Dist` 元数据。pip 安装本包时会解析它们。`pyproject.toml` 规范要求每一项是有效的 dependency specifier，参见 [pyproject.toml specification](https://packaging.python.org/en/latest/specifications/pyproject-toml/)。

当前只设下界，意味着未来的大版本也可能被安装。优点是生态兼容范围宽；风险是上游破坏性变化可能影响本项目。正确做法不是盲目添加很窄上界，而是：

1. CI 测试最低支持版本。
2. CI 测试当前最新版本。
3. 确认不兼容后再添加排除或上界。

### 2.4 CLI 入口

```toml
[project.scripts]
surface-spots = "surface_spots.cli:main"
```

安装时生成命令包装器。冒号左边是模块，右边是可调用对象。

它对应 npm 的：

```json
{
  "bin": {
    "surface-spots": "./dist/cli.js"
  }
}
```

Node CLI 文件通常还需要 shebang：

```javascript
#!/usr/bin/env node
```

### 2.5 setuptools 包发现

```toml
[tool.setuptools.packages.find]
where = ["src"]
```

这告诉 setuptools 从 `src/` 搜索 Python import package。`[tool.*]` 是工具私有命名空间；换用 Hatchling 或 Flit 后，这一段会变化，但 `[project]` 大部分元数据仍可保持。

## 3. 当前项目应如何区分依赖

当前所有依赖都是运行依赖。生产化后可以考虑：

```toml
[project]
dependencies = [
  "numpy>=1.26",
  "scipy>=1.11",
  "scikit-image>=0.22",
]

[project.optional-dependencies]
plot = ["matplotlib>=3.8"]
dev = [
  "build>=1",
  "pytest>=8",
  "ruff>=0.6",
  "mypy>=1.11",
  "twine>=5",
]
```

但这要求代码在未安装 Matplotlib 时仍能只输出 CSV，并让 CLI 针对缺少 `plot` extra 给出清晰错误。不能只改元数据而不改行为。

安装 extra：

```bash
python -m pip install -e '.[dev,plot]'
```

### 与 Node.js 的依赖分类对比

| Python | npm | 含义 |
|---|---|---|
| `[project].dependencies` | `dependencies` | 用户运行时所需 |
| `[project.optional-dependencies].dev` | `devDependencies` | 开发、测试、构建工具 |
| extra，如 `plot` | `optionalDependencies` 不完全等价 | 用户主动选择的能力集合 |
| 环境 marker | `os`/`cpu`/optional 等机制 | 按平台或 Python 条件安装 |

Python extra 是“请求 `package[feature]` 时增加依赖”，npm optional dependency 更强调安装失败可容忍，语义并不完全相同。

## 4. editable install 发生了什么

```bash
python -m pip install -e .
```

editable install 让环境中的包指向工作区源码，因此修改 `.py` 后通常无需重新安装。它仍会：

- 读取 `pyproject.toml`。
- 安装依赖。
- 生成 distribution metadata。
- 生成 `surface-spots` 命令。

项目里的 `src/surface_spots.egg-info/` 是 editable install/setuptools 生成的元数据缓存，不是源码，已被 `.gitignore` 忽略，不应提交。

> [!warning]
> editable install 不是发布产物。它为开发便利而存在，不能证明构建出的 wheel 包含了所有必要文件。

## 5. wheel 与 sdist

标准构建：

```bash
python -m pip install --upgrade build
python -m build
```

输出通常是：

```text
dist/
├── surface_spots-0.1.0-py3-none-any.whl
└── surface_spots-0.1.0.tar.gz
```

### wheel

- built distribution。
- 安装时主要解包，不需要再次执行完整源码构建。
- `py3-none-any` 表示纯 Python、无特定 ABI、无特定平台。
- 当前**本包本身**是纯 Python，但依赖的 NumPy/SciPy 含平台二进制 wheel。

### sdist

- source distribution。
- 包含从源码构建所需内容。
- 安装时需要可用的 build backend 和构建步骤。

PyPA 建议发布时同时提供 sdist 与 wheel，参见 [Packaging Flow](https://packaging.python.org/en/latest/flow/) 和 [Package Formats](https://packaging.python.org/en/latest/discussions/package-formats/)。

## 6. “构建”在 Python 和 TypeScript 中不同

### 当前 Python 项目

```text
.py source -> 收集文件 + 写入元数据 -> wheel
```

没有把 Python 转换为另一种语言。wheel 中仍是 `.py` 源码。构建重点是**分发封装**。

### 典型 TypeScript 项目

```text
.ts source -> 类型检查 + 转译 -> .js + .d.ts + source map
           -> npm pack -> .tgz
```

TypeScript build 同时包含**语言转换**与**分发封装**。`tsconfig.json` 的 `rootDir`、`outDir`、`target`、`module` 控制 JS 产物，参见 [TSConfig Reference](https://www.typescriptlang.org/tsconfig)。

因此：

- Python 的 `src/` 不会自动变成 `dist/` 中编译后的代码。
- TypeScript 的 `dist/` 往往是运行代码；Python 的 `dist/` 往往是安装包归档。
- 两个生态都可能使用 `dist/`，但目录语义不同。

## 7. package.json 对照示例

等价意图的 Node/TypeScript 配置可能是：

```json
{
  "name": "surface-spots",
  "version": "0.1.0",
  "type": "module",
  "engines": { "node": ">=22" },
  "bin": { "surface-spots": "./dist/cli.js" },
  "files": ["dist", "README.md"],
  "scripts": {
    "build": "tsc -p tsconfig.json",
    "test": "node --test",
    "prepack": "npm run build"
  },
  "dependencies": {},
  "devDependencies": {
    "typescript": "..."
  }
}
```

npm 的 `scripts` 是命令字典，`bin` 声明 CLI，`npm pack` 产生发布 tarball，详见 [npm package.json](https://docs.npmjs.com/files/package.json/)。Python `[project.scripts]` 只负责入口，不等价于 npm scripts；Python 项目通常用 `tox`、`nox`、`Makefile`、task runner 或直接 CI 命令组织开发任务。

## 8. 学习实验

### 实验 A：检查 wheel 内容

```bash
python -m build --wheel
python -m zipfile -l dist/surface_spots-0.1.0-py3-none-any.whl
```

观察：

- `surface_spots/*.py`
- `surface_spots-0.1.0.dist-info/METADATA`
- `entry_points.txt`
- `RECORD`

### 实验 B：在干净环境安装

```bash
python -m venv /tmp/surface-spots-check
source /tmp/surface-spots-check/bin/activate
python -m pip install dist/surface_spots-0.1.0-py3-none-any.whl
surface-spots --help
```

这个实验比 editable install 更接近真实用户。

### 实验 C：映射到 npm

```bash
npm pack --dry-run
```

对比 wheel 的文件清单与 npm tarball 的文件清单，找出“源码包”和“运行产物”的差异。


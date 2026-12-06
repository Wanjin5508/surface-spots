# surface-spots

`surface-spots` 从扫描仪导出的 `X Y Z` 表面数据中检测所有亮斑，提取每个亮斑内原始 Z 最大的像素，并输出 CSV、峰高直方图和检测叠加图。

完整的算法、Python 工程构建、部署方案及 TypeScript/Node.js 对比文档请从 [项目技术文档](项目技术文档.md) 开始阅读。该文档集可直接将项目根目录作为 Obsidian Vault 打开。

与简单连通域方法相比，本程序先扣除局部背景，再使用 H-maxima 和标记控制分水岭拆分在阈值层相连的近邻亮斑。分水岭只用于确定每个样本的归属；最终峰值始终取自未经平滑的原始 Z 数据。

## 安装

建议使用 Python 3.10 或更高版本。在项目目录中运行：

```bash
python -m pip install -e .
```

安装后会提供 `surface-spots` 命令。也可以在未安装时使用：

```bash
PYTHONPATH=src python -m surface_spots --help
```

## 使用

```bash
surface-spots 144+12-1.txt --output-dir results
```

默认生成：

- `results/144+12-1_peaks.csv`
- `results/144+12-1_histogram.png`
- `results/144+12-1_detections.png`

CSV 中的重要列：

- `peak_z_raw`：该亮斑中最亮像素的原始 Z。
- `local_background_z`：同一像素处估算的局部背景。
- `peak_height`：`peak_z_raw - local_background_z`，适合抵消随机基准面的影响。
- `peak_x`、`peak_y`：峰值像素的真实物理坐标，不是数组下标。
- `peak_row`、`peak_col`：峰值像素在扫描矩阵中的行列下标。
- `area_pixels`：分水岭分配给该样本的阈值内面积。

直方图默认绘制校正后的 `peak_height`。如需原始 Z：

```bash
surface-spots 144+12-1.txt -o results --histogram-value raw
```

## 调参

当前数据对应的默认参数是：背景尺度 35 px、MAD 阈值系数 1.8、标记平滑尺度 4 px、最小面积 9 px。常用调整如下：

```bash
# 纳入更小、更暗的候选区域
surface-spots data.txt -o results --threshold-k 1.5 --min-area 3

# 更积极地拆分相邻亮斑（值越小，拆分越多）
surface-spots data.txt -o results --marker-prominence 0.2

# 抑制一个大亮斑内部的微小高度起伏（值越大，拆分越少）
surface-spots data.txt -o results --marker-prominence 0.5
```

`--background-sigma` 应明显大于典型亮斑半径。所有参数和默认值可通过 `surface-spots --help` 查看。

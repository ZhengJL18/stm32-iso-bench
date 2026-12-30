# C20.1 · Route A 板图重建

审查对象为 [boards](../boards) 内三块板及其同名工程。电路版本 C20.1（Route A，`C18.1-AG-ISO7740` 迭代），J1 使用 PHD14，六路外设升级为独立 3 针隔离岛（≥ 1.60 mm 禁铜隔离带）。板图、布线代码及导出表统一纳入 SHA256SUMS。**台架验收完成前仍维持 HOLD。**

| 板 | 尺寸 mm | 正 / 背封装 | 段 / 通孔过孔 | ROUTE_ORDER / PASSES | 内层 | 图 |
|---|---|---|---|---|---|---|
| B1 | 80 × 60 | 153 / 47 | 1727 / 367 | `0` / `160` | GND、V33（两路隔离岛挖空） | [双面](../../docs/assets/B1_C18_1_placement.svg) |
| B2 | 70 × 50 | 77 / 0 | 477 / 156 | 固定 | GND_CTRL 与 PGND 分区、V33_CTRL 与 VM 分区 | [双面](../../docs/assets/B2_C18_1_placement.svg) |
| B3 | 80 × 60 | 147 / 65 | 1576 / 328 | `6` / `160` | GND、V33（四路隔离岛挖空） | [双面](../../docs/assets/B3_C18_1_placement.svg) |

统计含 33 个测试点、12 个安装孔和两处焊线，不等于采购件数。[装配数据](../manufacturing/README.md)按 442 个有码器件统计；B1/B3 的 `NRST` 走线均已压至 8.30 mm（原 52.22 / 46.00 mm），正面丝印落盘 `深中2华工 / 郑俊林 / 2026-12-29` 与 `C20.1 / REV1`。图中以正面左上角为原点，俯视 x 向右、y 向下。背面观察图左右镜像，标注值仍为正面坐标。图只显示外层导线、焊盘、通孔、隔离带和占位范围，点亮相关网络或检查覆铜请在 KiCad 9 中进行。

## 独立核查

从仓库根目录执行。前三项只读，第四项由原始 PCB 写回三张 SVG。最后一项用本机 KiCad 9 CLI 或 CI 固定的 9.0.9 镜像，证据写到 build/eda。

```sh
python3 hardware/src/pcb_gen_c18_1.py
python3 hardware/src/test_pcb_read.py
python3 scripts/cross_audit_all_domains.py
python3 hardware/src/render_pcb_previews.py
python3 scripts/verify_kicad.py
```

- [pcb_read.py](../src/pcb_read.py) 从板文件解析网络、器件路径、编号焊盘、实际装配面、过孔、走线、禁布区和填充多边形。核对尺寸与规则，拒绝缺少填充的平面。B2 四层禁铜区为 x = 16.50–19.50 mm，当前域边界为 16.45 与 19.55 mm。3.10 mm 为铜的水平投影间距，不能用于宣称绝缘等级或组件爬电距离。
- 46 个内存反例包括焊盘换网、背面连接器、署名挪到 F.Fab、内层/外部隔离沟侵入、次级敷铜跨仓逃逸、安装孔埋铜、图形层铜皮、安装孔错位、过孔钻到焊盘、桥臂线变细。实际 KiCad 再核对 ERC、原理图 XML、DRC、图板一致性及未连接项。在各自工程副本移除 B1/B3 的 ARM_STB 和 B2 的 FL_A 走线，要求三次都以退出码 5 拒绝，未连接非零且原理图一致。
- [报告目录](../reports/)保存分板导线长度、宽度、过孔数量及测试点。分支线段长度累计不等于端到端长度。只在有意变更板图后才运行 `python3 hardware/src/pcb_gen_c18_1.py --refresh` 并逐行复核变更。

## 从电路重建铜层

在 Linux、KiCad 9.0.2 自带 pcbnew Python 绑定、Python 3.13 和 GCC 14 下，从项目根目录执行以下命令。相同环境已从空路由结果重新求解并核对三个板文件的全部字节。不同 KiCad 补丁版本、并行填充顺序或编译器可能改变序列化。任何差异保留在 build/pcb 供检查，不会覆盖仓库板图。

```sh
/usr/bin/python3 hardware/layout/rebuild.py
# 也可只重建一块
/usr/bin/python3 hardware/layout/rebuild.py B2
```

1. board.py 使用本地库、真实 KiCad XML 引脚功能和层次路径、稳定 UUID、四层安装孔禁布区。B1、B3 的功能区代码与 place.csv 中剩余器件按各自封装**锚点**定位，B2 四通道按固定间距重复放置。
2. 先确定电源、开关节点、晶振、接触器和桥臂等连接。B2 的四组 A/B/IS 路径留在正面，不穿过孔。余下网络由 route.py 从实际连通分组生成障碍与端点。route2.cpp 在两个外层的 0.10 mm 网格上迭代消除冲突，已有铜和两侧禁布区不可穿越。所有过孔均为通孔。每次重新编译并求解。
3. 写入丝印、分割交点、重新打开板图填充各层、恢复项目设计规则并调用 KiCad。未解冲突、DRC 报错或输出不同都会退出失败。署名 TBC 必须由队伍据实更换并重新排版。
4. 仍需独立复核模拟采样、地回流、环路与串扰、温升、电流、孔径公差、工厂叠层、插头空间、装配方向和实物急停。先处理[已知阻断项](../../docs/02_BRINGUP_AND_BENCH_GATES.md)。

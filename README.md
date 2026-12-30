# ROBOMINI 2027 · C20.1 工程审查

拾取车「磐石·双翼」与固定发射架「雷隼 MK1」，电路采用 **C20.1 (C18.1-AG-ISO7740 · Route A)**。三板均已完成 C20.1 全量重布线且 KiCad 9.0.9 全等级 ERC / DRC / 未连接 / 图板一致性全零，仍在台架审查门禁中。请在当前提交的 Checks 查看 CI，默认分支的徽章不能证明分支已通过。

> **HOLD · 台架门禁（Gate 1–4）验收通过前禁止接动力电、刷入测试程序或正赛放行。** C20.1 已在图纸、PCB、SPICE、固件与机械脚本层闭环两轮红队审计（`#2–#4, #10, #12, #17–#20`）：六路外设改用分域独立隔离（断地倒灌 `< 1.3 nA`），B3 Q5 Opt C 根治开通浪涌误锁死，失联总预算压回 `437.04 ms`（距 500 ms 留足 `62.96 ms`），三板丝印落盘 `深中2华工 / 郑俊林 / 2026-12-29`。急停释放、泄放、电源回生、330 Hz 舵机边沿与实机温升均须台架实测确认。参见[台架门禁](docs/02_BRINGUP_AND_BENCH_GATES.md)与[旧版停用通知](hardware/C18_断负极停用通知.md)。

## 从哪里复核

- [复核与整改索引](docs/05_C19_FINDINGS.md)汇总 C19 33 项及 C20.1 全部红队闭环。[审计索引](AUDIT_MANIFEST.md)保留各轮编号与证据范围。
- [原理图与四层 PCB](hardware/boards/)配套[布局源码和复算命令](hardware/layout/README.md)，[BOM/CPL](hardware/manufacturing/README.md)供装配核对。B1 两片 74HC4053 经 PHD14 连接 B2（两片 ISO7740FDBQR + LTV-356T-B）；六路外置执行器改为 3 针防呆独立隔离岛（四路 6 V 大舵机用 LTV-356T-B 浅饱和 `680 Ω / 470 Ω / 1 kΩ`，两路 5 V 电调用默认低电平 ISO6720FBDR，禁铜隔离带 ≥ 1.60 mm）。105/105 硬件变异与 46/46 PCB 负控全拒。
- [47 个电路场景](hardware/spice/README.md)含历史反例复现与 C20.1 整改验证（含 B3 Q5 Opt C 3 A UBEC + 400 µF 开通浪涌 `V5M ≥ 4.758 V / M5_ADC = 3005`、旧 10 nF 拉垮 `2585` 反例、1,500 µF 母线 130 ms 残压 `0.279 V`、B2 D1=SMBJ18A 与 R10=3.3 kΩ）。请对照[板外配电](docs/01_WIRING_AND_OFFBOARD_POWER.md)复核。
- [C10.3.1 / C20.1 固件](firmware/README.md)含 `4,541,900+` 周期宿主机回归、102 项安全内核变异、40 项模块变异（含 `ctrl_v2 -> rm_safe` 闭环）及 STM32F103RCT6 Renode 寄存器检查（已修 `SMPR1 = 0x00B6DB6D` 与 `ADCPRE=/6`）。板上电气行为另验。
- [机械复核](mechanics/README.md)与冻结加工真源 [`Jan 15 Fab Rev 3`](mechanics/reports/JAN15_FAB_REV3_GO.md)（已覆盖早期 `C20.1` 草案：`P18` 最薄壁 ≥ 10 mm 平底沉头、`P27` Ø8.20 通孔 + `17.0×5.30×1.80 mm` 顶槽 + `±6.20 mm` 盲孔、`P13L` +25° 沉槽、`S16 = 19.5 mm`、`400 g` 免费配额）。
- [硬件检录核对表](docs/03_S57_100PT_CHECKLIST.md)及[协作留言板](collab/BULLETIN.md)。三板正面丝印已替换为正式队名 `深中2华工`、绘制者 `郑俊林` 与日期 `2026-12-29`（`C20.1 / REV1`）。

## 三板审查图

图内正、背面分别显示，背面沿 X 镜像。图中省略覆铜、内层和丝印。完整板图和层次电路请用 KiCad 9 打开。

### B2 · 70 × 50 mm · 驱动板

正面 77 个封装、背面 0 个（经济型单面 SMT）。四层设计禁铜带 3.00 mm，实际铜边水平投影间距 3.10 mm。

![B2 双面走线和隔离带](docs/assets/B2_C18_1_placement.svg)

### B1 · 80 × 60 mm · 拾取车主控

正面 153、背面 47 个封装（背面均为 0805 低矮阻容）。

![B1 双面走线](docs/assets/B1_C18_1_placement.svg)

### B3 · 80 × 60 mm · 固定发射架主控

正面 147、背面 65 个封装（背面均为 0805 低矮阻容）。

![B3 双面走线](docs/assets/B3_C18_1_placement.svg)

## 复跑

[审计指南](docs/04_GRAND_AUDIT_GUIDE.md)列出前置依赖与可独立执行的检查。完整审计会刷新派生数据，不会覆盖已布线 PCB。

```sh
sha256sum -c SHA256SUMS --quiet
python3 scripts/run_full_audit.py --ci
make -f firmware/Makefile check sanitize analyze mutants
python3 hardware/scripts/return_path.py
sha256sum -c SHA256SUMS --quiet
git diff --exit-code --stat
```

B1、B2、B3 共有 **489** 个封装（442 个有码器件、80 种唯一料号）、**1,384** 个编号焊盘（1,350 个连通 + 34 个 NC）、**3,780** 条走线段及 **851** 个过孔；B1/B3 `NRST` 走线均压至 **8.30 mm**。KiCad 9.0.9 检查要求三板 ERC、DRC、图板差异与未连接均为零，同时必须识别故意断线的临时副本。

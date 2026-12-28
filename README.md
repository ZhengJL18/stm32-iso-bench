# ROBOMINI 2027 · C19 工程审查

拾取车「磐石·双翼」与固定发射架「雷隼 MK1」，电路采用 **C18.1-AG-ISO7740 · Route A**。三板均已布线，仍在审查。请在当前提交的 Checks 查看 CI，默认分支的徽章不能证明分支已通过。

> **HOLD · 禁止投产、接动力电或刷入测试程序。** [六个外设接口停用](docs/02_BRINGUP_AND_BENCH_GATES.md)。100 Ω 返回电阻在主地开路模型中耗散约 1.56 W，超过 1 W 额定值，还会使接收端超出共模范围。急停释放、泄放、电源回生、机械动作和实机测量均待验。参见[旧版停用通知](hardware/C18_断负极停用通知.md)。

## 从哪里复核

- [33 项复核表](docs/05_C19_FINDINGS.md)对应 808055b、c95192a 两轮意见。[审计索引](AUDIT_MANIFEST.md)保留原编号与证据范围。
- [原理图与四层 PCB](hardware/boards/)配套[布局源码和复算命令](hardware/layout/README.md)，[BOM/CPL](hardware/manufacturing/README.md)仅供装配核对。B1 端的两片 74HC4053 通过 PHD14 连接 B2。B2 用两片 ISO7740FDBQR 及一片 LTV-356T-B，不能混用旧版 PHD18 图纸、清单、固件或线束。
- [35 个电路场景](hardware/spice/README.md)含成功复现的失效场景。B1/B3 D16 已换为 SMBJ22A，B2 D1 仍为 SMBJ15A。请对照[板外配电](docs/01_WIRING_AND_OFFBOARD_POWER.md)和实际器件曲线复核。
- [C10.3.1 固件](firmware/README.md)含宿主机测试、77 个安全内核变异、36 个模块变异及 STM32F103RCT6 的 Renode 寄存器写入检查。板上电气行为另验。
- [机械复核](mechanics/README.md)发现偏航从动齿轮 P18 与 W06 错孔 4.908 mm、P15 外环分离。新增保留木板的替换方案和 OpenCascade 实算。+16° 正向穿门架在点模型中干涉 10.11 mm，已列为反例。
- [硬件检录核对表](docs/03_S57_100PT_CHECKLIST.md)及[协作留言板](collab/BULLETIN.md)。历史留言数值仅代表原提交。当前署名为 TBC，实际设计者和队员须据实确认。

## 三板审查图

图内正、背面分别显示，背面沿 X 镜像。图中省略覆铜、内层和丝印。完整板图和层次电路请用 KiCad 9 打开。

### B2 · 70 × 50 mm · 驱动板

正面 77 个封装。四层设计禁铜带 3.00 mm，实际铜边水平投影间距 3.10 mm。

![B2 双面走线和隔离带](docs/assets/B2_C18_1_placement.svg)

### B1 · 80 × 60 mm · 拾取车主控

正面 158、背面 37 个封装。

![B1 双面走线](docs/assets/B1_C18_1_placement.svg)

### B3 · 80 × 60 mm · 固定发射架主控

正面 168、背面 33 个封装。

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

B1、B2、B3 共有 473 个封装、1325 个编号焊盘（含 32 个 NC）、3294 条走线段及 745 个过孔。旧板没有走线，KiCad 9.0.2 检出 1021 个未连接项。现在的检查要求三板 ERC、DRC、图板差异与未连接均为零，同时必须识别故意断线的临时副本。

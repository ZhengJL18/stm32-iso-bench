# 04 · 审计复跑与反例征集

## 环境

[CI 工作流](../.github/workflows/ci.yml)给出实际工具与版本。全量检查需要 Python 3.12、PyMuPDF 1.26.6、OpenCascade 7.8.1 的 Python 绑定（见 [CI 依赖](../scripts/requirements-review-linux.txt)）、GCC、Make、NumPy、SciPy、ngspice 42、GNU Arm、Renode 1.17.1、KiCad 9 CLI 或 Docker。用 ROBOMINI_SCI_PYTHON 选择有科学计算依赖的 Python。请在干净检出中运行。比对原始字节，Git 的文本归一化可能掩盖行尾差异。任何 `python -O` 或 PYTHONOPTIMIZE 都不适用于审计。

```sh
python3 scripts/update_sha256sums.py --check
python3 scripts/run_full_audit.py --ci
make -f firmware/Makefile check sanitize analyze mutants
python3 hardware/scripts/return_path.py
sha256sum -c SHA256SUMS --quiet
git diff --exit-code --stat
```

## 按范围单跑

以下命令均从仓库根目录执行。局部结果只说明实际执行的检查。电路回归包括多项预期失败的设计，结果通过表示复现了这些风险。

```sh
# 原理图、物料、电气约束和负例
python3 hardware/src/draw.py
python3 hardware/src/reports.py
python3 hardware/src/c18_checks.py

# 已布线的三板、原始 XML、全等级 ERC、DRC、图板差异和断线临时副本
python3 hardware/src/pcb_gen_c18_1.py
python3 hardware/src/test_pcb_read.py
python3 scripts/verify_kicad.py
python3 hardware/src/render_pcb_previews.py
python3 hardware/src/review_pdf.py  # build/eda/C19_review.pdf，须先完成 verify_kicad.py

# 场景模型和程序
python3 hardware/spice/run_c18_1_spice_suite.py
python3 scripts/run_full_audit.py --host-only
sh firmware/target/arm.sh

# 机械、接口和留言板
python3 mechanics/scripts/verify_mech_and_c18_1_mounts.py
python3 mechanics/scripts/cad_review.py
python3 scripts/cross_audit_all_domains.py
python3 collab/tools/sync_bulletin.py --check
```

铜层重建单独使用 [pcbnew 9.0.2](../hardware/layout/README.md)，完整审计读取现有板并独立检查，无需重新布线。B1/B3 两面有元件，B2 只有正面有元件。禁铜带设计宽度为 3.00 mm，实际四层铜边投影间距为 3.10 mm。

## Windows 与图纸

在独立的干净检出中运行 `python scripts/check_regeneration.py`。种子 1 和 137 各跑一轮，分别调用六个写文件的入口。每一步都比对原始字节，防止早先覆盖布线或规则、稍后被另一脚本修回。此检查不要求在 Windows 安装 KiCad。

CI 在 Linux 上使用固定摘要的 PyMuPDF 轮包，核对三份原始 PDF 的摘要、22 页 A3 图纸、每页的源文件名、版次和日期、可见墨迹及 473 个位号与 XML 图页的映射。审查册首页列出 436 ms 设计预算与两类失效算例。共 23 页、23 个书签、63 个内部链接。合并后再次核对文本和链接。检查另要求拒绝错位书签、裁切和缺页。原始 KiCad 图板仍是电气依据。

## 优先寻找的反例

1. （已在 `C20.1` 硬件层闭环）旧 `C18.1` 的六路 `100 Ω / 1 W` 外设返回电阻在断地反例中过载至 `1.56 W`，现已全部删除并升级为六路 3 针独立隔离岛（`4×LTV-356T-B` + `2×ISO6720FBDR`，断地倒灌 `< 1.3 nA`）。历史反例仍保留在[故障模型](../hardware/spice/README.md)中，切勿在实机带电复现。
2. B3 的 FEED5 反馈在 feed_seen 后单次跌落会锁止。检查 PA5、回读时延、阈值、负载建立时间、回生与接触器松开时序，保留反例，避免为消除误触发而静默放宽保护。
3. B2 板外的机架、编码器壳体、BEC、示波器地夹是否间接跨接两域。B2 高电流回路、分流电阻取样、地平面与过孔温升需另验。
4. 在机械实体上复核双向门架扫掠、轮位与臂角反馈、插头及线束的动态空间、供弹件运动和公差。请将 STEP 实算、台账和实物分开记录。
5. 反馈请注明提交号、文件路径、命令、版本、最小改动、期望与实测。历史留言保留，以新帖更正。

## 发布前的个人信息检查

[Gate E](../scripts/repo_hygiene.py) 检查 Git 已跟踪文件的当前磁盘字节、文件名以及 ZIP 第一层成员。不按扩展名筛选。无 Git 元数据的副本改查普通文件，跳过构建和缓存目录。检查项包括常见个人主目录、含 ASCII 或 Punycode 域名的邮箱、若干凭据格式和私钥文件头。出错仅报告类别与位置。KiCad 的原文授权声明仅在路径和 SHA256 同时匹配时豁免。检查不会识别全部编码方式、嵌套压缩与每种密钥。对外发布前仍需人工复核署名和授权。

执行 `python scripts/test_audit_contracts.py` 可以检验非白名单域名、跨平台目录、篡改授权声明、压缩文件、二进制前缀及日志脱敏等反例。

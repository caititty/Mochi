#!/usr/bin/env python3
"""Generate a complete, multi-sheet native OpenXML Excel (.xlsx) workbook for Mochi Body:
what to 3D-print, what to buy, transparent reference price ranges (with live Excel formulas
+ user actual-cost columns), JLCPCB 6-layer PCB/SMT BOM, and critical DIY safety precautions.

Zero external Python dependencies (pure stdlib zipfile + XML); opens cleanly in Excel,
Apple Numbers, LibreOffice Calc, and WPS Spreadsheets.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import xml.sax.saxutils as sax
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT_XLSX = ROOT / "output/Mochi_Body_采购与打样清单_2026-11-30.xlsx"
BOM_CSV = ROOT / "output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_bom_PS3.csv"


def col_letter(idx_1based: int) -> str:
    s = ""
    n = idx_1based
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def esc(val: str) -> str:
    return sax.escape(str(val))


# Style IDs defined in xl/styles.xml:
# 0: Default body (left, wrap, thin border)
# 1: Title banner (bold 14pt white on deep teal #1B4965)
# 2: Subtitle / note banner (italic 10pt dark slate on pale cream #F7F4EE)
# 3: Table header (bold 10.5pt white on slate blue #2B5C78, centered, wrap)
# 4: Body centered (center, wrap, thin border)
# 5: Body currency RMB (right, ¥#,##0.00, thin border)
# 6: Body integer (right, #,##0, thin border)
# 7: Highlight WARNING / DNP row (bold dark red #9B1C1C on soft pink #FDE8E8, wrap, border)
# 8: Highlight SECTION / Total row (bold #1B4965 on soft mint #E3F2FD, wrap, border)
# 9: Total currency RMB (bold #1B4965 on soft mint #E3F2FD, ¥#,##0.00, border)
# 10: User input blank cell (soft yellow #FFFBEB, ¥#,##0.00, border)
# 11: User input total (bold #92400E on warm amber #FEF3C7, ¥#,##0.00, border)
# 12: Zebra body (left, wrap, light gray-blue #F8FAFC, border)
# 13: Zebra currency RMB (right, ¥#,##0.00, #F8FAFC, border)
# 14: Zebra integer (right, #,##0, #F8FAFC, border)
# 15: Zebra centered (center, wrap, #F8FAFC, border)
# 16: Highlight OK / Recommended badge (bold dark green #14532D on #DCFCE7, center, border)


class SheetBuilder:
    def __init__(self, name: str, col_widths: list[float], freeze_row: int = 4):
        self.name = name
        self.col_widths = col_widths
        self.freeze_row = freeze_row
        self.rows: list[tuple[int, float | None, list[tuple[int, str, object, int]]]] = []
        self.merges: list[str] = []
        self._r = 0

    def add_banner(self, text: str, style: int = 1, height: float = 28.0):
        self._r += 1
        ncols = len(self.col_widths)
        cells = [(1, "s", text, style)] + [(c, "s", "", style) for c in range(2, ncols + 1)]
        self.rows.append((self._r, height, cells))
        self.merges.append(f"A{self._r}:{col_letter(ncols)}{self._r}")
        return self._r

    def add_blank(self, height: float = 10.0):
        self._r += 1
        self.rows.append((self._r, height, []))
        return self._r

    def add_row(self, values: list[tuple[str, object, int]], height: float | None = None):
        """values: list of (kind, val, style_id) where kind in ('s','n','f','b')."""
        self._r += 1
        cells = [(i + 1, k, v, st) for i, (k, v, st) in enumerate(values)]
        self.rows.append((self._r, height, cells))
        return self._r

    @property
    def current_row(self) -> int:
        return self._r


class WorkbookBuilder:
    def __init__(self):
        self.sheets: list[SheetBuilder] = []
        self.sst: list[str] = []
        self.sst_map: dict[str, int] = {}

    def intern(self, s: str) -> int:
        if s not in self.sst_map:
            self.sst_map[s] = len(self.sst)
            self.sst.append(s)
        return self.sst_map[s]

    def add_sheet(self, sb: SheetBuilder):
        self.sheets.append(sb)

    def _styles_xml(self) -> str:
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="2">
    <numFmt numFmtId="164" formatCode="&quot;¥&quot;#,##0.00"/>
    <numFmt numFmtId="165" formatCode="#,##0"/>
  </numFmts>
  <fonts count="7">
    <font><sz val="10"/><color rgb="FF1F2937"/><name val="PingFang SC"/></font>
    <font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="PingFang SC"/></font>
    <font><i/><sz val="9.5"/><color rgb="FF475569"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10.5"/><color rgb="FFFFFFFF"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FF991B1B"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10.5"/><color rgb="FF0F3D57"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FF14532D"/><name val="PingFang SC"/></font>
  </fonts>
  <fills count="10">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1B4965"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF7F4EE"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF2B5C78"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFDE8E8"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE0F2FE"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFFBEB"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFCBD5E1"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="17">
    <!-- 0: Default body left -->
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 1: Title banner -->
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 2: Subtitle banner -->
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 3: Table header -->
    <xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <!-- 4: Body centered -->
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <!-- 5: Body currency RMB -->
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 6: Body integer -->
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 7: Warning / DNP highlight -->
    <xf numFmtId="0" fontId="4" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 8: Total / section left -->
    <xf numFmtId="0" fontId="5" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 9: Total currency RMB -->
    <xf numFmtId="164" fontId="5" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 10: User input cell RMB -->
    <xf numFmtId="164" fontId="0" fillId="7" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 11: User input total RMB -->
    <xf numFmtId="164" fontId="5" fillId="8" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 12: Zebra body left -->
    <xf numFmtId="0" fontId="0" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <!-- 13: Zebra currency RMB -->
    <xf numFmtId="164" fontId="0" fillId="9" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 14: Zebra integer -->
    <xf numFmtId="165" fontId="0" fillId="9" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 15: Zebra centered -->
    <xf numFmtId="0" fontId="0" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <!-- 16: Green OK badge -->
    <xf numFmtId="0" fontId="6" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
  </cellXfs>
</styleSheet>"""

    def _sheet_xml(self, sb: SheetBuilder) -> str:
        out = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
            '  <sheetViews><sheetView workbookViewId="0">',
        ]
        if sb.freeze_row > 0:
            out.append(
                f'    <pane ySplit="{sb.freeze_row}" topLeftCell="A{sb.freeze_row + 1}" '
                'activePane="bottomLeft" state="frozen"/>'
            )
        out.append("  </sheetView></sheetViews>")
        out.append('  <sheetFormatPr defaultRowHeight="22"/>')
        out.append("  <cols>")
        for i, w in enumerate(sb.col_widths, 1):
            out.append(f'    <col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>')
        out.append("  </cols>")
        out.append("  <sheetData>")
        for r_idx, ht, cells in sb.rows:
            ht_attr = f' ht="{ht:.1f}" customHeight="1"' if ht is not None else ""
            out.append(f'    <row r="{r_idx}"{ht_attr}>')
            for c_idx, kind, val, st in cells:
                ref = f"{col_letter(c_idx)}{r_idx}"
                if val is None or (kind == "b"):
                    out.append(f'      <c r="{ref}" s="{st}"/>')
                elif kind == "s":
                    sid = self.intern(str(val))
                    out.append(f'      <c r="{ref}" t="s" s="{st}"><v>{sid}</v></c>')
                elif kind == "n":
                    out.append(f'      <c r="{ref}" s="{st}"><v>{val}</v></c>')
                elif kind == "f":
                    out.append(f'      <c r="{ref}" s="{st}"><f>{esc(str(val))}</f></c>')
            out.append("    </row>")
        out.append("  </sheetData>")
        if sb.merges:
            out.append(f'  <mergeCells count="{len(sb.merges)}">')
            for m in sb.merges:
                out.append(f'    <mergeCell ref="{m}"/>')
            out.append("  </mergeCells>")
        out.append("</worksheet>")
        return "\n".join(out)

    def write(self, path: Path):
        sheet_xmls = [self._sheet_xml(sb) for sb in self.sheets]

        ct_parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '  <Default Extension="xml" ContentType="application/xml"/>',
            '  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
            '  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.styles+xml"/>',
            '  <Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>',
        ]
        for i in range(1, len(self.sheets) + 1):
            ct_parts.append(
                f'  <Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
        ct_parts.append("</Types>")

        root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

        wb_parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
            "  <sheets>",
        ]
        wb_rels = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        ]
        for i, sb in enumerate(self.sheets, 1):
            wb_parts.append(f'    <sheet name="{esc(sb.name)}" sheetId="{i}" r:id="rId{i}"/>')
            wb_rels.append(
                f'  <Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            )
        wb_parts.append("  </sheets>")
        wb_parts.append("</workbook>")
        n = len(self.sheets)
        wb_rels.append(
            f'  <Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        )
        wb_rels.append(
            f'  <Relationship Id="rId{n + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
        )
        wb_rels.append("</Relationships>")

        sst_parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(self.sst)}" uniqueCount="{len(self.sst)}">',
        ]
        for s in self.sst:
            sst_parts.append(f'  <si><t xml:space="preserve">{esc(s)}</t></si>')
        sst_parts.append("</sst>")

        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", "\n".join(ct_parts))
            zf.writestr("_rels/.rels", root_rels)
            zf.writestr("xl/workbook.xml", "\n".join(wb_parts))
            zf.writestr("xl/_rels/workbook.xml.rels", "\n".join(wb_rels))
            zf.writestr("xl/styles.xml", self._styles_xml())
            zf.writestr("xl/sharedStrings.xml", "\n".join(sst_parts))
            for i, sxml in enumerate(sheet_xmls, 1):
                zf.writestr(f"xl/worksheets/sheet{i}.xml", sxml)


def build_workbook():
    wb = WorkbookBuilder()

    # =========================================================================
    # SHEET 2: 02_电子与电池采购 (built first so Overview knows exact total rows)
    # =========================================================================
    s_elec = SheetBuilder(
        "02_电子与电池采购",
        [8, 13, 20, 28, 7, 7, 13, 13, 14, 14, 13, 14, 24, 18, 42, 12],
        freeze_row=3,
    )
    s_elec.add_banner("Mochi Body 标准版（Wi-Fi/BLE，无4G）· 电子模块与电池采购清单（含参考单价与避坑要点）", style=1, height=30)
    s_elec.add_banner(
        "价格说明：参考单价（RMB）按 2026 公开官网/授权分销商零售价估算（汇率按 ~7.25 折算，不含国际运费与关税，非正式报价）；"
        "黄色列「实际采购单价」供你下单后填入，右侧「实付小计」自动用公式汇总。",
        style=2,
        height=26,
    )
    s_elec.add_row(
        [(
            "s", h, 3
        ) for h in [
            "编号", "采购批次", "物料名称", "推荐型号 / 料号", "数量", "单位",
            "参考单价(低)", "参考单价(高)", "参考小计(低)", "参考小计(高)",
            "实际单价(填)", "实付小计", "公开价格依据", "推荐购买渠道",
            "下单必核选项与避坑注意事项", "采购状态",
        ]],
        height=28,
    )

    elec_rows = [
        # (id, batch, name, mpn, qty, unit, p_lo, p_hi, price_note, channel, caution)
        ("E01", "第一批·桌面联调", "ESP32-S3 主控开发板", "Waveshare ESP32-S3-DEV-KIT-N16R8 (SKU 28409)", 1, "块",
         72, 95, "官网 $9.99–$11.99", "淘宝/微雪官方店",
         "必须买 N16R8（16MB Flash + 8MB PSRAM）；建议多备1块防误接烧毁；确认排针已焊或自配排针"),
        ("E02", "第一批·桌面联调", "2.4 英寸 IPS 彩屏", "EastRising ER-TFTM024IPS-3 (ST7789 240×320)", 1, "块",
         70, 105, "BuyDisplay 起步价 $9.66", "BuyDisplay 官网 / 淘宝",
         "下单务必选：无触摸(No Touch) + 3.3V 供电 + 4-wire SPI；核对 PCB 外框 56.0×72.7 mm"),
        ("E03", "第一批·桌面联调", "I2S 数字麦克风模块", "Adafruit #3421 (SPH0645LM4H)", 1, "块",
         50, 75, "Adafruit 官网 $6.95", "DigiKey / Mouser / 淘宝代购",
         "替代已标注 NRND 的 INMP441；16.51×12.7 mm，2×Ø2.5mm孔；底部拾音孔装配时不能被泡棉堵死"),
        ("E04", "第一批·桌面联调", "I2S 单声道功放模块", "Adafruit #3006 (MAX98357A 3W)", 1, "块",
         43, 65, "官网已归档 $5.95", "DigiKey / Mouser / 淘宝",
         "17.78×19.05 mm；注意2024版预焊绿色端子会增高约6mm，机芯装配紧张时建议改直焊硅胶线；BTL输出禁止接地"),
        ("E05", "第一批·桌面联调", "28 mm 扬声器", "Same Sky CMS-28588N-L152 (Ø28×5.5mm 8Ω 2W)", 1, "个",
         15, 35, "同规格 8Ω 2W 参考区间", "DigiKey / 淘宝腔体喇叭店",
         "严守外径 Ø28±0.2 mm、厚 5.5±0.2 mm、8Ω 2W；L152带152mm引线；国产替代须核对厚≤5.8mm"),
        ("E06", "第一批·桌面联调", "尾巴舵机", "TowerPro SG90 Analog（或同尺寸金属齿 MG90S）", 1, "个",
         12, 28, "淘宝/航模店参考价", "淘宝正品航模店",
         "本体 23×12.2×29 mm；桌面联调必须用独立5V供舵机，禁止直接从开发板USB 5V引脚拉堵转电流；建议备1个"),
        ("E07", "第一批·桌面联调", "头部电容触摸传感器", "DFRobot DFR0030 (TTP223-BA6)", 1, "块",
         22, 35, "DigiKey $3.50 / 官网约¥25", "淘宝 / DFRobot 官方店",
         "尺寸 22×30 mm，3.3–5V数字输出；到手后必须隔实际毛绒布料+PP棉实测触发灵敏度，必要时并联调敏电容或加大铜箔电极"),
        ("E08", "第二批·电池电源", "认证硬壳锂电池（已批准）", "RRC Power Solutions RRC1130 (P/N 110019, 3.80V 3810mAh)", 1, "块",
         290, 450, "授权分销商约 $40–$60+", "DigiKey / Mouser / RRC 代理",
         "83.95×61.23×6.73 mm，65g，IEC62133/UL2054/CCC/UN38.3 认证；注意满充电压 4.35V 体系，切勿在未做完 DIY 安全上电前直接插入电源板！"),
        ("E09", "第二批·电池电源", "RRC1130 配套接插件", "RRC-MC11-90-2 (P/N 210520, 弯角5-pin座)", 2, "个",
         25, 45, "原厂配套接插件参考区间", "DigiKey / Mouser / RRC 代理",
         "必须与 RRC1130 同单购买！买 2 个（1个焊在电源板 JBATT1，1个备用）；禁止直接用电烙铁焊电池金手指！"),
        ("E10", "第二批·电池电源", "5 V 高效升压模块", "Pololu U3V70F5 (#2891, 固定 5V 输出)", 1, "块",
         188, 230, "Pololu 官网 $25.95", "DigiKey / Mouser / 淘宝代购",
         "必须买固定 5V 版 F5（#2891），切勿错买可调版；40.64×15.24 mm；输入2.9–5V，接电源板 J3"),
        ("E11", "第二批·可选备件", "独立 I2C 电量计（可选）", "Adafruit #5580 (MAX17048)", 0, "块",
         43, 60, "Adafruit 官网 $5.95", "DigiKey / 淘宝",
         "RRC1130 已内置 SMBus/I2C 智能电量计，本项默认数量为 0；若桌面想单独验证 MAX17048 驱动可改数量为 1"),
    ]

    e_start = s_elec.current_row + 1
    e_batch1_end = e_start + 6
    e_batch2_start = e_batch1_end + 1
    for i, row in enumerate(elec_rows):
        rid, batch, name, mpn, qty, unit, plo, phi, pnote, chan, caut = row
        r = s_elec.current_row + 1
        z = (i % 2 == 1)
        st_l = 12 if z else 0
        st_c = 15 if z else 4
        st_n = 14 if z else 6
        st_m = 13 if z else 5
        s_elec.add_row([
            ("s", rid, st_c),
            ("s", batch, st_c),
            ("s", name, st_l),
            ("s", mpn, st_l),
            ("n", qty, st_n),
            ("s", unit, st_c),
            ("n", plo, st_m),
            ("n", phi, st_m),
            ("f", f"E{r}*G{r}", st_m),
            ("f", f"E{r}*H{r}", st_m),
            ("b", None, 10),
            ("f", f"IF(K{r}=\"\",0,E{r}*K{r})", 10),
            ("s", pnote, st_l),
            ("s", chan, st_l),
            ("s", caut, st_l),
            ("s", "待采购" if qty > 0 else "可选(跳过)", st_c),
        ], height=38)
    e_end = s_elec.current_row

    r_b1_sub = s_elec.add_row([
        ("s", "小计1", 8), ("s", "第一批合计", 8), ("s", "桌面真机联调件（E01–E07）", 8), ("s", "", 8),
        ("f", f"SUM(E{e_start}:E{e_batch1_end})", 8), ("s", "件", 8), ("s", "", 8), ("s", "", 8),
        ("f", f"SUM(I{e_start}:I{e_batch1_end})", 9), ("f", f"SUM(J{e_start}:J{e_batch1_end})", 9),
        ("s", "", 8), ("f", f"SUM(L{e_start}:L{e_batch1_end})", 11),
        ("s", "建议最先下单验证", 8), ("s", "", 8), ("s", "先连 Mac Brain 0.8.0 跑通全部交互，再进入第二批", 8), ("s", "", 8),
    ], height=26)
    r_b2_sub = s_elec.add_row([
        ("s", "小计2", 8), ("s", "第二批合计", 8), ("s", "认证电池 + 接插件 + 升压模块（E08–E11）", 8), ("s", "", 8),
        ("f", f"SUM(E{e_batch2_start}:E{e_end})", 8), ("s", "件", 8), ("s", "", 8), ("s", "", 8),
        ("f", f"SUM(I{e_batch2_start}:I{e_end})", 9), ("f", f"SUM(J{e_batch2_start}:J{e_end})", 9),
        ("s", "", 8), ("f", f"SUM(L{e_batch2_start}:L{e_end})", 11),
        ("s", "不含国际快递/税费", 8), ("s", "", 8), ("s", "RRC1130 与 RRC-MC11-90-2 必须配套同买", 8), ("s", "", 8),
    ], height=26)
    r_elec_tot = s_elec.add_row([
        ("s", "总计", 8), ("s", "电子+电池", 8), ("s", "本页全部物料合计", 8), ("s", "", 8),
        ("f", f"SUM(E{e_start}:E{e_end})", 8), ("s", "件", 8), ("s", "", 8), ("s", "", 8),
        ("f", f"I{r_b1_sub}+I{r_b2_sub}", 9), ("f", f"J{r_b1_sub}+J{r_b2_sub}", 9),
        ("s", "", 8), ("f", f"L{r_b1_sub}+L{r_b2_sub}", 11),
        ("s", "不含4G扩展件(0元)", 8), ("s", "", 8), ("s", "", 8), ("s", "", 8),
    ], height=28)

    # =========================================================================
    # SHEET 3: 03_3D打印与外观定制
    # =========================================================================
    s_print = SheetBuilder(
        "03_3D打印与外观定制",
        [8, 16, 22, 42, 20, 7, 13, 13, 14, 14, 13, 14, 44],
        freeze_row=3,
    )
    s_print.add_banner("Mochi Body · 3D 打印结构件、半透黑面罩与毛绒外观定制清单", style=1, height=30)
    s_print.add_banner(
        "重要版本提醒：B3-MD1 目录下的 9 个 STL 为早期 LP954896 概念件；你已选用 RRC1130 电池 + 46×36mm 电源板，"
        "实际打样请优先以 B3-MD2 总装 STEP（mochi_core_rrc1130_B3_MD2.step）拆件打印！材料严禁使用耐温仅 55℃ 的普通 PLA。",
        style=7,
        height=32,
    )
    s_print.add_row(
        [("s", h, 3) for h in [
            "编号", "类别", "零件名称", "项目内对应文件路径", "推荐工艺与材料", "数量",
            "参考单价(低)", "参考单价(高)", "参考小计(低)", "参考小计(高)",
            "实际单价(填)", "实付小计", "打印参数、公差与装配注意事项",
        ]],
        height=28,
    )

    print_rows = [
        ("P01", "内部机芯(推荐主件)", "RRC1130 适配主骨架总装（含电池仓/盖/电路支架）",
         "output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step",
         "嘉立创 3D 打印：阻燃 PETG / ABS / 尼龙 PA12（SLS）", 1,
         80, 180, "优先用此 B3-MD2 STEP 按实体拆分打印（兼容 RRC1130 83.95×61.23×6.73mm 与 46×36mm 6层电源板）；壁厚≥2.0mm，填充≥25%，M2 螺柱孔预留热熔铜螺母孔径 Ø3.2mm"),
        ("P02", "概念STL参考·1", "主骨架框架 (Frame)",
         "output/cad/core_depth_B3_MD1/stl/frame_B3_MD1_CONCEPT.stl",
         "PETG / ABS / PA12（仅作结构验证或对照）", 0,
         35, 65, "已由 P01（B3-MD2）取代；若已用 P01 拆件打印则本项数量保持 0，避免重复花钱"),
        ("P03", "概念STL参考·2", "电池仓托盘 (Battery Tray)",
         "output/cad/core_depth_B3_MD1/stl/battery_tray_B3_MD1_CONCEPT.stl",
         "阻燃 PETG / ABS", 0,
         18, 35, "此 STL 尺寸对应旧 5000mAh 软包；RRC1130 请直接用 P01 中的 RRC1130 托槽！托盘内部加 2mm 阻燃硅胶缓冲垫"),
        ("P04", "概念STL参考·3", "电池仓盖板 (Battery Lid)",
         "output/cad/core_depth_B3_MD1/stl/battery_lid_B3_MD1_CONCEPT.stl",
         "阻燃 PETG / ABS", 0,
         10, 20, "同上，随 P01（B3-MD2）成套打印；底盖螺钉长度必须受控，禁止顶触电池外壳"),
        ("P05", "3D打印·通用件", "底部维护盖板 (Bottom Cover)",
         "output/cad/core_depth_B3_MD1/stl/bottom_cover_B3_MD1_CONCEPT.stl",
         "PETG / ABS / PA12", 1,
         18, 35, "含低进气格栅与底部开关/维护口；打印方向使表面平整，清除支撑毛刺防刮伤手指"),
        ("P06", "3D打印·通用件", "2.4寸彩屏固定支架 (Screen Bracket)",
         "output/cad/core_depth_B3_MD1/stl/screen_bracket_B3_MD1_CONCEPT.stl",
         "黑色 PETG / ABS（防漏光）", 1,
         12, 25, "强烈建议选黑色材料防止 ST7789 背光侧漏；实物屏到手后核对 56×72.7mm 边框余量 0.3mm"),
        ("P07", "3D打印·通用件", "黑面罩内框 (Mask Bezel)",
         "output/cad/core_depth_B3_MD1/stl/mask_bezel_B3_MD1_CONCEPT.stl",
         "哑光黑树脂 / 黑色 PA12", 1,
         15, 30, "与外观面罩平齐贴合，建议 SLA 光敏树脂喷哑光黑漆以获得细腻弧面"),
        ("P08", "3D打印·通用件", "尾巴舵机座 (Servo Cradle)",
         "output/cad/core_depth_B3_MD1/stl/servo_cradle_B3_MD1_CONCEPT.stl",
         "PETG / PA12（需高韧性）", 1,
         8, 18, "承托 SG90 9g 舵机及摇尾反作用力，填充建议 ≥40% 并避开层间受力方向"),
        ("P09", "3D打印·通用件", "28mm 扬声器压环 (Speaker Retainer)",
         "output/cad/core_depth_B3_MD1/stl/speaker_retainer_B3_MD1_CONCEPT.stl",
         "PETG / ABS", 1,
         8, 18, "配合 Ø28×5.5mm 喇叭，压环与喇叭边之间垫 1mm EVA 泡棉圈防共振杂音"),
        ("P10", "3D打印·通用件", "USB-C 底口护框 (USB Bezel)",
         "output/cad/core_depth_B3_MD1/stl/usb_bezel_B3_MD1_CONCEPT.stl",
         "PETG / ABS", 1,
         8, 15, "对齐底部 USB-C 插口，确保常见 Type-C 胶壳插头无干涉可插到底"),
        ("P11", "外观透明件定制", "圆角深黑半透前面罩（护眼镜片）",
         "output/cad/appearance_B6/mochi_appearance_B6_AP1.step（前面罩实体）",
         "深烟灰/茶黑半透亚克力 CNC 或透明光敏树脂熏黑抛光（透光率 30%–50%）", 1,
         45, 120, "息屏呈现高级纯黑一体面罩，亮屏时 ST7789 紫色眼睛与高光清晰透出；内侧尽量贴近屏幕减少重影"),
        ("P12", "毛绒外观打样", "奶油团子小狗毛绒外套（含焦糖垂耳/薄荷绿蝴蝶结/粉掌绣花）",
         "references/01_Original_Multiangle.png + output/appearance_B6/contact_sheet_7views.png + mochi_appearance_B6_AP1.step",
         "淘宝/1688 毛绒玩偶来图打样（超柔短毛绒 + PP棉 + 底部魔术贴/拉链开口）", 1,
         200, 500, "明确要求给工厂：①体宽~150mm/高~161mm；②底部留可拆洗拉链或魔术贴口以便取出机芯；③底部进气与顶部排气/喇叭位改用同色防毛绒透声网布；④PP棉填充控制 8–12mm 不要死塞以利散热与触摸穿透"),
    ]

    p_start = s_print.current_row + 1
    for i, row in enumerate(print_rows):
        pid, cat, name, fpath, mat, qty, plo, phi, caut = row
        r = s_print.current_row + 1
        z = (i % 2 == 1)
        st_l = 12 if z else 0
        st_c = 15 if z else 4
        st_n = 14 if z else 6
        st_m = 13 if z else 5
        s_print.add_row([
            ("s", pid, st_c),
            ("s", cat, st_c),
            ("s", name, st_l),
            ("s", fpath, st_l),
            ("s", mat, st_l),
            ("n", qty, st_n),
            ("n", plo, st_m),
            ("n", phi, st_m),
            ("f", f"F{r}*G{r}", st_m),
            ("f", f"F{r}*H{r}", st_m),
            ("b", None, 10),
            ("f", f"IF(K{r}=\"\",0,F{r}*K{r})", 10),
            ("s", caut, st_l),
        ], height=42)
    p_end = s_print.current_row
    r_print_tot = s_print.add_row([
        ("s", "总计", 8), ("s", "结构+外观", 8), ("s", "3D打印 + 黑面罩 + 毛绒打样合计", 8),
        ("s", "（P02–P04 数量=0 已由 P01 B3-MD2 替代）", 8), ("s", "", 8),
        ("f", f"SUM(F{p_start}:F{p_end})", 8), ("s", "", 8), ("s", "", 8),
        ("f", f"SUM(I{p_start}:I{p_end})", 9), ("f", f"SUM(J{p_start}:J{p_end})", 9),
        ("s", "", 8), ("f", f"SUM(L{p_start}:L{p_end})", 11),
        ("s", "毛绒首版打样费较高(¥200–500)，后续复购单件会大幅下降", 8),
    ], height=28)

    # =========================================================================
    # SHEET 4: 04_定制6层PCB打样贴片 (JLCPCB Fab + Complete 39-line PS3 BOM)
    # =========================================================================
    s_pcb = SheetBuilder(
        "04_定制6层PCB打样贴片",
        [8, 14, 24, 18, 8, 8, 12, 12, 13, 13, 12, 13, 38],
        freeze_row=3,
    )
    s_pcb.add_banner("Mochi Body PS3 · 嘉立创 6 层电源板打样、双面 SMT 贴片及完整器件 BOM（0 DRC 错误）", style=1, height=30)
    s_pcb.add_banner(
        "上传文件：①Gerber包 output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_gerber_PS3_6L_46x36mm.zip "
        "②BOM jlcpcb_bom_PS3.csv ③坐标 jlcpcb_cpl_PS3.csv | 必选工艺：6层 / 1.6mm / JLC06161H-3313 / 沉金ENIG / 树脂塞孔盘中孔POFV / 绿油",
        style=2,
        height=30,
    )
    s_pcb.add_row(
        [("s", h, 3) for h in [
            "编号", "类别", "项目 / 器件型号", "封装 / 规格", "单板数", "建议套数",
            "参考单价(低)", "参考单价(高)", "参考小计(低)", "参考小计(高)",
            "实际单价(填)", "实付小计", "嘉立创下单与首版上电注意事项",
        ]],
        height=28,
    )

    # First: PCB fab + SMT service rows (ordered for 5 bare PCBs, 2 assembled boards!)
    pcb_svc_rows = [
        ("PCB-01", "制板打样", "6 层 FR-4 沉金 ENIG + 免费 POFV 盘中孔空板", "46.0×36.0×1.6mm (5片)", 5, 1,
         15, 60, "嘉立创 ≤50×50mm 6层沉金特价约¥15–¥60/5片（含免费树脂塞孔盘中孔）；必选绿油、JLC06161H-3313"),
        ("PCB-02", "SMT工程费", "嘉立创双面 SMT 贴片工程费 + 钢网 + 换料费（贴2片）", "双面 254 颗（4 颗 DNP）", 1, 1,
         180, 380, "含双面开机费+扩展库换料费（约¥20/种）；实际费用以下单页立创商城实时核价为准；4颗 DNP 务必取消勾选不贴！"),
        ("PCB-03", "板上元器件包", "PS3 板上全部 254 颗贴片 IC + 阻容料费估算（2套板）", "见下方 39 行明细", 2, 1,
         260, 480, "单板最贵器件为 LTC2937IUHE#PBF(¥110–180) + BQ25895(¥25–40) + TPS259470/TPS7B8133/TPS2553 等，下方逐行明列"),
    ]
    pcb_cost_start = s_pcb.current_row + 1
    for i, row in enumerate(pcb_svc_rows):
        rid, cat, name, pkg, q1, sets, plo, phi, note = row
        r = s_pcb.current_row + 1
        s_pcb.add_row([
            ("s", rid, 4), ("s", cat, 4), ("s", name, 0), ("s", pkg, 4),
            ("n", q1, 6), ("n", sets, 6),
            ("n", plo, 5), ("n", phi, 5),
            ("f", f"F{r}*G{r}", 5), ("f", f"F{r}*H{r}", 5),
            ("b", None, 10), ("f", f"IF(K{r}=\"\",0,F{r}*K{r})", 10),
            ("s", note, 0),
        ], height=36)
    pcb_cost_end = s_pcb.current_row

    r_pcb_tot = s_pcb.add_row([
        ("s", "总计", 8), ("s", "PCB+SMT", 8), ("s", "嘉立创 6 层打样(5片) + 双面SMT贴片(2片含料) 合计", 8),
        ("s", "直接计入总览表", 8), ("s", "", 8), ("s", "", 8), ("s", "", 8), ("s", "", 8),
        ("f", f"SUM(I{pcb_cost_start}:I{pcb_cost_end})", 9),
        ("f", f"SUM(J{pcb_cost_start}:J{pcb_cost_end})", 9),
        ("s", "", 8),
        ("f", f"SUM(L{pcb_cost_start}:L{pcb_cost_end})", 11),
        ("s", "下方 39 行器件明细仅供立创商城核对料号，不重复计入上方合计", 8),
    ], height=28)

    s_pcb.add_blank(12)
    s_pcb.add_banner("附表：PS3 定制 6 层板完整 39 组器件明细（同步自 jlcpcb_bom_PS3.csv，共 258 位号：254 贴片 + 4 DNP）", style=3, height=24)

    # Read actual jlcpcb_bom_PS3.csv
    ic_price_hints = {
        "LTC2937IUHE#PBF": (110, 180, "核心多路电源时序/监控IC，立创/DigiKey 约 $15–$25，需注意库存与 I2C EEPROM 预设"),
        "BQ25895RTWR": (25, 42, "TI 1S 开关充电管理 IC，立创/DigiKey 约 $3.5–$5.5，WQFN-24 带散热焊盘"),
        "TPS7B8133QDGNRQ1": (8, 16, "TI 车规 40V/150mA 超低压差 LDO（4.48V 下裕量 +530mV），替代旧 TLV704"),
        "TPS259470LRPWR": (10, 18, "TI 23V 电子保险丝 eFuse（OVLO/限流/防反灌）"),
        "TPS2553DBVR": (4, 9, "TI 精密可调限流负载开关（主机 3 分支 MCU/Audio/Servo + 控制域浪涌钳位）"),
        "TCA9406DCUR": (5, 10, "TI 双向关机高阻 I2C 隔离电平转换"),
        "TUSB320LAIRWBR": (8, 16, "TI USB-C CC 逻辑识别控制器（X2QFN-12，需 ENIG 沉金平整焊盘）"),
        "TPS2116DRLR": (6, 12, "TI USB/电池自动电源多路切换器"),
        "TMP390A2DRLR": (5, 10, "TI 独立硬件窗口温控比较器（不依赖 MCU 软件）"),
        "SMBJ12A": (1, 3, "Vishay 12V 截止瞬态抑制 TVS（配 FUSB1 实现 20V 持续滥用熔断保护）"),
        "Bourns SF-1206F300-2": (1.5, 4, "Bourns 1206 3A/32V 快断贴片保险丝（2A 仅压降 46.5mV）"),
        "IHLP2525CZER2R2M01": (6, 14, "Vishay 2.2µH 大电流屏蔽功率电感（6.8×6.5mm）"),
        "GCT USB4105-GF-A": (4, 10, "USB-C 16pin 母座接口（对应底面充电入口）"),
        "RRC-MC11-90-2 (P/N 210520)": (0, 0, "已在表02单独采购，SMT 下单时选“客供/手焊”勿重复下单"),
        "Pololu U3V70F5 #2891": (0, 0, "外插模块已在表02单独采购，板上 J3 仅焊 4-pin 2.54mm 排母/排针"),
    }
    with BOM_CSV.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, 1):
            comment = row["Comment"]
            desig = row["Designator"]
            fp = row["Footprint"]
            qty = int(row["Quantity"])
            pop = row["Population"]
            is_dnp = (pop == "DNP")
            plo, phi, note = ic_price_hints.get(comment, (0.05 if "0402" in fp else 1.5, 0.3 if "0402" in fp else 5.0,
                                                          "标准贴片料，优先选立创基础库降低换料费"))
            if is_dnp:
                plo, phi = 0, 0
                note = "【红线 DNP 不贴！】首版 SMT 严禁贴片，必须留空用于 DIY 分步安全上电（见表06与SOP手册）"
            z = (idx % 2 == 0)
            st_l = 7 if is_dnp else (12 if z else 0)
            st_c = 7 if is_dnp else (15 if z else 4)
            st_n = 7 if is_dnp else (14 if z else 6)
            st_m = 7 if is_dnp else (13 if z else 5)
            r = s_pcb.current_row + 1
            s_pcb.add_row([
                ("s", f"B{idx:02d}", st_c),
                ("s", "DNP安全跳线" if is_dnp else "SMT贴片料", st_c),
                ("s", comment, st_l),
                ("s", fp, st_c),
                ("n", qty, st_n),
                ("s", pop, st_c),
                ("n", plo, st_m),
                ("n", phi, st_m),
                ("f", f"E{r}*G{r}", st_m),
                ("f", f"E{r}*H{r}", st_m),
                ("s", desig[:32] + ("..." if len(desig) > 32 else ""), st_l),
                ("s", "见上方PCB-03汇总", st_c),
                ("s", note, st_l),
            ], height=30 if len(desig) < 30 else 38)

    # =========================================================================
    # SHEET 5: 05_工具五金与耗材
    # =========================================================================
    s_tools = SheetBuilder(
        "05_工具五金与耗材",
        [8, 16, 22, 26, 7, 7, 13, 13, 14, 14, 13, 14, 42],
        freeze_row=3,
    )
    s_tools.add_banner("Mochi Body · DIY 无硬件工程师必备安全调试工具、紧固件与线束耗材清单", style=1, height=30)
    s_tools.add_banner(
        "安全提醒：T01（可调限流直流稳压电源）和 T02（万用表）是给锂电池电源板做首版上电的保命工具，家里没有的务必购买！",
        style=7,
        height=26,
    )
    s_tools.add_row(
        [("s", h, 3) for h in [
            "编号", "类别", "名称", "推荐规格", "数量", "单位",
            "参考单价(低)", "参考单价(高)", "参考小计(低)", "参考小计(高)",
            "实际单价(填)", "实付小计", "用途与注意事项",
        ]],
        height=28,
    )
    tool_rows = [
        ("T01", "必买·保命工具", "可调限流直流稳压电源", "0–30 V / 0–5 A 数显（带 CC 恒流限流旋钮）", 1, "台",
         120, 220, "【绝对必买】用于 Stage 1–4 限流 200mA / 1A 首版上电及充当 3.8V 假电池，防止短路烧板起火；不可用手机快充头替代！"),
        ("T02", "必买·保命工具", "数字万用表", "普通三位半/四位半（带蜂鸣通断、电阻、直流电压档）", 1, "台",
         35, 90, "【绝对必买】Stage 0 测短路与各阶段验 3.3V / 5.0V / 电池极性；家里已有可改数量为 0"),
        ("T03", "焊接工具", "恒温电烙铁套装 + 0603 0Ω 跳线电阻", "60W 调温烙铁 + 细尖刀头 + 焊锡丝 + 0603 0Ω 电阻包", 1, "套",
         45, 110, "用于逐级闭合 RRC4 → R39 → RIP1 四个 0603 安全跳线及焊接排针/硅胶线；家里已有可改数量为 0"),
        ("T04", "紧固件", "M2 不锈钢内六角/十字螺丝盒装 + M2 热熔铜螺母", "M2×4/6/8/10 mm 套装 + M2×3×3.2 mm 热熔螺母", 1, "盒",
         18, 35, "固定 6 层电源板（4×M2 孔）、屏幕支架、舵机座与外壳；严控螺钉长度，禁止过长刺穿电池！"),
        ("T05", "安全防护", "阻燃硅胶缓冲/导热垫 + 防毛绒透声网布", "2 mm 厚阻燃硅胶垫（100×100mm）+ 细孔透气网布", 1, "份",
         15, 35, "硅胶垫贴在 RRC1130 电池仓内防震防压；透声网布用于进出气口与喇叭口防止 PP 棉钻入风扇/发热点"),
        ("T06", "线束接头", "特软硅胶线 + JST 端子线 + 热缩管", "22 AWG（红黑电源线）+ 26/28 AWG（信号线）+ JST-GH/SH + 热缩管", 1, "套",
         25, 50, "5V 舵机/功放/电池主干必须用 22 AWG 降压降；I2C/SPI/触摸信号用 26–28 AWG；所有焊点套热缩管防短路"),
        ("T07", "桌面调试耗材", "杜邦线 + 面包板 + 支持数据的 Type-C 线", "母-母/公-母杜邦线各1排 + 830孔面包板 + Type-C 数据线", 1, "套",
         20, 40, "第一批桌面联调 ESP32-S3 时使用；确认 Type-C 线带 D+/D- 数据功能，不要用纯充电线（无法烧录串口）"),
    ]
    t_start = s_tools.current_row + 1
    for i, row in enumerate(tool_rows):
        tid, cat, name, spec, qty, unit, plo, phi, note = row
        r = s_tools.current_row + 1
        z = (i % 2 == 1)
        st_l = 12 if z else 0
        st_c = 15 if z else 4
        st_n = 14 if z else 6
        st_m = 13 if z else 5
        s_tools.add_row([
            ("s", tid, st_c), ("s", cat, st_c), ("s", name, st_l), ("s", spec, st_l),
            ("n", qty, st_n), ("s", unit, st_c),
            ("n", plo, st_m), ("n", phi, st_m),
            ("f", f"E{r}*G{r}", st_m), ("f", f"E{r}*H{r}", st_m),
            ("b", None, 10), ("f", f"IF(K{r}=\"\",0,E{r}*K{r})", 10),
            ("s", note, st_l),
        ], height=38)
    t_end = s_tools.current_row
    r_tools_tot = s_tools.add_row([
        ("s", "总计", 8), ("s", "工具+五金", 8), ("s", "工具、紧固件与线束耗材合计（已有工具可将数量改为 0）", 8),
        ("s", "", 8), ("f", f"SUM(E{t_start}:E{t_end})", 8), ("s", "套", 8),
        ("s", "", 8), ("s", "", 8),
        ("f", f"SUM(I{t_start}:I{t_end})", 9), ("f", f"SUM(J{t_start}:J{t_end})", 9),
        ("s", "", 8), ("f", f"SUM(L{t_start}:L{t_end})", 11),
        ("s", "若已有万用表/烙铁/稳压电源，把对应行数量改为 0 即可自动扣减", 8),
    ], height=28)

    # =========================================================================
    # SHEET 6: 06_关键注意事项与安全检查
    # =========================================================================
    s_warn = SheetBuilder(
        "06_关键注意事项与安全检查",
        [8, 18, 26, 62, 14],
        freeze_row=3,
    )
    s_warn.add_banner("Mochi Body · 采购避坑、3D打印、嘉立创下单与 DIY 上电安全检查总表", style=1, height=30)
    s_warn.add_banner(
        "执行顺序建议：①先买第一批桌面联调件 + T07 跑通真机连 Mac Brain → ②再下嘉立创 6 层板 + RRC1130 电池 → ③最后做 3D 打印与毛绒打样。",
        style=2,
        height=26,
    )
    s_warn.add_row([("s", h, 3) for h in ["编号", "环节", "检查项", "具体执行要点与红线说明", "完成打勾"]], height=28)

    warn_rows = [
        ("C01", "采购避坑", "标准版不买任何 4G 部件",
         "V1 标准版纯 Wi-Fi/BLE，禁止购买 EC200U 4G 模块、SIM 卡座、LTE 天线或 4G 载板，固件已在编译期禁用 LTE 分支。", "□"),
        ("C02", "采购避坑", "彩屏必须选无触摸 3.3V 4-wire SPI",
         "BuyDisplay ER-TFTM024IPS-3 有多个电压/接口变体，下单务必勾「3.3V + 4-wire SPI + 无触摸」，核对 56.0×72.7mm 外框。", "□"),
        ("C03", "采购避坑", "RRC1130 必须同买配套接插件",
         "德国 RRC1130 (P/N 110019) 是硬壳金手指电池，必须同时买 2 颗 RRC-MC11-90-2 (P/N 210520) 座子，严禁用烙铁直接焊电池金属触点！", "□"),
        ("C04", "采购避坑", "Pololu 升压板买固定 5V 版 #2891",
         "Pololu U3V70F5 (#2891) 是固定 5V 输出，不要错买带电位器的可调版（高度超标且易震动漂移）。", "□"),
        ("C05", "采购避坑", "Adafruit #3421 替代 NRND 麦克风",
         "原 INMP441 已被 TDK 标为 NRND 且市面散板尺寸混乱，统一买原厂在产开源的 Adafruit #3421 (SPH0645LM4H)。", "□"),
        ("C06", "3D打印避坑", "严禁使用普通 PLA 打印机芯",
         "毛绒内部散热受限且电池/功放发热，机芯骨架必须用阻燃 PETG / ABS / 尼龙 PA12，禁止用 55℃ 软化的普通 PLA。", "□"),
        ("C07", "3D打印避坑", "以 B3-MD2 STEP 为准，别打旧软包托盘",
         "B3-MD1 下的 battery_tray/lid STL 是旧 5000mAh 尺寸；RRC1130 请直接用 output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step 拆件打印。", "□"),
        ("C08", "毛绒打样避坑", "可拆洗口 + 透气网布 + 8–12mm 填充",
         "毛绒外套底部留拉链/魔术贴口以便取出机芯维修；底部进风/顶部出风/喇叭口改用透声防毛绒网布；PP 棉厚 8–12mm 勿死塞。", "□"),
        ("C09", "嘉立创下单", "严格勾选 6 层沉金 + 免费 POFV",
         "上传 jlcpcb_gerber_PS3_6L_46x36mm.zip，必选：6 层 / 1.6mm / JLC06161H-3313 / 沉金 ENIG / 树脂塞孔盘中孔 POFV / 绿色阻焊。", "□"),
        ("C10", "嘉立创SMT红线", "4 颗安全跳线 R39/RIP1/RRC4/RRC5 必须不贴",
         "下单 SMT（建议贴 2 片）时人工复核 BOM 与预览图，确保 R39、RIP1、RRC4、RRC5 全部留空（DNP），绝对不能首版直接贴通！", "□"),
        ("C11", "上电红线·Stage 0", "通电前万用表查 4 组电源对地阻值",
         "不接电源不接电池，测 VBUS_RAW / VBAT_PROT / MAIN_5V / AON 对 GND 均无短路（>1kΩ），肉眼再查 4 颗 DNP 为空。", "□"),
        ("C12", "上电红线·Stage 1-2", "限流 200mA 的 5V 稳压电源逐级验证",
         "禁止用手机快充头！用可调稳压电源设 5.0V / 限流 200mA 接入 J1，先验 VUSB_3V3=3.3V，断电焊 RRC4 后再验 AON=3.3V（电流<60mA）。", "□"),
        ("C13", "上电红线·Stage 3-4", "先用 3.8V 假电池测漏电，最后再接真实 RRC1130",
         "用稳压电源调 3.8V/300mA 接 JBATT1 验静态电流<5mA；核验极性无误后再焊 R39（验 5V 三分支）与 RIP1（限流 1A 充电测温<45℃，全程有人值守，禁止塞入毛绒首充）。", "□"),
        ("C14", "联调提醒", "真机连 Mac Brain 0.8.0 必须先配 SNTP",
         "实体 ESP32-S3 烧录固件连局域网 wss://<Mac-LAN-IP>:8443/ws/body 前，需保证与 Mac 同一 Wi-Fi、完成 SNTP 对时、导入 Brain ca.pem 与独立设备密钥。", "□"),
    ]
    for i, (cid, stage, item, detail, chk) in enumerate(warn_rows):
        is_red = "红线" in stage or "严禁" in item
        st_l = 7 if is_red else (12 if i % 2 == 1 else 0)
        st_c = 7 if is_red else (15 if i % 2 == 1 else 4)
        s_warn.add_row([
            ("s", cid, st_c), ("s", stage, st_c), ("s", item, st_l), ("s", detail, st_l), ("s", chk, st_c)
        ], height=40)

    # =========================================================================
    # SHEET 1: 01_总览与预算汇总 (placed FIRST in workbook!)
    # =========================================================================
    s_sum = SheetBuilder(
        "01_总览与预算汇总",
        [10, 24, 16, 16, 16, 16, 16, 42],
        freeze_row=4,
    )
    s_sum.add_banner("Mochi Body 实体原型 · 采购、3D打印与嘉立创制板总预算表（2026-11-30）", style=1, height=32)
    s_sum.add_banner(
        "本表由各明细表公式自动联动汇总。参考价为基于公开官网/分销商/嘉立创/淘宝行情的估算区间（非正式报价，不含国际运费与税费）；"
        "你在各子表黄色单元格填入实际成交单价后，「实际实付总额」列会自动统计你的真实花费。",
        style=2,
        height=30,
    )
    s_sum.add_blank(8)
    s_sum.add_row(
        [("s", h, 3) for h in [
            "阶段", "采购 / 打样分类", "明细工作表", "参考预算(低,RMB)", "参考预算(高,RMB)",
            "实际实付(自动汇总)", "推荐执行时机", "阶段目标与核心说明",
        ]],
        height=28,
    )

    sum_start = s_sum.current_row + 1
    s_sum.add_row([
        ("s", "第一批", 16),
        ("s", "桌面真机联调电子件（7件）", 0),
        ("s", "02_电子与电池采购", 4),
        ("f", f"'02_电子与电池采购'!I{r_b1_sub}", 5),
        ("f", f"'02_电子与电池采购'!J{r_b1_sub}", 5),
        ("f", f"'02_电子与电池采购'!L{r_b1_sub}", 10),
        ("s", "立即可买（最省钱起步）", 4),
        ("s", "ESP32-S3 + 彩屏 + 麦 + 功放 + 喇叭 + 舵机 + 触摸；先用USB供电连 Mac Brain 跑通真机闭环", 0),
    ], height=34)
    s_sum.add_row([
        ("s", "第二批A", 4),
        ("s", "RRC1130 电池 + 座子 + 升压板", 12),
        ("s", "02_电子与电池采购", 15),
        ("f", f"'02_电子与电池采购'!I{r_b2_sub}", 13),
        ("f", f"'02_电子与电池采购'!J{r_b2_sub}", 13),
        ("f", f"'02_电子与电池采购'!L{r_b2_sub}", 10),
        ("s", "桌面联调满意后再买", 15),
        ("s", "德国认证 RRC1130 (3810mAh) + RRC-MC11-90-2 (2个) + Pololu #2891 固定5V升压板", 12),
    ], height=34)
    s_sum.add_row([
        ("s", "第二批B", 4),
        ("s", "嘉立创 6 层电源板打样 + 贴片", 0),
        ("s", "04_定制6层PCB打样贴片", 4),
        ("f", f"'04_定制6层PCB打样贴片'!I{r_pcb_tot}", 5),
        ("f", f"'04_定制6层PCB打样贴片'!J{r_pcb_tot}", 5),
        ("f", f"'04_定制6层PCB打样贴片'!L{r_pcb_tot}", 10),
        ("s", "与第二批A同步下单", 4),
        ("s", "46×36×1.6mm 6层沉金ENIG+免费POFV（0 DRC错误）；打5片空板、SMT双面贴2片（4颗DNP不贴）", 0),
    ], height=34)
    s_sum.add_row([
        ("s", "第三批", 4),
        ("s", "3D打印骨架 + 黑面罩 + 毛绒外套", 12),
        ("s", "03_3D打印与外观定制", 15),
        ("f", f"'03_3D打印与外观定制'!I{r_print_tot}", 13),
        ("f", f"'03_3D打印与外观定制'!J{r_print_tot}", 13),
        ("f", f"'03_3D打印与外观定制'!L{r_print_tot}", 10),
        ("s", "电路联调稳定后再打样", 15),
        ("s", "阻燃 PETG/PA12 机芯（按 B3-MD2 STEP 拆件）+ 深黑半透面罩 + 奶油团子来图毛绒打样", 12),
    ], height=34)
    s_sum.add_row([
        ("s", "必备配套", 4),
        ("s", "DIY 安全调试工具 + 五金线束", 0),
        ("s", "05_工具五金与耗材", 4),
        ("f", f"'05_工具五金与耗材'!I{r_tools_tot}", 5),
        ("f", f"'05_工具五金与耗材'!J{r_tools_tot}", 5),
        ("f", f"'05_工具五金与耗材'!L{r_tools_tot}", 10),
        ("s", "第一/二批前备齐", 4),
        ("s", "含 0–30V/5A 可调限流电源（上电保命必备）、万用表、烙铁、M2螺丝/螺母、硅胶线；已有工具可归零", 0),
    ], height=34)
    sum_end = s_sum.current_row

    s_sum.add_row([
        ("s", "总计", 8),
        ("s", "整机首版原型全部参考预算合计", 8),
        ("s", "全 4 张采购表联动", 8),
        ("f", f"SUM(D{sum_start}:D{sum_end})", 9),
        ("f", f"SUM(E{sum_start}:E{sum_end})", 9),
        ("f", f"SUM(F{sum_start}:F{sum_end})", 11),
        ("s", "分批投入风险最低", 8),
        ("s", "第一批仅需约 ¥284–¥438 即可把真 ESP32-S3 + 屏幕 + 音频 + 舵机 + Mac Brain 全跑通！", 8),
    ], height=32)

    s_sum.add_blank(12)
    s_sum.add_banner("首版打样 4 条绝对安全红线（详见工作表 06 与 docs/PS3_DIY_BRINGUP_SOP.md）", style=7, height=26)
    for line in [
        "1. 嘉立创 SMT 贴片时，R39 / RIP1 / RRC4 / RRC5 四处安全跳线必须保持不贴（DNP），绝不能首版直接连死！",
        "2. 首次给 PS3 电源板上电，严禁直接插电池或手机快充头！必须先万用表测短路，再用限流 200mA 的 5V 可调稳压电源逐级上电。",
        "3. 电池仓与机芯 3D 打印必须选用阻燃 PETG / ABS / 尼龙 PA12，禁止用耐温仅 55℃ 的普通 PLA；螺丝长度严禁触碰电池壳。",
        "4. 首次真实 RRC1130 充电测试必须在开放防火桌面、限流 1A 且全程有人值守测温（<45℃），禁止直接塞进毛绒里做首次充电。",
    ]:
        s_sum.add_banner(line, style=2, height=24)

    # Add sheets in exact user reading order: 01 -> 06
    for sb in (s_sum, s_elec, s_print, s_pcb, s_tools, s_warn):
        wb.add_sheet(sb)

    wb.write(OUT_XLSX)
    return OUT_XLSX


def verify_xlsx(path: Path) -> dict:
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        assert "[Content_Types].xml" in names
        assert "xl/workbook.xml" in names
        assert "xl/styles.xml" in names
        assert "xl/sharedStrings.xml" in names
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(zf.read(name))
        wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        sheets = [el.attrib["name"] for el in wb_xml.findall(".//m:sheet", ns)]
    return dict(
        file=str(path.relative_to(ROOT)),
        bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        sheets=sheets,
        xml_valid=True,
    )


def main():
    out = build_workbook()
    info = verify_xlsx(out)
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

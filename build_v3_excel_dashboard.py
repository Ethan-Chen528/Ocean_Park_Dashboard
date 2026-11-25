#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
纯 Python 标准库 OOXML Excel 看板生成器 (v3.0 四模块架构)
生成 10 个 Sheet、含动态 Excel 公式、4 张原生可交互 Excel 图表，以及高清简/粤双语 Sample 预览图嵌入。
零第三方依赖（不依赖 openpyxl / xlsxwriter / pandas）。
"""
# test
import os
import re
import shutil
import zipfile
import datetime
from xml.sax.saxutils import escape as xml_escape

ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean_xml_str(val):
    if val is None:
        return ""
    s = ILLEGAL_XML_RE.sub("", str(val))
    return xml_escape(s)


def col_letter(col_idx):
    """1-based column index -> Excel column letter (1->A, 27->AA)."""
    res = []
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


def cell_ref(row, col):
    return f"{col_letter(col)}{row}"


class SharedStrings:
    def __init__(self):
        self._map = {}
        self._list = []
        self.total_count = 0

    def add(self, text):
        s = ILLEGAL_XML_RE.sub("", "" if text is None else str(text))
        self.total_count += 1
        idx = self._map.get(s)
        if idx is None:
            idx = len(self._list)
            self._map[s] = idx
            self._list.append(s)
        return idx

    def to_xml(self):
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'count="{self.total_count}" uniqueCount="{len(self._list)}">',
        ]
        for s in self._list:
            esc = xml_escape(s)
            preserve = ' xml:space="preserve"' if (s.startswith(" ") or s.endswith(" ") or "\n" in s) else ""
            parts.append(f"<si><t{preserve}>{esc}</t></si>")
        parts.append("</sst>")
        return "".join(parts)


class SheetBuilder:
    def __init__(self, name, sst, freeze_row=0, show_gridlines=True):
        self.name = name
        self.sst = sst
        self.freeze_row = freeze_row
        self.show_gridlines = show_gridlines
        self.rows = {}       # row_idx -> dict[col_idx -> cell_xml]
        self.row_heights = {}
        self.col_widths = {}
        self.merges = []
        self.auto_filter = None
        self.drawing_rid = None
        self.max_row = 1
        self.max_col = 1

    def set_col_widths(self, widths_dict):
        for c, w in widths_dict.items():
            self.col_widths[c] = w

    def set_row_height(self, row, height):
        self.row_heights[row] = height

    def merge(self, r1, c1, r2, c2):
        self.merges.append(f"{cell_ref(r1, c1)}:{cell_ref(r2, c2)}")

    def set_cell(self, row, col, val, style=0, formula=None):
        self.max_row = max(self.max_row, row)
        self.max_col = max(self.max_col, col)
        ref = cell_ref(row, col)
        row_map = self.rows.setdefault(row, {})
        if formula is not None:
            f_clean = xml_escape(ILLEGAL_XML_RE.sub("", formula))
            if val is None or val == "":
                row_map[col] = f'<c r="{ref}" s="{style}"><f>{f_clean}</f></c>'
            elif isinstance(val, (int, float)):
                row_map[col] = f'<c r="{ref}" s="{style}"><f>{f_clean}</f><v>{val}</v></c>'
            else:
                v_clean = clean_xml_str(val)
                row_map[col] = f'<c r="{ref}" s="{style}" t="str"><f>{f_clean}</f><v>{v_clean}</v></c>'
            return

        if val is None or val == "":
            row_map[col] = f'<c r="{ref}" s="{style}"/>'
        elif isinstance(val, bool):
            row_map[col] = f'<c r="{ref}" s="{style}" t="b"><v>{1 if val else 0}</v></c>'
        elif isinstance(val, (int, float)):
            row_map[col] = f'<c r="{ref}" s="{style}"><v>{val}</v></c>'
        else:
            s_idx = self.sst.add(val)
            row_map[col] = f'<c r="{ref}" s="{style}" t="s"><v>{s_idx}</v></c>'

    def fill_merged_style(self, r1, c1, r2, c2, style):
        for rr in range(r1, r2 + 1):
            for cc in range(c1, c2 + 1):
                if (rr, cc) == (r1, c1):
                    continue
                self.set_cell(rr, cc, "", style=style)

    def to_xml(self):
        dim_ref = f"A1:{cell_ref(self.max_row, self.max_col)}"
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
            f'<dimension ref="{dim_ref}"/>',
            '<sheetViews>',
            f'<sheetView workbookViewId="0" showGridLines="{1 if self.show_gridlines else 0}">',
        ]
        if self.freeze_row > 0:
            parts.append(
                f'<pane ySplit="{self.freeze_row}" topLeftCell="A{self.freeze_row + 1}" '
                f'activePane="bottomLeft" state="frozen"/>'
            )
        parts.append('</sheetView></sheetViews>')
        parts.append('<sheetFormatPr defaultRowHeight="20"/>')

        if self.col_widths:
            parts.append('<cols>')
            for c in sorted(self.col_widths.keys()):
                w = self.col_widths[c]
                parts.append(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>')
            parts.append('</cols>')

        parts.append('<sheetData>')
        for r in sorted(self.rows.keys()):
            ht = self.row_heights.get(r)
            ht_attr = f' ht="{ht}" customHeight="1"' if ht else ""
            parts.append(f'<row r="{r}"{ht_attr}>')
            rmap = self.rows[r]
            for c in sorted(rmap.keys()):
                parts.append(rmap[c])
            parts.append('</row>')
        parts.append('</sheetData>')

        if self.auto_filter:
            parts.append(f'<autoFilter ref="{self.auto_filter}"/>')
        if self.merges:
            parts.append(f'<mergeCells count="{len(self.merges)}">')
            for m in self.merges:
                parts.append(f'<mergeCell ref="{m}"/>')
            parts.append('</mergeCells>')
        if self.drawing_rid:
            parts.append(f'<drawing r:id="{self.drawing_rid}"/>')

        parts.append('</worksheet>')
        return "".join(parts)


def build_styles_xml():
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="5">
    <numFmt numFmtId="164" formatCode="#,##0"/>
    <numFmt numFmtId="165" formatCode="#,##0.0"/>
    <numFmt numFmtId="166" formatCode="0.0%"/>
    <numFmt numFmtId="167" formatCode="+0.0%;-0.0%;0.0%"/>
    <numFmt numFmtId="168" formatCode="0.0"/>
  </numFmts>
  <fonts count="13">
    <font><sz val="10"/><color rgb="FF0F172A"/><name val="PingFang SC"/></font>
    <font><b/><sz val="16"/><color rgb="FFFFFFFF"/><name val="PingFang SC"/></font>
    <font><sz val="10"/><color rgb="FFCBD5E1"/><name val="PingFang SC"/></font>
    <font><b/><sz val="11"/><color rgb="FF1E3A8A"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FF0F172A"/><name val="PingFang SC"/></font>
    <font><b/><sz val="9.5"/><color rgb="FF64748B"/><name val="PingFang SC"/></font>
    <font><b/><sz val="16"/><color rgb="FF1E3A8A"/><name val="PingFang SC"/></font>
    <font><b/><sz val="16"/><color rgb="FFDC2626"/><name val="PingFang SC"/></font>
    <font><b/><sz val="16"/><color rgb="FF0D9488"/><name val="PingFang SC"/></font>
    <font><sz val="9"/><color rgb="FF475569"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FFDC2626"/><name val="PingFang SC"/></font>
    <font><i/><sz val="9.5"/><color rgb="FF475569"/><name val="PingFang SC"/></font>
  </fonts>
  <fills count="14">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF0F172A"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE0F2FE"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E3A8A"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF2F2"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFDC2626"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF7C3AED"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF0D9488"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFD97706"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF2563EB"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF64748B"/></patternFill></fill>
  </fills>
  <borders count="4">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="thin"><color rgb="FFE2E8F0"/></top>
      <bottom style="thin"><color rgb="FFE2E8F0"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="medium"><color rgb="FF0284C7"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="medium"><color rgb="FF1E3A8A"/></top>
      <bottom style="thin"><color rgb="FF1E3A8A"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="28">
    <!-- 0: Default -->
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="center"/></xf>
    <!-- 1: Banner Title -->
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>
    <!-- 2: Banner Sub -->
    <xf numFmtId="0" fontId="2" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>
    <!-- 3: Section Header -->
    <xf numFmtId="0" fontId="3" fillId="3" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>
    <!-- 4: Table Header -->
    <xf numFmtId="0" fontId="4" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <!-- 5: Text Left -->
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <!-- 6: Text Bold Left -->
    <xf numFmtId="0" fontId="5" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <!-- 7: Integer -->
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 8: Decimal 1 -->
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 9: Percentage 1 -->
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 10: Signed Percentage -->
    <xf numFmtId="167" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 11: Total Text -->
    <xf numFmtId="0" fontId="5" fillId="5" borderId="3" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <!-- 12: Total Integer -->
    <xf numFmtId="164" fontId="5" fillId="5" borderId="3" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 13: Total Percentage -->
    <xf numFmtId="166" fontId="5" fillId="5" borderId="3" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 14: KPI Label -->
    <xf numFmtId="0" fontId="6" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 15: KPI Val Navy -->
    <xf numFmtId="164" fontId="7" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 16: KPI Val Red Decimal -->
    <xf numFmtId="168" fontId="8" fillId="7" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 17: KPI Val Teal Pct -->
    <xf numFmtId="166" fontId="9" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 18: KPI Sub -->
    <xf numFmtId="0" fontId="10" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <!-- 19: Alert Decimal 1 -->
    <xf numFmtId="168" fontId="11" fillId="7" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 20: Alert Pct -->
    <xf numFmtId="166" fontId="11" fillId="7" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <!-- 21: Note Italic -->
    <xf numFmtId="0" fontId="12" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <!-- 22: Badge Red -->
    <xf numFmtId="0" fontId="4" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 23: Badge Purple -->
    <xf numFmtId="0" fontId="4" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 24: Badge Teal -->
    <xf numFmtId="0" fontId="4" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 25: Badge Amber -->
    <xf numFmtId="0" fontId="4" fillId="11" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 26: Badge Blue -->
    <xf numFmtId="0" fontId="4" fillId="12" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <!-- 27: Badge Slate -->
    <xf numFmtId="0" fontId="4" fillId="13" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>"""


def build_theme_xml():
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="OceanParkTheme">
  <a:themeElements>
    <a:clrScheme name="OceanPark">
      <a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
      <a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1E3A8A"/></a:dk2>
      <a:lt2><a:srgbClr val="F1F5F9"/></a:lt2>
      <a:accent1><a:srgbClr val="2563EB"/></a:accent1>
      <a:accent2><a:srgbClr val="0D9488"/></a:accent2>
      <a:accent3><a:srgbClr val="F97316"/></a:accent3>
      <a:accent4><a:srgbClr val="7C3AED"/></a:accent4>
      <a:accent5><a:srgbClr val="DC2626"/></a:accent5>
      <a:accent6><a:srgbClr val="64748B"/></a:accent6>
      <a:hlink><a:srgbClr val="0284C7"/></a:hlink>
      <a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="Standard">
      <a:majorFont><a:latin typeface="PingFang SC"/><a:ea typeface="PingFang SC"/><a:cs typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="PingFang SC"/><a:ea typeface="PingFang SC"/><a:cs typeface=""/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="Standard">
      <a:fillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
      </a:fillStyleLst>
      <a:lnStyleLst>
        <a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>
        <a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>
        <a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>
      </a:lnStyleLst>
      <a:effectStyleLst>
        <a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst/></a:effectStyle>
      </a:effectStyleLst>
      <a:bgFillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
      </a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
</a:theme>"""


def build_bar_chart_xml(title, bar_dir, cat_formula, categories, series_specs, val_num_fmt="0", show_legend=False):
    """
    bar_dir: 'col' (vertical columns) or 'bar' (horizontal bars)
    series_specs: list of dicts {name, val_formula, values, color_hex}
    """
    str_pts = "".join(
        f'<c:pt idx="{i}"><c:v>{clean_xml_str(cat)}</c:v></c:pt>'
        for i, cat in enumerate(categories)
    )
    ser_xml_list = []
    for idx, sp in enumerate(series_specs):
        num_pts = "".join(
            f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>'
            for i, v in enumerate(sp["values"])
        )
        ser_xml_list.append(f"""
        <c:ser>
          <c:idx val="{idx}"/>
          <c:order val="{idx}"/>
          <c:tx><c:v>{clean_xml_str(sp['name'])}</c:v></c:tx>
          <c:spPr><a:solidFill><a:srgbClr val="{sp['color_hex']}"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>
          <c:invertIfNegative val="0"/>
          <c:dLbls>
            <c:numFmt formatCode="{val_num_fmt}" sourceLinked="0"/>
            <c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/>
            <c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/>
          </c:dLbls>
          <c:cat>
            <c:strRef>
              <c:f>{clean_xml_str(cat_formula)}</c:f>
              <c:strCache><c:ptCount val="{len(categories)}"/>{str_pts}</c:strCache>
            </c:strRef>
          </c:cat>
          <c:val>
            <c:numRef>
              <c:f>{clean_xml_str(sp['val_formula'])}</c:f>
              <c:numCache>
                <c:formatCode>{val_num_fmt}</c:formatCode>
                <c:ptCount val="{len(sp['values'])}"/>
                {num_pts}
              </c:numCache>
            </c:numRef>
          </c:val>
        </c:ser>""")

    legend_xml = '<c:legend><c:legendPos val="t"/><c:overlay val="0"/></c:legend>' if show_legend else ""
    cat_pos = "l" if bar_dir == "bar" else "b"
    val_pos = "b" if bar_dir == "bar" else "l"
    cat_orient = "maxMin" if bar_dir == "bar" else "minMax"

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
              xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
              xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <c:lang val="zh-CN"/>
  <c:roundedCorners val="1"/>
  <c:chart>
    <c:title>
      <c:tx>
        <c:rich>
          <a:bodyPr/><a:lstStyle/>
          <a:p>
            <a:pPr><a:defRPr sz="1150" b="1"><a:solidFill><a:srgbClr val="0F172A"/></a:solidFill><a:latin typeface="PingFang SC"/><a:ea typeface="PingFang SC"/></a:defRPr></a:pPr>
            <a:r><a:rPr lang="zh-CN" sz="1150" b="1"><a:solidFill><a:srgbClr val="0F172A"/></a:solidFill><a:latin typeface="PingFang SC"/><a:ea typeface="PingFang SC"/></a:rPr><a:t>{clean_xml_str(title)}</a:t></a:r>
          </a:p>
        </c:rich>
      </c:tx>
      <c:overlay val="0"/>
    </c:title>
    <c:autoTitleDeleted val="0"/>
    <c:plotArea>
      <c:layout/>
      <c:barChart>
        <c:barDir val="{bar_dir}"/>
        <c:grouping val="clustered"/>
        <c:varyColors val="0"/>
        {''.join(ser_xml_list)}
        <c:gapWidth val="80"/>
        <c:axId val="1001"/>
        <c:axId val="1002"/>
      </c:barChart>
      <c:catAx>
        <c:axId val="1001"/>
        <c:scaling><c:orientation val="{cat_orient}"/></c:scaling>
        <c:delete val="0"/>
        <c:axPos val="{cat_pos}"/>
        <c:majorTickMark val="none"/>
        <c:minorTickMark val="none"/>
        <c:tickLblPos val="nextTo"/>
        <c:crossAx val="1002"/>
        <c:crosses val="autoZero"/>
        <c:auto val="1"/>
        <c:lblAlgn val="ctr"/>
        <c:lblOffset val="100"/>
      </c:catAx>
      <c:valAx>
        <c:axId val="1002"/>
        <c:scaling><c:orientation val="minMax"/></c:scaling>
        <c:delete val="0"/>
        <c:axPos val="{val_pos}"/>
        <c:majorGridlines><c:spPr><a:ln w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:ln></c:spPr></c:majorGridlines>
        <c:numFmt formatCode="{val_num_fmt}" sourceLinked="0"/>
        <c:majorTickMark val="none"/>
        <c:minorTickMark val="none"/>
        <c:tickLblPos val="nextTo"/>
        <c:crossAx val="1001"/>
        <c:crosses val="autoZero"/>
        <c:crossBetween val="between"/>
      </c:valAx>
    </c:plotArea>
    {legend_xml}
    <c:plotVisOnly val="1"/>
  </c:chart>
  <c:spPr>
    <a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>
    <a:ln w="9525"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:ln>
  </c:spPr>
</c:chartSpace>"""


def build_charts_drawing_xml(anchors):
    """anchors: list of (rid, c1, r1, c2, r2, name) — 0-based col/row."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
    ]
    for idx, (rid, c1, r1, c2, r2, name) in enumerate(anchors, start=1):
        parts.append(f"""
  <xdr:twoCellAnchor>
    <xdr:from><xdr:col>{c1}</xdr:col><xdr:colOff>60000</xdr:colOff><xdr:row>{r1}</xdr:row><xdr:rowOff>40000</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>{c2}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{r2}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro="">
      <xdr:nvGraphicFramePr>
        <xdr:cNvPr id="{idx + 1}" name="{clean_xml_str(name)}"/>
        <xdr:cNvGraphicFramePr/>
      </xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic>
        <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">
          <c:chart r:id="{rid}"/>
        </a:graphicData>
      </a:graphic>
    </xdr:graphicFrame>
    <xdr:clientData/>
  </xdr:twoCellAnchor>""")
    parts.append("</xdr:wsDr>")
    return "".join(parts)


def build_images_drawing_xml(pic_anchors):
    """pic_anchors: list of (rid, c1, r1, c2, r2, name) — 0-based col/row."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
    ]
    for idx, (rid, c1, r1, c2, r2, name) in enumerate(pic_anchors, start=1):
        parts.append(f"""
  <xdr:twoCellAnchor editAs="oneCell">
    <xdr:from><xdr:col>{c1}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{r1}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>{c2}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{r2}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:pic>
      <xdr:nvPicPr>
        <xdr:cNvPr id="{idx + 10}" name="{clean_xml_str(name)}"/>
        <xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr>
      </xdr:nvPicPr>
      <xdr:blipFill>
        <a:blip r:embed="{rid}"/>
        <a:stretch><a:fillRect/></a:stretch>
      </xdr:blipFill>
      <xdr:spPr>
        <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
      </xdr:spPr>
    </xdr:pic>
    <xdr:clientData/>
  </xdr:twoCellAnchor>""")
    parts.append("</xdr:wsDr>")
    return "".join(parts)


def build_v3_excel_workbooks(
    dashboard_xlsx_path,
    dataset_xlsx_path,
    audit_info,
    summary_kpis,
    persona_rows,
    persona_desc_map,
    funnel_pull_rows,
    funnel_friction_rows,
    funnel_upgrade_rows,
    consult_rows,
    inpark_rows,
    calendar_rows,
    nov_day_counts,
    hko_7day,
    cleaned_posts,
    post_export_fields,
    cleaned_comments,
    comment_export_fields,
    validation_rows,
    validation_export_fields,
    sample_png_path=None,
    sample_yue_png_path=None,
):
    sst = SharedStrings()
    n_posts = summary_kpis["n_posts"]
    n_comments = summary_kpis["n_comments"]

    # ------------------------------------------------------------------
    # Sheet 1: 00_可视化看板_Dashboard
    # ------------------------------------------------------------------
    s0 = SheetBuilder("00_可视化看板_Dashboard", sst, freeze_row=0, show_gridlines=False)
    s0.set_col_widths({
        1: 18, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14,
        7: 3,
        8: 18, 9: 14, 10: 14, 11: 14, 12: 14, 13: 14, 14: 14,
    })
    s0.set_row_height(1, 30)
    s0.set_row_height(2, 20)
    s0.set_row_height(4, 20)
    s0.set_row_height(5, 32)
    s0.set_row_height(6, 22)
    s0.set_row_height(8, 24)

    s0.merge(1, 1, 1, 14)
    s0.set_cell(1, 1, "环球影城小红书舆情四模块标准分析看板（v3.0 正式版）", style=1)
    s0.fill_merged_style(1, 1, 1, 14, style=1)

    s0.merge(2, 1, 2, 14)
    s0.set_cell(
        2, 1,
        f"对标目标：香港海洋公园（Ocean Park）Proposal 方向二 | 有效样本：{n_posts} 篇帖文 / {n_comments:,} 条评论 | "
        f"架构：1.MECE客群画像 × 2.游前决策动因 × 3.园内体验得分 × 4.日历假期与HKO 7日天气",
        style=2,
    )
    s0.fill_merged_style(2, 1, 2, 14, style=2)

    # Top 6 Live KPI Cards across cols 1..14 (each 2 cols wide, with col 7 spacer)
    kpi_defs = [
        (1, 2, "第一主客群: 暴走式游玩(互斥)", "='02_模块一_客群画像'!B5", summary_kpis["sp_posts"], 15,
         f"占全量 {summary_kpis['sp_cov']*100:.1f}% (已识别客群 39.8%)"),
        (3, 4, "跨城/跨境旅居客(正交轴2)", "='02_模块一_客群画像'!G10", summary_kpis["cross_posts"], 15,
         f"占全量 {summary_kpis['cross_cov']*100:.1f}% | 亲子跨城率 {summary_kpis['family_cross_pct']:.1f}%"),
        (5, 6, "秋假窗口(10月下旬-11月)", "='05_模块四_日期与天气'!B6", summary_kpis["autumn_posts"], 15,
         f"占全量 {summary_kpis['autumn_cov']*100:.1f}% | 关联评论 {summary_kpis['autumn_comms']:,}条"),
        (8, 9, "评论区行前咨询占比", "='03_模块二_游前决策'!B24/'01_数据质量与双园对比'!E6", round(summary_kpis["q_rate"], 4), 17,
         f"共 {summary_kpis['total_questions']:,} 条提问 | 确定出行 {summary_kpis['dated_intent_total']}条"),
        (10, 11, "实测体验得分最低维度 (满分100)", "='04_模块三_园内体验'!K9", round(summary_kpis["min_score_val"] * 100, 1), 16,
         f"{summary_kpis['min_score_name']} (跌 {summary_kpis['min_score_drop']*100:.1f}分)"),
        (12, 14, "实测差评条数最多维度", "='04_模块三_园内体验'!M5", summary_kpis["max_neg_cnt"], 15,
         f"1. 排队体验 ({summary_kpis['max_neg_likes']:,}赞) | 餐饮吐槽 10.5万赞"),
    ]
    for c1, c2, lbl, fml, cached, val_sty, sub in kpi_defs:
        s0.merge(4, c1, 4, c2)
        s0.set_cell(4, c1, lbl, style=14)
        s0.fill_merged_style(4, c1, 4, c2, style=14)
        s0.merge(5, c1, 5, c2)
        s0.set_cell(5, c1, cached, style=val_sty, formula=fml.lstrip("="))
        s0.fill_merged_style(5, c1, 5, c2, style=val_sty)
        s0.merge(6, c1, 6, c2)
        s0.set_cell(6, c1, sub, style=18)
        s0.fill_merged_style(6, c1, 6, c2, style=18)

    s0.merge(8, 1, 8, 14)
    s0.set_cell(8, 1, "核心四模块原生动态图表区（均直接联动各明细分析 Sheet，支持在 Excel 中实时筛选与二次美化；高清双语视觉快照见 Sheet「00B_高清看板预览_双语」）", style=3)
    s0.fill_merged_style(8, 1, 8, 14, style=3)
    s0.drawing_rid = "rId1"

    # Quick navigation & executive insights below charts (row 47+)
    s0.set_row_height(47, 24)
    s0.merge(47, 1, 47, 14)
    s0.set_cell(47, 1, "核心业务洞察摘要（对标香港海洋公园落地建议）", style=3)
    s0.fill_merged_style(47, 1, 47, 14, style=3)

    insights = [
        ("1. 客群画像 (MECE 100%)", "暴走式游玩 (23.4%) 与打卡出片 (18.4%) 是已识别客群两大主力；亲子家庭虽占 15.8%，但跨城/跨境旅居渗透率高达 40.5%，对确定性体验与错峰行程需求最刚性。"),
        ("2. 游前决策动因与转化", "入园第一拉力为 IP 情怀与独家项目 (64.3%)，但规则复杂/信息差 (60.3%) 构成最大劝退阻力；45.9% 帖文涉及优速通/酒店/行李/交通升级方案，评论区 37.4% 为行前决策提问。"),
        ("3. 园内体验与情绪落差", "所有 5 大维度实测得分均显著低于攻略预期：5. 天气与季节影响实测仅 58.7 分（唯一跌破 60 分及格线，跌 14.0 分）；1. 排队体验差评量最高 (179 条)；3. 餐饮/纪念品服务与定价虽均分最高 (69.3)，却引发 10.5 万赞爆款刺客吐槽。"),
        ("4. 日期与天气联动", "公共节假日因极度拥挤导致帖文 NSS 骤降至 +8.6%，而秋假窗口 (10月下旬-11月) 聚集 20.4% 帖文且满意度稳健 (+24.5%)；脚本内置香港天文台 (HKO) 未来 7 日天气 API，联网运行即可自动输出室内导流预警。"),
    ]
    for i, (m_title, m_desc) in enumerate(insights, start=48):
        s0.set_row_height(i, 28)
        s0.merge(i, 1, i, 2)
        s0.set_cell(i, 1, m_title, style=6)
        s0.fill_merged_style(i, 1, i, 2, style=6)
        s0.merge(i, 3, i, 14)
        s0.set_cell(i, 3, m_desc, style=5)
        s0.fill_merged_style(i, 3, i, 14, style=5)

    # ------------------------------------------------------------------
    # Sheet 2: 00B_高清看板预览_双语
    # ------------------------------------------------------------------
    s0b = SheetBuilder("00B_高清看板预览_双语", sst, freeze_row=0, show_gridlines=False)
    s0b.set_col_widths({c: 12 for c in range(1, 17)})
    s0b.set_row_height(1, 28)
    s0b.merge(1, 1, 1, 16)
    s0b.set_cell(1, 1, "高清可视化看板预览（上图：简体中文版 | 下图：香港繁體粵語版）", style=1)
    s0b.fill_merged_style(1, 1, 1, 16, style=1)

    s0b.set_row_height(2, 22)
    s0b.merge(2, 1, 2, 16)
    s0b.set_cell(2, 1, "图 1：简体中文版四模块看板（dashboard_schemeA_sample.png）", style=3)
    s0b.fill_merged_style(2, 1, 2, 16, style=3)

    s0b.set_row_height(46, 22)
    s0b.merge(46, 1, 46, 16)
    s0b.set_cell(46, 1, "圖 2：香港繁體粵語版四模組看板（dashboard_schemeA_sample_cantonese.png）", style=3)
    s0b.fill_merged_style(46, 1, 46, 16, style=3)
    s0b.set_cell(90, 1, " ", style=0)

    has_imgs = bool(sample_png_path and os.path.exists(sample_png_path) and sample_yue_png_path and os.path.exists(sample_yue_png_path))
    if has_imgs:
        s0b.drawing_rid = "rId1"

    # ------------------------------------------------------------------
    # Sheet 3: 01_数据质量与双园对比
    # ------------------------------------------------------------------
    s1 = SheetBuilder("01_数据质量与双园对比", sst, freeze_row=0)
    s1.set_col_widths({1: 28, 2: 16, 3: 16, 4: 16, 5: 16, 6: 16, 7: 26})
    s1.set_row_height(1, 28)
    s1.merge(1, 1, 1, 7)
    s1.set_cell(1, 1, "一、 数据清洗质量审计与双园样本分布", style=1)
    s1.fill_merged_style(1, 1, 1, 7, style=1)

    s1.set_row_height(3, 24)
    s1.merge(3, 1, 3, 7)
    s1.set_cell(3, 1, "1.1 原始数据合并去重与有效保留率审计", style=3)
    s1.fill_merged_style(3, 1, 3, 7, style=3)

    h1 = ["数据类型", "原始总记录", "重复剔除", "无效/空值剔除", "最终有效样本", "有效保留率", "数据来源文件"]
    s1.set_row_height(4, 24)
    for ci, h in enumerate(h1, 1):
        s1.set_cell(4, ci, h, style=4)

    audit_rows = [
        ("小红书帖文 (Posts)", audit_info["raw_posts"], audit_info["dup_posts"], audit_info["drop_posts"],
         n_posts, "search_contents_2026-11-17/18.csv"),
        ("小红书评论 (Comments)", audit_info["raw_comments"], audit_info["dup_comments"], audit_info["drop_comments"],
         n_comments, "search_comments_2026-11-17/18.csv"),
    ]
    for ri, (dtype, raw_c, dup_c, drp_c, fin_c, src_f) in enumerate(audit_rows, start=5):
        s1.set_row_height(ri, 22)
        s1.set_cell(ri, 1, dtype, style=6)
        s1.set_cell(ri, 2, raw_c, style=7)
        s1.set_cell(ri, 3, dup_c, style=7)
        s1.set_cell(ri, 4, drp_c, style=7)
        s1.set_cell(ri, 5, fin_c, style=7, formula=f"B{ri}-C{ri}-D{ri}")
        s1.set_cell(ri, 6, round(fin_c / max(raw_c, 1), 4), style=9, formula=f"E{ri}/B{ri}")
        s1.set_cell(ri, 7, src_f, style=5)

    # 1.2 双园对比
    s1.set_row_height(9, 24)
    s1.merge(9, 1, 9, 7)
    s1.set_cell(9, 1, "1.2 双园（北京环球影城 USB vs 大阪环球影城 USJ）样本分布与情绪基线", style=3)
    s1.fill_merged_style(9, 1, 9, 7, style=3)

    h1b = ["园区归属", "有效帖文数", "帖文占比", "有效评论数", "评论占比", "帖文正面率", "帖文 NSS"]
    s1.set_row_height(10, 24)
    for ci, h in enumerate(h1b, 1):
        s1.set_cell(10, ci, h, style=4)

    parks = ["北京环球影城(USB)", "大阪环球影城(USJ)", "通用/未区分"]
    for idx_p, pk in enumerate(parks, start=11):
        ps = [p for p in cleaned_posts if p["park"] == pk]
        cs = [c for c in cleaned_comments if c["park"] == pk]
        pc = max(len(ps), 1)
        pos_r = sum(1 for p in ps if p["sentiment"] == "正面") / pc
        neg_r = sum(1 for p in ps if p["sentiment"] == "负面") / pc
        s1.set_row_height(idx_p, 22)
        s1.set_cell(idx_p, 1, pk, style=6)
        s1.set_cell(idx_p, 2, len(ps), style=7)
        s1.set_cell(idx_p, 3, round(len(ps) / n_posts, 4), style=9, formula=f"B{idx_p}/$B$14")
        s1.set_cell(idx_p, 4, len(cs), style=7)
        s1.set_cell(idx_p, 5, round(len(cs) / n_comments, 4), style=9, formula=f"D{idx_p}/$D$14")
        s1.set_cell(idx_p, 6, round(pos_r, 4), style=9)
        s1.set_cell(idx_p, 7, round(pos_r - neg_r, 4), style=10)

    s1.set_row_height(14, 22)
    s1.set_cell(14, 1, "全量合计", style=11)
    s1.set_cell(14, 2, n_posts, style=12, formula="SUM(B11:B13)")
    s1.set_cell(14, 3, 1.0, style=13, formula="SUM(C11:C13)")
    s1.set_cell(14, 4, n_comments, style=12, formula="SUM(D11:D13)")
    s1.set_cell(14, 5, 1.0, style=13, formula="SUM(E11:E13)")
    tot_pos_r = sum(1 for p in cleaned_posts if p["sentiment"] == "正面") / n_posts
    tot_neg_r = sum(1 for p in cleaned_posts if p["sentiment"] == "负面") / n_posts
    s1.set_cell(14, 6, round(tot_pos_r, 4), style=13)
    s1.set_cell(14, 7, round(tot_pos_r - tot_neg_r, 4), style=13)

    # ------------------------------------------------------------------
    # Sheet 4: 02_模块一_客群画像
    # ------------------------------------------------------------------
    s2 = SheetBuilder("02_模块一_客群画像", sst, freeze_row=4)
    s2.set_col_widths({
        1: 20, 2: 12, 3: 13, 4: 15, 5: 11, 6: 11, 7: 13, 8: 13, 9: 13, 10: 12,
        11: 13, 12: 13, 13: 13, 14: 12, 15: 44
    })
    s2.set_row_height(1, 28)
    s2.merge(1, 1, 1, 15)
    s2.set_cell(1, 1, "模块一：客群画像（五大互斥 MECE 主客群 100% × 跨城旅居属性 × 三段式 100% 星期分布）", style=1)
    s2.fill_merged_style(1, 1, 1, 15, style=1)

    s2.set_row_height(3, 24)
    s2.merge(3, 1, 3, 15)
    s2.set_cell(3, 1, "1.1 正交双轴客群矩阵（所有互斥主客群合计 = 100.0%；右侧三段星期横向合计 = 100.0%）", style=3)
    s2.fill_merged_style(3, 1, 3, 15, style=3)

    h2 = [
        "互斥主客群", "帖文数", "全量占比", "占已识别客群比", "北环(USB)", "阪环(USJ)",
        "跨城/跨境帖数", "跨城/跨境占比", "篇均收藏", "帖文 NSS",
        "周二-四错峰", "周一/五衔接", "周末(六-日)", "星期合计", "客群核心特征定义"
    ]
    s2.set_row_height(4, 28)
    for ci, h in enumerate(h2, 1):
        s2.set_cell(4, ci, h, style=4)

    identified_posts = sum(r["posts"] for r in persona_rows if "泛大众" not in r["name"])
    for idx, r in enumerate(persona_rows, start=5):
        s2.set_row_height(idx, 24)
        is_gen = "泛大众" in r["name"]
        s2.set_cell(idx, 1, r["name"], style=6)
        s2.set_cell(idx, 2, r["posts"], style=7)
        s2.set_cell(idx, 3, round(r["cov"], 4), style=9, formula=f"B{idx}/$B$10")
        if is_gen:
            s2.set_cell(idx, 4, "—", style=5)
        else:
            s2.set_cell(idx, 4, round(r["posts"] / max(identified_posts, 1), 4), style=9, formula=f"B{idx}/SUM($B$5:$B$8)")
        s2.set_cell(idx, 5, r["usb"], style=7)
        s2.set_cell(idx, 6, r["usj"], style=7)
        s2.set_cell(idx, 7, r["cross_cnt"], style=7)
        s2.set_cell(idx, 8, round(r["cross_share"], 4), style=9, formula=f"G{idx}/B{idx}")
        s2.set_cell(idx, 9, round(r["avg_coll"], 1), style=8)
        s2.set_cell(idx, 10, round(r["nss"], 4), style=10)
        s2.set_cell(idx, 11, round(r["midweek_share"], 4), style=9)
        s2.set_cell(idx, 12, round(r["monfri_share"], 4), style=9)
        s2.set_cell(idx, 13, round(r["weekend_share"], 4), style=9)
        s2.set_cell(idx, 14, 1.0, style=9, formula=f"SUM(K{idx}:M{idx})")
        s2.set_cell(idx, 15, persona_desc_map.get(r["name"], ""), style=5)

    # Total row (row 10)
    s2.set_row_height(10, 24)
    s2.set_cell(10, 1, "全量合计 (MECE=100%)", style=11)
    s2.set_cell(10, 2, n_posts, style=12, formula="SUM(B5:B9)")
    s2.set_cell(10, 3, 1.0, style=13, formula="SUM(C5:C9)")
    s2.set_cell(10, 4, 1.0, style=13, formula="SUM(D5:D8)")
    s2.set_cell(10, 5, sum(r["usb"] for r in persona_rows), style=12, formula="SUM(E5:E9)")
    s2.set_cell(10, 6, sum(r["usj"] for r in persona_rows), style=12, formula="SUM(F5:F9)")
    tot_cross = sum(r["cross_cnt"] for r in persona_rows)
    s2.set_cell(10, 7, tot_cross, style=12, formula="SUM(G5:G9)")
    s2.set_cell(10, 8, round(tot_cross / n_posts, 4), style=13, formula="G10/B10")
    s2.set_cell(10, 9, round(sum(p["collected_num"] for p in cleaned_posts) / n_posts, 1), style=12)
    s2.set_cell(10, 10, round(tot_pos_r - tot_neg_r, 4), style=13)
    tot_mid = sum(1 for p in cleaned_posts if p["day_type"] == "周中错峰(二-四)") / n_posts
    tot_mf = sum(1 for p in cleaned_posts if p["day_type"] == "周一/周五衔接") / n_posts
    tot_wk = sum(1 for p in cleaned_posts if p["day_type"] == "周末") / n_posts
    s2.set_cell(10, 11, round(tot_mid, 4), style=13)
    s2.set_cell(10, 12, round(tot_mf, 4), style=13)
    s2.set_cell(10, 13, round(tot_wk, 4), style=13)
    s2.set_cell(10, 14, 1.0, style=13, formula="SUM(K10:M10)")
    s2.set_cell(10, 15, "注：同时命中打卡与暴走式游玩特征时，按关键词权重判归更高一类，杜绝交叉虚高", style=21)

    # ------------------------------------------------------------------
    # Sheet 5: 03_模块二_游前决策
    # ------------------------------------------------------------------
    s3 = SheetBuilder("03_模块二_游前决策", sst, freeze_row=4)
    s3.set_col_widths({1: 18, 2: 40, 3: 14, 4: 13, 5: 14, 6: 14, 7: 14})
    s3.set_row_height(1, 28)
    s3.merge(1, 1, 1, 7)
    s3.set_cell(1, 1, "模块二：游前决策动因与转化（1.入园拉力 / 2.劝退阻滞 / 3.消费升级 + 评论区咨询卡点）", style=1)
    s3.fill_merged_style(1, 1, 1, 7, style=1)

    s3.set_row_height(3, 24)
    s3.merge(3, 1, 3, 7)
    s3.set_cell(3, 1, "2.1 游前三大核心动因漏斗（注：3.1 已纳入交通方案，2.1 已纳入单人/抢券/顶门信息差）", style=3)
    s3.fill_merged_style(3, 1, 3, 7, style=3)

    h3 = ["决策层级", "具体决策因子", "帖文提及数", "全量覆盖率", "篇均收藏", "关联评论提及", "帖文 NSS"]
    s3.set_row_height(4, 26)
    for ci, h in enumerate(h3, 1):
        s3.set_cell(4, ci, h, style=4)

    all_funnel = (
        [("1. 入园拉力", r) for r in funnel_pull_rows]
        + [("2. 劝退阻滞", r) for r in funnel_friction_rows]
        + [("3. 消费升级", r) for r in funnel_upgrade_rows]
    )
    for idx, (layer, r) in enumerate(all_funnel, start=5):
        s3.set_row_height(idx, 23)
        s3.set_cell(idx, 1, layer, style=6)
        s3.set_cell(idx, 2, r["name"], style=5)
        s3.set_cell(idx, 3, r["posts"], style=7)
        s3.set_cell(idx, 4, round(r["cov"], 4), style=9, formula=f"C{idx}/'01_数据质量与双园对比'!$E$5")
        s3.set_cell(idx, 5, round(r["avg_coll"], 1), style=8)
        s3.set_cell(idx, 6, r["comments"], style=7)
        s3.set_cell(idx, 7, round(r["nss"], 4), style=10)

    # 2.2 评论区行前决策咨询卡点 (rows 15..24)
    s3.set_row_height(14, 24)
    s3.merge(14, 1, 14, 7)
    s3.set_cell(14, 1, "2.2 评论区行前决策咨询卡点分布（共识别 8 类高频提问，含明确出行日期意向跟踪）", style=3)
    s3.fill_merged_style(14, 1, 14, 7, style=3)

    h3b = ["咨询卡点主题", "提问评论条数", "占总提问比", "累计获赞数", "优先级标签"]
    s3.set_row_height(15, 24)
    s3.merge(15, 1, 15, 2)
    s3.set_cell(15, 1, h3b[0], style=4)
    s3.fill_merged_style(15, 1, 15, 2, style=4)
    s3.set_cell(15, 3, h3b[1], style=4)
    s3.set_cell(15, 4, h3b[2], style=4)
    s3.set_cell(15, 5, h3b[3], style=4)
    s3.merge(15, 6, 15, 7)
    s3.set_cell(15, 6, h3b[4], style=4)
    s3.fill_merged_style(15, 6, 15, 7, style=4)

    for idx, cr in enumerate(consult_rows, start=16):
        s3.set_row_height(idx, 22)
        s3.merge(idx, 1, idx, 2)
        s3.set_cell(idx, 1, cr["topic"], style=6 if idx < 20 else 5)
        s3.fill_merged_style(idx, 1, idx, 2, style=6 if idx < 20 else 5)
        s3.set_cell(idx, 3, cr["cnt"], style=7)
        s3.set_cell(idx, 4, round(cr["share"], 4), style=9, formula=f"C{idx}/$C$24")
        s3.set_cell(idx, 5, cr["likes"], style=7)
        prio = "Top 4 核心卡点" if idx < 20 else "常规行前咨询"
        s3.merge(idx, 6, idx, 7)
        s3.set_cell(idx, 6, prio, style=5)
        s3.fill_merged_style(idx, 6, idx, 7, style=5)

    # Row 24: Total questions (consult_rows has 8 rows -> 16..23; total = row 24)
    tot_q_row = 16 + len(consult_rows)
    s3.set_row_height(tot_q_row, 24)
    s3.set_cell(tot_q_row, 1, "行前提问评论总计 (含其他泛问)", style=11)
    s3.set_cell(tot_q_row, 2, summary_kpis["total_questions"], style=12)
    s3.set_cell(tot_q_row, 3, sum(c["cnt"] for c in consult_rows), style=12, formula=f"SUM(C16:C{tot_q_row - 1})")
    s3.set_cell(tot_q_row, 4, round(sum(c["share"] for c in consult_rows), 4), style=13, formula=f"SUM(D16:D{tot_q_row - 1})")
    s3.set_cell(tot_q_row, 5, sum(c["likes"] for c in consult_rows), style=12, formula=f"SUM(E16:E{tot_q_row - 1})")
    s3.merge(tot_q_row, 6, tot_q_row, 7)
    s3.set_cell(tot_q_row, 6, f"明确近期出行意向: {summary_kpis['dated_intent_total']} 条", style=11)
    s3.fill_merged_style(tot_q_row, 6, tot_q_row, 7, style=11)

    # ------------------------------------------------------------------
    # Sheet 6: 04_模块三_园内体验
    # ------------------------------------------------------------------
    s4 = SheetBuilder("04_模块三_园内体验", sst, freeze_row=4)
    s4.set_col_widths({
        1: 26, 2: 11, 3: 11, 4: 11, 5: 11, 6: 13,
        7: 11, 8: 11, 9: 11, 10: 11, 11: 13, 12: 13,
        13: 12, 14: 14, 15: 16, 16: 16
    })
    s4.set_row_height(1, 28)
    s4.merge(1, 1, 1, 16)
    s4.set_cell(1, 1, "模块三：园内体验与情绪落差（好中差分布 × 百分制体验得分 × 差评共鸣与原声）", style=1)
    s4.fill_merged_style(1, 1, 1, 16, style=1)

    s4.set_row_height(3, 24)
    s4.merge(3, 1, 3, 16)
    s4.set_cell(3, 1, "3.1 五大园内体验维度：帖文预期 vs 评论实测（得分公式 = 好评%×100 + 中立%×60 + 差评%×20，即原5分制按满分100折算，60分为及格线）", style=3)
    s4.fill_merged_style(3, 1, 3, 16, style=3)

    h4 = [
        "园内体验维度",
        "帖文提及", "帖文好评%", "帖文中立%", "帖文差评%", "预期得分(满分100)",
        "评论提及", "评论好评%", "评论中立%", "评论差评%", "实测得分(满分100)",
        "得分落差(降幅)", "实测差评条数", "差评累计点赞", "高频好评原声", "高频吐槽原声"
    ]
    s4.set_row_height(4, 28)
    for ci, h in enumerate(h4, 1):
        s4.set_cell(4, ci, h, style=4)

    for idx, r in enumerate(inpark_rows, start=5):
        s4.set_row_height(idx, 24)
        exp_sc = round(r["post_score_pct"] * 100, 1)
        act_sc = round(r["comm_score_pct"] * 100, 1)
        drp_sc = round(r["score_drop_pct"] * 100, 1)
        is_low = act_sc < 60.0
        s4.set_cell(idx, 1, r["aspect"], style=6)
        s4.set_cell(idx, 2, r["posts"], style=7)
        s4.set_cell(idx, 3, round(r["post_pos_rate"], 4), style=9)
        s4.set_cell(idx, 4, round(r["post_neu_rate"], 4), style=9)
        s4.set_cell(idx, 5, round(r["post_neg_rate"], 4), style=9)
        s4.set_cell(idx, 6, exp_sc, style=8, formula=f"ROUND(C{idx}*100+D{idx}*60+E{idx}*20,1)")
        s4.set_cell(idx, 7, r["comments"], style=7)
        s4.set_cell(idx, 8, round(r["comm_pos_rate"], 4), style=9)
        s4.set_cell(idx, 9, round(r["comm_neu_rate"], 4), style=9)
        s4.set_cell(idx, 10, round(r["comm_neg_rate"], 4), style=20 if r["comm_neg_rate"] > r["comm_pos_rate"] else 9)
        s4.set_cell(idx, 11, act_sc, style=19 if is_low else 8, formula=f"ROUND(H{idx}*100+I{idx}*60+J{idx}*20,1)")
        s4.set_cell(idx, 12, drp_sc, style=19 if drp_sc >= 12.0 else 8, formula=f"ROUND(F{idx}-K{idx},1)")
        s4.set_cell(idx, 13, r["comm_neg_cnt"], style=7)
        s4.set_cell(idx, 14, r["comm_neg_likes"], style=19 if r["comm_neg_likes"] >= 10000 else 7)
        s4.set_cell(idx, 15, "/".join(r["pos_voice"]) if r["pos_voice"] else "—", style=5)
        s4.set_cell(idx, 16, "/".join(r["neg_voice"]) if r["neg_voice"] else "—", style=5)

    s4.set_row_height(11, 24)
    s4.merge(11, 1, 11, 16)
    s4.set_cell(
        11, 1,
        "解读说明：百分制得分由 5 分制赋值（正面=5分, 中立=3分, 负面=1分）除以 5 乘以 100 得出，等价于 正面%×100 + 中立%×60 + 负面%×20。60 分对应中立及格线；5. 天气与季节影响实测 58.7 分（唯一跌破 60 分）。",
        style=21,
    )
    s4.fill_merged_style(11, 1, 11, 16, style=21)

    # ------------------------------------------------------------------
    # Sheet 7: 05_模块四_日期与天气
    # ------------------------------------------------------------------
    s5 = SheetBuilder("05_模块四_日期与天气", sst, freeze_row=4)
    s5.set_col_widths({1: 24, 2: 12, 3: 12, 4: 13, 5: 13, 6: 13, 7: 13, 8: 16})
    s5.set_row_height(1, 28)
    s5.merge(1, 1, 1, 8)
    s5.set_cell(1, 1, "模块四：日期与天气（日历假期筛选分布 × 2026年11月热力 × 香港天文台 HKO 未来7日天气）", style=1)
    s5.fill_merged_style(1, 1, 1, 8, style=1)

    s5.set_row_height(3, 24)
    s5.merge(3, 1, 3, 8)
    s5.set_cell(3, 1, "4.1 全量历史日历假期类型分布与颜色图例映射", style=3)
    s5.fill_merged_style(3, 1, 3, 8, style=3)

    h5 = ["日历类型", "帖文数", "全量占比", "关联评论数", "篇均总互动", "篇均收藏", "帖文 NSS", "看板颜色图例"]
    s5.set_row_height(4, 26)
    for ci, h in enumerate(h5, 1):
        s5.set_cell(4, ci, h, style=4)

    badge_style_map = {
        "公共节假日": (22, "红色 · 公共节假日"),
        "秋假窗口(10月下旬-11月)": (23, "紫色 · 秋假窗口"),
        "暑期假期(7-8月)": (24, "青色 · 暑期假期"),
        "大陆调休补班日": (25, "橙色 · 调休补班"),
        "常规周末": (26, "蓝色 · 常规周末"),
        "常规工作日": (27, "灰色 · 常规工作日"),
    }
    for idx, cr in enumerate(calendar_rows, start=5):
        s5.set_row_height(idx, 23)
        b_sty, b_txt = badge_style_map.get(cr["type"], (5, "常规"))
        s5.set_cell(idx, 1, cr["type"], style=6)
        s5.set_cell(idx, 2, cr["posts"], style=7)
        s5.set_cell(idx, 3, round(cr["cov"], 4), style=9, formula=f"B{idx}/$B$11")
        s5.set_cell(idx, 4, cr["comments"], style=7)
        s5.set_cell(idx, 5, round(cr["avg_inter"], 1), style=8)
        s5.set_cell(idx, 6, round(cr["avg_coll"], 1), style=8)
        s5.set_cell(idx, 7, round(cr["nss"], 4), style=20 if cr["nss"] < 0.12 else 10)
        s5.set_cell(idx, 8, b_txt, style=b_sty)

    s5.set_row_height(11, 24)
    s5.set_cell(11, 1, "全量合计", style=11)
    s5.set_cell(11, 2, n_posts, style=12, formula="SUM(B5:B10)")
    s5.set_cell(11, 3, 1.0, style=13, formula="SUM(C5:C10)")
    s5.set_cell(11, 4, n_comments, style=12, formula="SUM(D5:D10)")
    s5.set_cell(11, 5, round(sum(p["interaction_total"] for p in cleaned_posts) / n_posts, 1), style=12)
    s5.set_cell(11, 6, round(sum(p["collected_num"] for p in cleaned_posts) / n_posts, 1), style=12)
    s5.set_cell(11, 7, round(tot_pos_r - tot_neg_r, 4), style=13)
    s5.set_cell(11, 8, "可视化图仅显示颜色", style=11)

    # 4.2 香港天文台未来一周 (7天) 天气
    s5.set_row_height(13, 24)
    s5.merge(13, 1, 13, 8)
    s5.set_cell(13, 1, f"4.2 香港天文台 (HKO) 未来一周（7天）天气预报接口表 | 当前状态：{hko_7day['source']}", style=3)
    s5.fill_merged_style(13, 1, 13, 8, style=3)

    h5b = ["预报日期", "星期", "天气概况", "温度区间", "降雨概率 (PSR)", "户外/室内导流建议", "数据来源", "接入模式"]
    s5.set_row_height(14, 24)
    for ci, h in enumerate(h5b, 1):
        s5.set_cell(14, ci, h, style=4)

    for idx, d in enumerate(hko_7day["days"][:7], start=15):
        s5.set_row_height(idx, 22)
        s5.set_cell(idx, 1, d["date"], style=6)
        s5.set_cell(idx, 2, d["weekday"], style=5)
        s5.set_cell(idx, 3, d["weather"], style=5)
        s5.set_cell(idx, 4, d["temp_range"], style=5)
        s5.set_cell(idx, 5, d["psr"], style=5)
        s5.set_cell(idx, 6, d["risk"], style=5)
        s5.set_cell(idx, 7, "HKO Open Data (fnd)", style=5)
        s5.set_cell(idx, 8, "实时联网" if hko_7day["status"] == "live" else "离线占位·联网自动刷新", style=5)

    # 4.3 2026年11月日历热力明细 (rows 24..54)
    s5.set_row_height(23, 24)
    s5.merge(23, 1, 23, 8)
    s5.set_cell(23, 1, "4.3 2026年11月逐日发帖热力明细（支撑微缩日历筛选）", style=3)
    s5.fill_merged_style(23, 1, 23, 8, style=3)
    s5.set_row_height(24, 24)
    for ci, h in enumerate(["日期", "星期", "日历窗口属性", "当日发帖数"], 1):
        s5.set_cell(24, ci, h, style=4)

    wd_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    for day_num in range(1, 31):
        r_idx = 24 + day_num
        dt = datetime.date(2026, 11, day_num)
        d_str = dt.strftime("%Y-%m-%d")
        if 1 <= day_num <= 18:
            win_lbl = "秋假窗口(10月下旬-11月)"
        elif 20 <= day_num <= 26:
            win_lbl = "未来7日 HKO 预报窗"
        elif dt.weekday() >= 5:
            win_lbl = "常规周末"
        else:
            win_lbl = "常规工作日"
        s5.set_cell(r_idx, 1, d_str, style=5)
        s5.set_cell(r_idx, 2, wd_cn[dt.weekday()], style=5)
        s5.set_cell(r_idx, 3, win_lbl, style=5)
        s5.set_cell(r_idx, 4, nov_day_counts.get(d_str, 0), style=7)

    # ------------------------------------------------------------------
    # Sheet 8: 06_清洗后帖文明细
    # ------------------------------------------------------------------
    s6 = SheetBuilder("06_清洗后帖文明细", sst, freeze_row=1)
    post_int_cols = {"keyword_hit_count", "publish_hour", "text_length", "liked_num", "collected_num", "comment_num", "share_num", "interaction_total", "is_cross_border"}
    post_flt_cols = {"collect_like_ratio", "comment_like_ratio", "sentiment_score", "weighted_pain_score"}
    s6.set_row_height(1, 26)
    s6.set_col_widths({ci: (28 if f in ("clean_title", "clean_desc", "previsit_pull_drivers", "inpark_aspects", "note_url") else 15) for ci, f in enumerate(post_export_fields, 1)})
    for ci, f in enumerate(post_export_fields, 1):
        s6.set_cell(1, ci, f, style=4)
    for ri, row in enumerate(cleaned_posts, start=2):
        for ci, f in enumerate(post_export_fields, 1):
            v = row.get(f, "")
            if f in post_int_cols:
                s6.set_cell(ri, ci, int(v) if v != "" else 0, style=7)
            elif f in post_flt_cols:
                s6.set_cell(ri, ci, float(v) if v != "" else 0.0, style=8)
            else:
                s6.set_cell(ri, ci, v, style=5)
    s6.auto_filter = f"A1:{cell_ref(len(cleaned_posts) + 1, len(post_export_fields))}"

    # ------------------------------------------------------------------
    # Sheet 9: 07_清洗后评论明细
    # ------------------------------------------------------------------
    s7 = SheetBuilder("07_清洗后评论明细", sst, freeze_row=1)
    comm_int_cols = {"comment_hour", "text_length", "like_num", "sub_comment_num", "is_cross_border"}
    comm_flt_cols = {"sentiment_score", "weighted_pain_score"}
    s7.set_row_height(1, 26)
    s7.set_col_widths({ci: (32 if f in ("clean_content", "note_title", "inpark_aspects") else 15) for ci, f in enumerate(comment_export_fields, 1)})
    for ci, f in enumerate(comment_export_fields, 1):
        s7.set_cell(1, ci, f, style=4)
    for ri, row in enumerate(cleaned_comments, start=2):
        for ci, f in enumerate(comment_export_fields, 1):
            v = row.get(f, "")
            if f in comm_int_cols:
                s7.set_cell(ri, ci, int(v) if v != "" else 0, style=7)
            elif f in comm_flt_cols:
                s7.set_cell(ri, ci, float(v) if v != "" else 0.0, style=8)
            else:
                s7.set_cell(ri, ci, v, style=5)
    s7.auto_filter = f"A1:{cell_ref(len(cleaned_comments) + 1, len(comment_export_fields))}"

    # ------------------------------------------------------------------
    # Sheet 10: 08_人工复核抽样50条
    # ------------------------------------------------------------------
    s8 = SheetBuilder("08_人工复核抽样50条", sst, freeze_row=1)
    s8.set_row_height(1, 26)
    s8.set_col_widths({ci: (34 if f in ("raw_text", "clean_text", "inpark_aspects") else 15) for ci, f in enumerate(validation_export_fields, 1)})
    for ci, f in enumerate(validation_export_fields, 1):
        s8.set_cell(1, ci, f, style=4)
    for ri, row in enumerate(validation_rows, start=2):
        for ci, f in enumerate(validation_export_fields, 1):
            v = row.get(f, "")
            if f == "sample_no":
                s8.set_cell(ri, ci, int(v), style=7)
            elif f == "sentiment_score":
                s8.set_cell(ri, ci, float(v), style=8)
            else:
                s8.set_cell(ri, ci, v, style=5)
    s8.auto_filter = f"A1:{cell_ref(len(validation_rows) + 1, len(validation_export_fields))}"

    sheets = [s0, s0b, s1, s2, s3, s4, s5, s6, s7, s8]

    # ------------------------------------------------------------------
    # Native Excel Charts (4 Charts on 00_可视化看板_Dashboard)
    # ------------------------------------------------------------------
    chart1_xml = build_bar_chart_xml(
        title="模块一：五大互斥主客群帖文量分布 (MECE=100%)",
        bar_dir="col",
        cat_formula="'02_模块一_客群画像'!$A$5:$A$9",
        categories=[r["name"] for r in persona_rows],
        series_specs=[{
            "name": "帖文数",
            "val_formula": "'02_模块一_客群画像'!$B$5:$B$9",
            "values": [r["posts"] for r in persona_rows],
            "color_hex": "2563EB",
        }],
        val_num_fmt="0",
        show_legend=False,
    )

    chart2_xml = build_bar_chart_xml(
        title="模块二：游前决策动因覆盖率 (拉力 / 阻滞 / 消费升级)",
        bar_dir="bar",
        cat_formula="'03_模块二_游前决策'!$B$5:$B$12",
        categories=[r["name"] for _, r in all_funnel],
        series_specs=[{
            "name": "全量覆盖率",
            "val_formula": "'03_模块二_游前决策'!$D$5:$D$12",
            "values": [round(r["cov"], 4) for _, r in all_funnel],
            "color_hex": "0D9488",
        }],
        val_num_fmt="0.0%",
        show_legend=False,
    )

    chart3_xml = build_bar_chart_xml(
        title="模块三：园内五大体验维度得分对比 (预期 vs 实测，满分100)",
        bar_dir="col",
        cat_formula="'04_模块三_园内体验'!$A$5:$A$9",
        categories=[r["aspect"] for r in inpark_rows],
        series_specs=[
            {
                "name": "帖文预期得分",
                "val_formula": "'04_模块三_园内体验'!$F$5:$F$9",
                "values": [round(r["post_score_pct"] * 100, 1) for r in inpark_rows],
                "color_hex": "2563EB",
            },
            {
                "name": "评论实测得分",
                "val_formula": "'04_模块三_园内体验'!$K$5:$K$9",
                "values": [round(r["comm_score_pct"] * 100, 1) for r in inpark_rows],
                "color_hex": "F97316",
            },
        ],
        val_num_fmt="0.0",
        show_legend=True,
    )

    chart4_xml = build_bar_chart_xml(
        title="模块四：历史日历假期类型分布 (帖文量)",
        bar_dir="col",
        cat_formula="'05_模块四_日期与天气'!$A$5:$A$10",
        categories=[cr["type"] for cr in calendar_rows],
        series_specs=[{
            "name": "帖文数",
            "val_formula": "'05_模块四_日期与天气'!$B$5:$B$10",
            "values": [cr["posts"] for cr in calendar_rows],
            "color_hex": "7C3AED",
        }],
        val_num_fmt="0",
        show_legend=False,
    )

    drawing1_xml = build_charts_drawing_xml([
        ("rId1", 0, 9, 6, 26, "Chart_Persona"),
        ("rId2", 7, 9, 14, 26, "Chart_PreVisit"),
        ("rId3", 0, 27, 6, 45, "Chart_InPark"),
        ("rId4", 7, 27, 14, 45, "Chart_Calendar"),
    ])

    drawing1_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart3.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart4.xml"/>
</Relationships>"""

    drawing2_xml = build_images_drawing_xml([
        ("rId1", 0, 2, 14, 44, "Dashboard_Sample_SC"),
        ("rId2", 0, 46, 14, 88, "Dashboard_Sample_YUE"),
    ])
    drawing2_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image2.png"/>
</Relationships>"""

    # ------------------------------------------------------------------
    # Assemble OOXML Package
    # ------------------------------------------------------------------
    now_iso = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    ct_overrides = [
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        '<Override PartName="/xl/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
        '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>',
    ]
    for i in range(1, len(sheets) + 1):
        ct_overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    for ci in range(1, 5):
        ct_overrides.append(
            f'<Override PartName="/xl/charts/chart{ci}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        )
    if has_imgs:
        ct_overrides.append(
            '<Override PartName="/xl/drawings/drawing2.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>'
        )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        + "".join(ct_overrides)
        + '</Types>'
    )

    root_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    wb_sheets_xml = "".join(
        f'<sheet name="{clean_xml_str(sh.name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, sh in enumerate(sheets, 1)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{wb_sheets_xml}</sheets>'
        '<calcPr fullCalcOnLoad="1"/>'
        '</workbook>'
    )

    wb_rels = [
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    ]
    base_rid = len(sheets) + 1
    wb_rels.append(f'<Relationship Id="rId{base_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')
    wb_rels.append(f'<Relationship Id="rId{base_rid + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>')
    wb_rels.append(f'<Relationship Id="rId{base_rid + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>')
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(wb_rels)
        + '</Relationships>'
    )

    sheet1_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>
</Relationships>"""

    sheet2_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing2.xml"/>
</Relationships>"""

    core_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/"
                   xmlns:dcterms="http://purl.org/dc/terms/"
                   xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>Universal Studios XHS Analytics Dashboard v3.0</dc:title>
  <dc:creator>HKUST Ocean Park Proposal Analytics Pipeline</dc:creator>
  <dcterms:created xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:modified>
</cp:coreProperties>"""

    titles_xml = "".join(f"<vt:lpstr>{clean_xml_str(sh.name)}</vt:lpstr>" for sh in sheets)
    app_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
            xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Microsoft Excel</Application>
  <HeadingPairs>
    <vt:vector size="2" baseType="variant">
      <vt:variant><vt:lpstr>Worksheets</vt:lpstr></vt:variant>
      <vt:variant><vt:i4>{len(sheets)}</vt:i4></vt:variant>
    </vt:vector>
  </HeadingPairs>
  <TitlesOfParts>
    <vt:vector size="{len(sheets)}" baseType="lpstr">{titles_xml}</vt:vector>
  </TitlesOfParts>
</Properties>"""

    # Build sheet XMLs first so SharedStrings is finalized before writing sharedStrings.xml
    sheet_xml_blobs = [sh.to_xml() for sh in sheets]

    with zipfile.ZipFile(dashboard_xlsx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("docProps/app.xml", app_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/styles.xml", build_styles_xml())
        zf.writestr("xl/theme/theme1.xml", build_theme_xml())
        zf.writestr("xl/sharedStrings.xml", sst.to_xml())
        for i, blob in enumerate(sheet_xml_blobs, 1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", blob)
        zf.writestr("xl/worksheets/_rels/sheet1.xml.rels", sheet1_rels_xml)
        zf.writestr("xl/drawings/drawing1.xml", drawing1_xml)
        zf.writestr("xl/drawings/_rels/drawing1.xml.rels", drawing1_rels)
        zf.writestr("xl/charts/chart1.xml", chart1_xml)
        zf.writestr("xl/charts/chart2.xml", chart2_xml)
        zf.writestr("xl/charts/chart3.xml", chart3_xml)
        zf.writestr("xl/charts/chart4.xml", chart4_xml)
        if has_imgs:
            zf.writestr("xl/worksheets/_rels/sheet2.xml.rels", sheet2_rels_xml)
            zf.writestr("xl/drawings/drawing2.xml", drawing2_xml)
            zf.writestr("xl/drawings/_rels/drawing2.xml.rels", drawing2_rels)
            zf.write(sample_png_path, "xl/media/image1.png")
            zf.write(sample_yue_png_path, "xl/media/image2.png")

    if dataset_xlsx_path and os.path.abspath(dataset_xlsx_path) != os.path.abspath(dashboard_xlsx_path):
        shutil.copyfile(dashboard_xlsx_path, dataset_xlsx_path)

    return dashboard_xlsx_path, dataset_xlsx_path

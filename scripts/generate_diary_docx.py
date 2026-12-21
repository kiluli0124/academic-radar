#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据 data/zhiwei_diary.json 自动生成 data/知微网站日记.docx
- 优先使用 python-docx（GitHub Actions 环境已通过 requirements.txt 安装）
- 内置纯标准库 OpenXML (.docx) 生成引擎兜底，无第三方依赖亦可生成带标题、表格、边框与中文字体排版的标准 Word 文档
"""

from __future__ import annotations

import datetime as dt
import json
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DIARY_JSON_PATH = DATA_DIR / "zhiwei_diary.json"
ZHIWEI_DATA_PATH = DATA_DIR / "zhiwei_data.json"
OUTPUT_DOCX_PATH = DATA_DIR / "知微网站日记.docx"

STATUS_LABELS = {
    "verified": "已核验 (verified)",
    "partial": "部分待补证 (partial)",
    "failed": "异常待重试 (failed)",
}
KIND_LABELS = {
    "daily": "例行论文同步",
    "revision": "站点架构修缮",
}


def load_diary_payload() -> tuple[str, list[dict[str, Any]]]:
    """从 data/zhiwei_diary.json（或回退至 data/zhiwei_data.json）读取全部日记条目。"""
    if DIARY_JSON_PATH.exists():
        raw = json.loads(DIARY_JSON_PATH.read_text(encoding="utf-8"))
        entries = raw.get("entries") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        updated_at = (raw.get("updatedAt") if isinstance(raw, dict) else "") or dt.datetime.now().strftime("%Y-%m-%d %H:%M BJT")
        return updated_at, entries or []

    if ZHIWEI_DATA_PATH.exists():
        raw = json.loads(ZHIWEI_DATA_PATH.read_text(encoding="utf-8"))
        return raw.get("checkedThrough", ""), raw.get("diary", [])

    return dt.datetime.now().strftime("%Y-%m-%d %H:%M BJT"), []


def build_with_python_docx(updated_at: str, entries: list[dict[str, Any]], out_path: Path) -> None:
    import docx
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    doc = docx.Document()

    # 全局西文与东亚中文字体设置
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Microsoft YaHei"
    normal_style.font.size = Pt(10.5)
    normal_style.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    for section in doc.sections:
        section.top_margin = Inches(0.85)
        section.bottom_margin = Inches(0.85)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

    # 文档主标题
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title_run = title_p.add_run("知微顶刊雷达 · 站内运行日记")
    title_run.bold = True
    title_run.font.size = Pt(20)
    title_run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
    title_run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    meta_p = doc.add_paragraph()
    meta_run = meta_p.add_run(
        f"自动更新周期：每 3 天 · 北京时间 03:00  |  最近同步：{updated_at}  |  累计记录：{len(entries)} 批次"
    )
    meta_run.font.size = Pt(9.5)
    meta_run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    if not entries:
        empty_p = doc.add_paragraph("当前暂无站内运行日记记录。GitHub Actions 首次同步后将自动追加批次日志。")
        empty_p.runs[0].font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    else:
        for idx, entry in enumerate(entries, start=1):
            eid = entry.get("id", f"batch-{idx}")
            date_str = entry.get("timestamp") or entry.get("date") or "-"
            kind_str = KIND_LABELS.get(entry.get("kind", "daily"), entry.get("kind", "例行同步"))
            status_str = STATUS_LABELS.get(entry.get("status", "verified"), entry.get("status", "verified"))
            title_str = entry.get("title") or "综合与控制论文更新"

            h_p = doc.add_paragraph()
            h_p.paragraph_format.space_before = Pt(14)
            h_p.paragraph_format.space_after = Pt(4)
            h_run = h_p.add_run(f"{idx:02d}. [{date_str}] {title_str}")
            h_run.bold = True
            h_run.font.size = Pt(13.5)
            h_run.font.color.rgb = RGBColor(0x0D, 0x94, 0x88)
            h_run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

            sub_p = doc.add_paragraph()
            sub_p.paragraph_format.space_after = Pt(6)
            sub_run = sub_p.add_run(f"批次标识：{eid}    |    类型：{kind_str}    |    核验状态：{status_str}")
            sub_run.font.size = Pt(9)
            sub_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

            notice = (entry.get("highlightNotice") or "").strip()
            if notice:
                np = doc.add_paragraph()
                nr_label = np.add_run("【批次摘要】")
                nr_label.bold = True
                nr_label.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                np.add_run(notice)

            stats = entry.get("stats") or []
            if stats:
                table = doc.add_table(rows=1, cols=6)
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                table.style = "Table Grid"
                headers = ["追踪栏位", "同步数", "新增 DOI", "完成解读", "待解读", "核验备注"]
                hdr_cells = table.rows[0].cells
                for col_i, h_text in enumerate(headers):
                    hdr_cells[col_i].text = h_text
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:fill"), "F1F5F9")
                    hdr_cells[col_i]. _tc.get_or_add_tcPr().append(shd)
                    for r in hdr_cells[col_i].paragraphs[0].runs:
                        r.bold = True
                        r.font.size = Pt(9.5)

                for s in stats:
                    row_cells = table.add_row().cells
                    vals = [
                        str(s.get("channel", "-")),
                        str(s.get("count", 0)),
                        f"+{s.get('newCount', 0)}",
                        str(s.get("verifiedCount", 0)),
                        str(s.get("pendingCount", 0)),
                        str(s.get("note", "") or "-"),
                    ]
                    for col_i, val in enumerate(vals):
                        row_cells[col_i].text = val
                        for r in row_cells[col_i].paragraphs[0].runs:
                            r.font.size = Pt(9)

            for sec_key, sec_title in (
                ("changes", "变更与同步记录"),
                ("verification", "回读与核验结果"),
                ("nextSteps", "待解读积压与后续计划"),
            ):
                lines = entry.get(sec_key) or []
                if lines:
                    sp = doc.add_paragraph()
                    sp.paragraph_format.space_before = Pt(6)
                    sp.paragraph_format.space_after = Pt(2)
                    sr = sp.add_run(f"■ {sec_title}")
                    sr.bold = True
                    sr.font.size = Pt(10)
                    sr.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
                    for line in lines:
                        bp = doc.add_paragraph()
                        bp.paragraph_format.left_indent = Inches(0.2)
                        bp.paragraph_format.space_after = Pt(2)
                        br = bp.add_run(f"• {line}")
                        br.font.size = Pt(9.5)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


# ==========================================
# 零外部依赖纯标准库 OpenXML (.docx) 构造器兜底
# ==========================================
def _w_p(text: str, *, bold: bool = False, size_half_pt: int = 21, color: str = "1E293B",
         space_before: int = 0, space_after: int = 100, indent_left: int = 0) -> str:
    b_xml = "<w:b/><w:bCs/>" if bold else ""
    ind_xml = f'<w:ind w:left="{indent_left}"/>' if indent_left else ""
    return (
        f"<w:p>"
        f'<w:pPr><w:spacing w:before="{space_before}" w:after="{space_after}"/>{ind_xml}</w:pPr>'
        f"<w:r>"
        f"<w:rPr>"
        f'<w:rFonts w:ascii="Microsoft YaHei" w:hAnsi="Microsoft YaHei" w:eastAsia="Microsoft YaHei"/>'
        f"{b_xml}"
        f'<w:color w:val="{color}"/>'
        f'<w:sz w:val="{size_half_pt}"/><w:szCs w:val="{size_half_pt}"/>'
        f"</w:rPr>"
        f'<w:t xml:space="preserve">{escape(text)}</w:t>'
        f"</w:r>"
        f"</w:p>"
    )


def _w_table(stats: list[dict[str, Any]]) -> str:
    headers = ["追踪栏位", "同步数", "新增 DOI", "完成解读", "待解读", "核验备注"]
    col_widths = [1800, 1000, 1100, 1100, 1100, 3200]

    def cell_xml(text: str, width: int, is_header: bool = False) -> str:
        shd = '<w:shd w:val="clear" w:color="auto" w:fill="F1F5F9"/>' if is_header else ""
        p = _w_p(text, bold=is_header, size_half_pt=18, color="0F172A" if is_header else "334155", space_before=40, space_after=40)
        return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shd}</w:tcPr>{p}</w:tc>'

    rows_xml = [
        "<w:tr>" + "".join(cell_xml(h, col_widths[i], True) for i, h in enumerate(headers)) + "</w:tr>"
    ]
    for s in stats:
        vals = [
            str(s.get("channel", "-")),
            str(s.get("count", 0)),
            f"+{s.get('newCount', 0)}",
            str(s.get("verifiedCount", 0)),
            str(s.get("pendingCount", 0)),
            str(s.get("note", "") or "-"),
        ]
        rows_xml.append(
            "<w:tr>" + "".join(cell_xml(v, col_widths[i], False) for i, v in enumerate(vals)) + "</w:tr>"
        )

    borders = (
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        "</w:tblBorders>"
    )
    grid = "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths) + "</w:tblGrid>"
    return f'<w:tbl><w:tblPr><w:tblW w:w="9300" w:type="dxa"/>{borders}</w:tblPr>{grid}{"".join(rows_xml)}</w:tbl>'


def build_with_stdlib_ooxml(updated_at: str, entries: list[dict[str, Any]], out_path: Path) -> None:
    body_parts: list[str] = [
        _w_p("知微顶刊雷达 · 站内运行日记", bold=True, size_half_pt=40, color="0F172A", space_after=80),
        _w_p(
            f"自动更新周期：每 3 天 · 北京时间 03:00  |  最近同步：{updated_at}  |  累计记录：{len(entries)} 批次",
            size_half_pt=19,
            color="64748B",
            space_after=200,
        ),
    ]

    if not entries:
        body_parts.append(_w_p("当前暂无站内运行日记记录。GitHub Actions 首次同步后将自动追加批次日志。", color="64748B"))
    else:
        for idx, entry in enumerate(entries, start=1):
            eid = entry.get("id", f"batch-{idx}")
            date_str = entry.get("timestamp") or entry.get("date") or "-"
            kind_str = KIND_LABELS.get(entry.get("kind", "daily"), entry.get("kind", "例行同步"))
            status_str = STATUS_LABELS.get(entry.get("status", "verified"), entry.get("status", "verified"))
            title_str = entry.get("title") or "综合与控制论文更新"

            body_parts.append(
                _w_p(f"{idx:02d}. [{date_str}] {title_str}", bold=True, size_half_pt=27, color="0D9488", space_before=260, space_after=60)
            )
            body_parts.append(
                _w_p(f"批次标识：{eid}    |    类型：{kind_str}    |    核验状态：{status_str}", size_half_pt=18, color="475569", space_after=100)
            )

            notice = (entry.get("highlightNotice") or "").strip()
            if notice:
                body_parts.append(_w_p(f"【批次摘要】{notice}", size_half_pt=19, color="0F172A", space_after=100))

            stats = entry.get("stats") or []
            if stats:
                body_parts.append(_w_table(stats))

            for sec_key, sec_title in (
                ("changes", "变更与同步记录"),
                ("verification", "回读与核验结果"),
                ("nextSteps", "待解读积压与后续计划"),
            ):
                lines = entry.get(sec_key) or []
                if lines:
                    body_parts.append(_w_p(f"■ {sec_title}", bold=True, size_half_pt=20, color="1E293B", space_before=120, space_after=40))
                    for line in lines:
                        body_parts.append(_w_p(f"• {line}", size_half_pt=19, color="334155", space_after=40, indent_left=280))

    sect_pr = (
        '<w:sectPr>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1224" w:right="1224" w:bottom="1224" w:left="1224" w:header="708" w:footer="708" w:gutter="0"/>'
        "</w:sectPr>"
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(body_parts)}{sect_pr}</w:body>"
        "</w:document>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )
    doc_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Microsoft YaHei" w:hAnsi="Microsoft YaHei" w:eastAsia="Microsoft YaHei"/>'
        '<w:sz w:val="21"/><w:szCs w:val="21"/>'
        '</w:rPr></w:rPrDefault></w:docDefaults>'
        "</w:styles>"
    )
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:title>知微顶刊雷达 · 站内运行日记</dc:title>"
        "<dc:creator>Dual Academic Radar</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:modified>'
        "</cp:coreProperties>"
    )
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>Dual Academic Radar Word Exporter</Application>"
        "</Properties>"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels_xml)
        zf.writestr("word/styles.xml", styles_xml)
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("docProps/app.xml", app_xml)


def generate_diary_docx() -> Path:
    updated_at, entries = load_diary_payload()
    try:
        import docx  # noqa: F401
        build_with_python_docx(updated_at, entries, OUTPUT_DOCX_PATH)
        engine = "python-docx"
    except ImportError:
        build_with_stdlib_ooxml(updated_at, entries, OUTPUT_DOCX_PATH)
        engine = "stdlib-ooxml"

    print(f"[Word 日记生成] 已通过 {engine} 生成 {OUTPUT_DOCX_PATH.relative_to(ROOT_DIR)} (共 {len(entries)} 条日记批次)")
    return OUTPUT_DOCX_PATH


if __name__ == "__main__":
    generate_diary_docx()

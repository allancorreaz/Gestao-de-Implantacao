from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime
from typing import Any, Iterable
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _col_to_num(col: str) -> int:
    n = 0
    for char in col:
        if char.isalpha():
            n = n * 26 + (ord(char.upper()) - 64)
    return n


def _num_to_col(n: int) -> str:
    result = ""
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def _cell_text(cell: ET.Element, shared_strings: list[str]) -> Any:
    cell_type = cell.attrib.get("t", "")
    value_node = cell.find(f"{{{MAIN_NS}}}v")
    if cell_type == "inlineStr":
        parts = cell.findall(f".//{{{MAIN_NS}}}t")
        return "".join(part.text or "" for part in parts)
    if value_node is None:
        formula = cell.find(f"{{{MAIN_NS}}}f")
        return formula.text if formula is not None else None
    raw = value_node.text or ""
    if cell_type == "s":
        try:
            return shared_strings[int(raw)]
        except (ValueError, IndexError):
            return raw
    if cell_type == "b":
        return raw == "1"
    if cell_type in {"str", "e"}:
        return raw
    try:
        number = float(raw)
        return int(number) if number.is_integer() else number
    except ValueError:
        return raw


def read_xlsx_workbook(content: bytes) -> dict[str, list[list[Any]]]:
    """Read cell values from a standard XLSX using only the Python standard library."""
    result: dict[str, list[list[Any]]] = {}
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.findall(f"{{{MAIN_NS}}}si"):
                shared_strings.append("".join(t.text or "" for t in item.findall(f".//{{{MAIN_NS}}}t")))

        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rel_targets = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels.findall(f"{{{PKG_REL_NS}}}Relationship")
        }

        for sheet in workbook.findall(f".//{{{MAIN_NS}}}sheet"):
            name = sheet.attrib.get("name", "Planilha")
            relation_id = sheet.attrib.get(f"{{{REL_NS}}}id")
            target = rel_targets.get(relation_id or "", "")
            if not target:
                continue
            path = target.lstrip("/")
            if not path.startswith("xl/"):
                path = f"xl/{path}"
            path = path.replace("xl/../", "")
            if path not in archive.namelist():
                continue
            root = ET.fromstring(archive.read(path))
            rows_map: dict[int, dict[int, Any]] = {}
            max_col = 0
            for row in root.findall(f".//{{{MAIN_NS}}}sheetData/{{{MAIN_NS}}}row"):
                row_num = int(row.attrib.get("r", "1"))
                row_cells: dict[int, Any] = {}
                for cell in row.findall(f"{{{MAIN_NS}}}c"):
                    ref = cell.attrib.get("r", "A1")
                    col_match = re.match(r"([A-Z]+)", ref)
                    col_num = _col_to_num(col_match.group(1) if col_match else "A")
                    max_col = max(max_col, col_num)
                    row_cells[col_num] = _cell_text(cell, shared_strings)
                rows_map[row_num] = row_cells
            max_row = max(rows_map.keys(), default=0)
            rows: list[list[Any]] = []
            for row_num in range(1, max_row + 1):
                cells = rows_map.get(row_num, {})
                rows.append([cells.get(col) for col in range(1, max_col + 1)])
            result[name] = rows
    return result


def parse_flex_model(content: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    workbook = read_xlsx_workbook(content)
    rows = next(iter(workbook.values()), [])
    stages: list[dict[str, Any]] = []
    activities: list[dict[str, Any]] = []
    current_stage_number = 0
    current_stage_name = "Sem Etapa"
    order = 0

    for row in rows[1:]:
        padded = list(row) + [None] * (6 - len(row))
        source_flag, task_id, title, task_type, sector, agenda = padded[:6]
        stage_label = str(task_id or "").strip()
        if str(source_flag or "").strip() == "-" and stage_label.upper().startswith("ETAPA"):
            match = re.search(r"Etapa\s*0*(\d+)\s*-\s*(.*)", stage_label, flags=re.IGNORECASE)
            if match:
                current_stage_number = int(match.group(1))
                current_stage_name = match.group(2).strip() or f"Etapa {current_stage_number}"
            else:
                current_stage_number = len(stages)
                current_stage_name = stage_label.replace("ETAPA :", "").strip()
            stages.append({
                "stage_number": current_stage_number,
                "name": current_stage_name,
                "original_label": stage_label,
                "display_order": len(stages),
            })
            continue
        if task_id in (None, "") or title in (None, ""):
            continue
        order += 1
        activities.append({
            "stage_number": current_stage_number,
            "source_flag": str(source_flag or "").strip(),
            "external_task_id": str(task_id).strip().replace(".0", ""),
            "title": str(title).strip(),
            "task_type": str(task_type or "").strip(),
            "sector": str(sector or "").strip(),
            "agenda": str(agenda or "").strip(),
            "display_order": order,
        })
    return stages, activities


def _safe_sheet_name(name: str, existing: set[str]) -> str:
    clean = re.sub(r"[\\/*?:\[\]]", " ", name).strip() or "Planilha"
    clean = clean[:31]
    candidate = clean
    counter = 2
    while candidate in existing:
        suffix = f" {counter}"
        candidate = clean[:31 - len(suffix)] + suffix
        counter += 1
    existing.add(candidate)
    return candidate


def _xml_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    return str(value)


def _style_for(value: Any, header: bool = False, title: bool = False) -> int:
    if title:
        return 1
    if header:
        return 2
    text = _xml_text(value).upper()
    if text in {"CONCLUÍDO", "CONCLUIDO", "CONCLUÍDA", "CONCLUIDA", "RESOLVIDO", "RESOLVIDA", "VALIDADO", "FECHADO", "APLICADA"}:
        return 3
    if text in {"BLOQUEADO", "BLOQUEADA", "CRÍTICA", "CRITICA", "COM ERRO"}:
        return 4
    if text in {"EM ANDAMENTO", "EM VALIDAÇÃO", "EM VALIDACAO", "AGUARDANDO", "AGUARDANDO APROVAÇÃO", "AGUARDANDO APROVACAO", "ALTA"}:
        return 5
    if text.endswith("%"):
        return 6
    return 0


def _cell_xml(ref: str, value: Any, style: int = 0) -> str:
    style_attr = f' s="{style}"' if style else ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"{style_attr}><v>{value}</v></c>'
    text = escape(_xml_text(value))
    preserve = ' xml:space="preserve"' if text.startswith(" ") or text.endswith(" ") else ""
    return f'<c r="{ref}" t="inlineStr"{style_attr}><is><t{preserve}>{text}</t></is></c>'


def build_xlsx(sheets: list[dict[str, Any]], document_title: str = "Relatório de Implantação") -> bytes:
    """Create a styled, multi-sheet XLSX compatible with desktop Excel."""
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    names: set[str] = set()
    prepared = []
    for item in sheets:
        prepared.append({**item, "safe_name": _safe_sheet_name(item["name"], names)})

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    for i in range(1, len(prepared) + 1):
        content_types.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
    content_types.append('</Types>')

    workbook_sheets = []
    workbook_rels = []
    for i, item in enumerate(prepared, start=1):
        workbook_sheets.append(f'<sheet name="{escape(item["safe_name"])}" sheetId="{i}" r:id="rId{i}"/>')
        workbook_rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
    styles_rid = len(prepared) + 1
    workbook_rels.append(f'<Relationship Id="rId{styles_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')

    workbook_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}"><bookViews><workbookView/></bookViews><sheets>{''.join(workbook_sheets)}</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>'''
    rels_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">{''.join(workbook_rels)}</Relationships>'''

    styles_xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="0"/>
<fonts count="4">
 <font><sz val="10"/><name val="Aptos"/><family val="2"/></font>
 <font><b/><sz val="16"/><color rgb="FFFFFFFF"/><name val="Aptos Display"/></font>
 <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Aptos"/></font>
 <font><b/><sz val="10"/><name val="Aptos"/></font>
</fonts>
<fills count="8">
 <fill><patternFill patternType="none"/></fill>
 <fill><patternFill patternType="gray125"/></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FF123B5D"/><bgColor indexed="64"/></patternFill></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FF176B87"/><bgColor indexed="64"/></patternFill></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FFDDF4E8"/><bgColor indexed="64"/></patternFill></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FFFFE0E0"/><bgColor indexed="64"/></patternFill></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FFFFF0CC"/><bgColor indexed="64"/></patternFill></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FFE9F2F8"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2">
 <border><left/><right/><top/><bottom/><diagonal/></border>
 <border><left style="thin"><color rgb="FFD6E0E7"/></left><right style="thin"><color rgb="FFD6E0E7"/></right><top style="thin"><color rgb="FFD6E0E7"/></top><bottom style="thin"><color rgb="FFD6E0E7"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7">
 <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
 <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center"/></xf>
 <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
 <xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
 <xf numFmtId="0" fontId="3" fillId="5" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
 <xf numFmtId="0" fontId="3" fillId="6" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
 <xf numFmtId="0" fontId="3" fillId="7" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''

    root_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
 <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
 <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>'''
    core_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{escape(document_title)}</dc:title><dc:creator>Centro de Controle da Implantação</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">{datetime.utcnow().isoformat()}Z</dcterms:created></cp:coreProperties>'''
    app_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Centro de Controle da Implantação</Application><TitlesOfParts><vt:vector size="{len(prepared)}" baseType="lpstr">{''.join(f'<vt:lpstr>{escape(x["safe_name"])}</vt:lpstr>' for x in prepared)}</vt:vector></TitlesOfParts></Properties>'''

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "".join(content_types))
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/styles.xml", styles_xml)
        archive.writestr("docProps/core.xml", core_xml)
        archive.writestr("docProps/app.xml", app_xml)

        for sheet_index, item in enumerate(prepared, start=1):
            title = item.get("title") or item["name"]
            headers = list(item.get("headers") or [])
            rows = list(item.get("rows") or [])
            max_cols = max(len(headers), max((len(r) for r in rows), default=0), 1)
            widths = list(item.get("widths") or [])
            if not widths:
                widths = [max(12, min(38, max(len(_xml_text(h)), max((len(_xml_text(row[i])) if i < len(row) else 0 for row in rows[:200]), default=0)) + 2)) for i, h in enumerate(headers)]
            widths.extend([16] * (max_cols - len(widths)))
            cols_xml = "".join(f'<col min="{i}" max="{i}" width="{widths[i-1]}" customWidth="1"/>' for i in range(1, max_cols + 1))

            sheet_rows = []
            title_cells = _cell_xml("A1", title, style=1)
            sheet_rows.append(f'<row r="1" ht="28" customHeight="1">{title_cells}</row>')
            sheet_rows.append(f'<row r="2"><c r="A2" t="inlineStr"><is><t>Gerado em {escape(now)}</t></is></c></row>')
            header_cells = "".join(_cell_xml(f"{_num_to_col(i)}4", h, style=2) for i, h in enumerate(headers, start=1))
            sheet_rows.append(f'<row r="4" ht="30" customHeight="1">{header_cells}</row>')
            for row_index, row in enumerate(rows, start=5):
                cells = []
                for col_index in range(1, max_cols + 1):
                    value = row[col_index - 1] if col_index <= len(row) else ""
                    style = _style_for(value)
                    cells.append(_cell_xml(f"{_num_to_col(col_index)}{row_index}", value, style=style))
                sheet_rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')
            last_row = max(4, len(rows) + 4)
            last_col = _num_to_col(max_cols)
            merge = f'<mergeCells count="1"><mergeCell ref="A1:{last_col}1"/></mergeCells>' if max_cols > 1 else ""
            autofilter = f'<autoFilter ref="A4:{last_col}{last_row}"/>' if headers else ""
            sheet_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="{MAIN_NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="4" topLeftCell="A5" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/><cols>{cols_xml}</cols><sheetData>{''.join(sheet_rows)}</sheetData>{merge}{autofilter}<pageMargins left="0.3" right="0.3" top="0.5" bottom="0.5" header="0.2" footer="0.2"/></worksheet>'''
            archive.writestr(f"xl/worksheets/sheet{sheet_index}.xml", sheet_xml)
    return output.getvalue()

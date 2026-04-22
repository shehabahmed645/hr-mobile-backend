from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Iterable, Sequence
from PySide6.QtCore import Qt, QMarginsF, QSizeF, QRectF, QRect, QPoint
from PySide6.QtGui import QColor, QPainter, QPageLayout, QPageSize, QPixmap, QTextDocument, QTextOption, QRegion
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QFileDialog, QMessageBox, QTableWidget, QWidget, QScrollArea, QApplication
# =========================
# Stable style constants
# =========================
COMPANY_FONT = "Arial, 'Segoe UI', sans-serif"
COLOR_PRIMARY = "#234B79"
COLOR_PRIMARY_DARK = "#173A63"
COLOR_BORDER = "#C7D4E2"
COLOR_ALT = "#F6FAFE"
COLOR_TOTAL = "#FFF3CD"
COLOR_META = "#6B7280"
LOGO_MAX_WIDTH = 11
LOGO_MAX_HEIGHT = 11
BASE_TABLE_FONT_PT = 13.4
HEADER_TABLE_FONT_PT = 14.2
TITLE_FONT_PT = 18
SUBTITLE_FONT_PT = 11.2
META_FONT_PT = 10.2
# ===== Unified reporting model =====
@dataclass
class ReportColumn:
    key: str
    label: str
    type: str = "text"
    aggregate: str = "none"
    visible: bool = True
@dataclass
class Branding:
    company_name: str = ""
    subtitle: str = ""
@dataclass
class ExportContext:
    screen_name: str = ""
    report_type: str = ""
    filters_summary: list[str] = field(default_factory=list)
    rtl: bool = True
    branding: Branding = field(default_factory=Branding)
@dataclass
class ReportModel:
    title: str
    subtitle_lines: list[str]
    columns: list[ReportColumn]
    rows: list[list[str]]
    totals: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    context: ExportContext = field(default_factory=ExportContext)
    @property
    def visible_columns(self) -> list[ReportColumn]:
        return [c for c in self.columns if c.visible]
# ===== Generic helpers =====
def choose_save_path(parent, caption: str, default_filename: str, filter_str: str, extension: str) -> str:
    path, _ = QFileDialog.getSaveFileName(parent, caption, default_filename, filter_str)
    if not path:
        return ""
    if extension and not str(path).lower().endswith(extension.lower()):
        path += extension
    return path
def _show_info(parent, title: str, text: str):
    QMessageBox.information(parent, title, text)
def _show_error(parent, title: str, text: str):
    QMessageBox.critical(parent, title, text)
def _show_warning(parent, title: str, text: str):
    QMessageBox.warning(parent, title, text)
def _safe_text(value) -> str:
    return "" if value is None else str(value)
def _asset_path(name: str) -> Path | None:
    here = Path(__file__).resolve().parent
    for candidate in (here / "assets" / name, here / name):
        if candidate.exists():
            return candidate
    return None
def _detect_branding() -> Branding:
    company_name = "HR System Pro"
    subtitle = "Enterprise Reporting"
    try:
        cfg = Path(__file__).resolve().parent / "config.json"
        if cfg.exists():
            import json
            data = json.loads(cfg.read_text(encoding="utf-8"))
            for key in ("company_name", "app_name", "organization_name"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    company_name = value.strip()
                    break
    except Exception:
        pass
    return Branding(company_name=company_name, subtitle=subtitle)
def _normalize_report(report: ReportModel) -> ReportModel:
    if not report.context.branding.company_name:
        report.context.branding = _detect_branding()
    report.title = report.title or "تقرير"
    report.subtitle_lines = [str(x) for x in (report.subtitle_lines or []) if str(x).strip()]
    report.notes = [str(x) for x in (report.notes or []) if str(x).strip()]
    report.context.filters_summary = [str(x) for x in (report.context.filters_summary or []) if str(x).strip()]
    report.rows = [[_safe_text(v) for v in row] for row in (report.rows or [])]
    return report


def _current_font_scale_multiplier() -> float:
    try:
        from PySide6.QtCore import QSettings
        raw = QSettings("OpenAI", "ChatGPT").value("ui/font_scale_percent", "100")
        scale = float(str(raw).strip() or "100") / 100.0
        return max(1.0, min(3.0, scale))
    except Exception:
        return 1.0


def _scaled_pt(value: float, floor: float | None = None) -> float:
    out = float(value) * _current_font_scale_multiplier()
    if floor is not None:
        out = max(float(floor), out)
    return round(out, 2)


def _grab_widget_full_pixmap(widget: QWidget) -> QPixmap:
    target = widget
    if isinstance(widget, QScrollArea) and widget.widget() is not None:
        target = widget.widget()
    if target is None:
        return QPixmap()
    target.ensurePolished()
    old_size = target.size()
    old_min_size = target.minimumSize()
    try:
        hint = target.sizeHint()
        width = max(old_size.width(), hint.width(), target.minimumWidth(), 1)
        height = max(old_size.height(), hint.height(), target.minimumHeight(), 1)
        lay = target.layout()
        if lay is not None:
            try:
                ms = lay.minimumSize()
                width = max(width, ms.width())
                height = max(height, ms.height())
            except Exception:
                pass
    except Exception:
        width = max(old_size.width(), 1)
        height = max(old_size.height(), 1)
    if isinstance(widget, QScrollArea):
        try:
            width = max(width, widget.viewport().width(), widget.width())
            height = max(height, target.sizeHint().height(), target.minimumSizeHint().height())
        except Exception:
            pass
    try:
        target.setMinimumSize(width, height)
    except Exception:
        pass
    target.resize(width, height)
    target.updateGeometry()
    target.adjustSize()
    QApplication.processEvents()
    try:
        pm = target.grab(QRect(0, 0, width, height))
    except Exception:
        pm = QPixmap()
    if pm.isNull() or pm.width() < width or pm.height() < height:
        pm = QPixmap(max(1, width), max(1, height))
        pm.fill(QColor("white"))
        painter = QPainter(pm)
        try:
            target.render(
                painter,
                QPoint(0, 0),
                QRegion(0, 0, width, height),
                QWidget.RenderFlag.DrawWindowBackground | QWidget.RenderFlag.DrawChildren,
            )
        finally:
            painter.end()
    try:
        target.resize(old_size)
        target.setMinimumSize(old_min_size)
    except Exception:
        pass
    return pm


def _stack_pixmaps_vertical(items, spacing: int = 14, padding: int = 16, background: str = "white") -> QPixmap:
    valid = []
    for obj in items or []:
        title, widget = obj
        if isinstance(widget, QWidget):
            pm = _grab_widget_full_pixmap(widget)
            if not pm.isNull():
                valid.append((title, pm))
    if not valid:
        return QPixmap()
    width = max(pm.width() for _, pm in valid) + padding * 2
    height = sum(pm.height() for _, pm in valid) + padding * 2 + spacing * (len(valid) - 1)
    canvas = QPixmap(width, height)
    canvas.fill(QColor(background))
    painter = QPainter(canvas)
    try:
        y = padding
        for _, pm in valid:
            x = padding + max(0, int((width - padding * 2 - pm.width()) / 2))
            painter.drawPixmap(x, y, pm)
            y += pm.height() + spacing
    finally:
        painter.end()
    return canvas


def export_widget_stack_to_pdf(parent, widgets, default_filename: str = "report.pdf", title: str = "", subtitle_lines=None, pdf_path: str | None = None) -> bool:
    if not pdf_path:
        pdf_path = choose_save_path(parent, "تصدير إلى PDF", default_filename, "PDF (*.pdf)", ".pdf")
    if not pdf_path:
        return False
    try:
        pix = _stack_pixmaps_vertical(widgets)
        if pix.isNull():
            _show_info(parent, "تنبيه", "لا يوجد محتوى مرئي للتصدير.")
            return False
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFileName(str(pdf_path))
        _apply_printer_defaults(printer, orientation=QPageLayout.Portrait if pix.height() >= pix.width() else QPageLayout.Landscape)
        painter = QPainter(printer)
        try:
            rect = painter.viewport()
            margin = 22
            top = margin
            title_scale = _current_font_scale_multiplier()
            painter.fillRect(rect, QColor("white"))
            if title:
                title_font = painter.font()
                title_font.setPointSizeF(_scaled_pt(TITLE_FONT_PT, 16))
                title_font.setBold(True)
                painter.setFont(title_font)
                painter.setPen(QColor(COLOR_PRIMARY_DARK))
                painter.drawText(rect.adjusted(margin, top, -margin, 0), Qt.AlignTop | Qt.AlignHCenter, title)
                top += int(22 * title_scale)
            if subtitle_lines:
                sub_font = painter.font()
                sub_font.setPointSizeF(_scaled_pt(SUBTITLE_FONT_PT, 10))
                sub_font.setBold(False)
                painter.setFont(sub_font)
                painter.setPen(QColor(COLOR_META))
                painter.drawText(rect.adjusted(margin, top, -margin, 0), Qt.AlignTop | Qt.AlignHCenter, " | ".join([str(s) for s in subtitle_lines if str(s).strip()]))
                top += int(18 * title_scale)
            target = rect.adjusted(margin, top + 10, -margin, -margin)
            scale = min(target.width() / max(1, pix.width()), target.height() / max(1, pix.height()))
            if scale <= 0:
                scale = 1.0
            scale = min(scale, target.width() / max(1, pix.width()))
            src_page_h = max(1, int(target.height() / max(scale, 1e-6)))
            y_src = 0
            first = True
            while y_src < pix.height():
                if not first:
                    printer.newPage()
                    painter.fillRect(rect, QColor("white"))
                first = False
                remaining = pix.height() - y_src
                this_h = min(src_page_h, remaining)
                source = QRectF(0, y_src, pix.width(), this_h)
                draw_h = int(this_h * scale)
                draw_rect = QRectF(target.x(), target.y(), int(pix.width() * scale), draw_h)
                painter.drawPixmap(draw_rect, pix, source)
                y_src += this_h
        finally:
            painter.end()
        _show_info(parent, "تم", f"تم تصدير ملف PDF بنجاح\n{pdf_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير PDF\n{e}")
        return False


def export_widget_stack_to_image(parent, widgets, default_filename: str = "report.png", image_path: str | None = None) -> bool:
    if not image_path:
        image_path = choose_save_path(parent, "تصدير صورة", default_filename, "PNG Image (*.png)", ".png")
    if not image_path:
        return False
    try:
        pm = _stack_pixmaps_vertical(widgets)
        if pm.isNull():
            raise RuntimeError("تعذر التقاط الصورة")
        if not pm.save(str(image_path), "PNG"):
            raise RuntimeError("تعذر حفظ الصورة")
        _show_info(parent, "تم", f"تم حفظ الصورة بنجاح\n{image_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"تعذر حفظ الصورة\n{e}")
        return False
def _cell_text(table: QTableWidget, row: int, col: int) -> str:
    item = table.item(row, col)
    return item.text() if item else ""
def _is_total_row(row: Sequence[str]) -> bool:
    for v in row:
        txt = str(v or "").strip().lower()
        if "إجمالي" in txt or "الاجمالي" in txt or txt.startswith("total"):
            return True
    return False
def _estimate_orientation(report: ReportModel):
    visible_cols = len(report.visible_columns)
    max_len = max((len(str(cell)) for row in report.rows[:25] for cell in row[:visible_cols]), default=0)
    if visible_cols >= 7 or max_len >= 28:
        return QPageLayout.Landscape
    return QPageLayout.Portrait
def _column_alignments(headers: list[str], sample_rows: list[list[str]]) -> list[str]:
    alignments = []
    numeric_words = (
        "مبلغ",
        "قيمة",
        "راتب",
        "أجر",
        "خصم",
        "إجمالي",
        "الصافي",
        "عدد",
        "%",
        "نسبة",
        "days",
        "total",
        "amount",
        "salary",
        "net",
        "deduction",
        "count",
    )
    date_words = ("تاريخ", "date", "month", "شهر")
    for idx, header in enumerate(headers):
        h = str(header).strip().lower()
        if any(w.lower() in h for w in numeric_words):
            alignments.append("num")
            continue
        if any(w.lower() in h for w in date_words):
            alignments.append("date")
            continue
        values = [str(r[idx]).strip() for r in sample_rows if idx < len(r) and str(r[idx]).strip()]
        numeric_hits = 0
        for v in values[:20]:
            vv = v.replace(",", "").replace("٪", "").replace("%", "").replace(" ", "")
            try:
                float(vv)
                numeric_hits += 1
            except Exception:
                pass
        if values and numeric_hits >= max(1, int(len(values[:20]) * 0.6)):
            alignments.append("num")
        else:
            alignments.append("text")
    return alignments
def table_to_records(table: QTableWidget):
    headers = []
    for c in range(table.columnCount()):
        hi = table.horizontalHeaderItem(c)
        headers.append(hi.text() if hi else f"C{c+1}")
    rows = []
    for r in range(table.rowCount()):
        rows.append([_cell_text(table, r, c) for c in range(table.columnCount())])
    return headers, rows
def build_report_model_from_table(
    table: QTableWidget,
    *,
    title: str = "",
    subtitle_lines: Iterable[str] | None = None,
    screen_name: str = "",
    report_type: str = "table",
) -> ReportModel:
    headers, rows = table_to_records(table)
    columns = [ReportColumn(key=f"c{i}", label=h) for i, h in enumerate(headers)]
    return ReportModel(
        title=title or "تقرير",
        subtitle_lines=[str(x) for x in (subtitle_lines or []) if str(x).strip()],
        columns=columns,
        rows=[[_safe_text(v) for v in row] for row in rows],
        context=ExportContext(screen_name=screen_name or title or "report", report_type=report_type),
    )
def _logo_html() -> str:
    logo_path = _asset_path("logo.png")
    if not logo_path:
        return ""
    try:
        return f"<img class='logo' src='{logo_path.as_uri()}' width='{LOGO_MAX_WIDTH}' height='{LOGO_MAX_HEIGHT}' style='width:{LOGO_MAX_WIDTH}px;height:{LOGO_MAX_HEIGHT}px;object-fit:contain;' />"
    except Exception:
        return ""
def _estimate_col_width_percentages(headers: list[str], rows: list[list[str]]) -> list[float]:
    if not headers:
        return []
    widths = []
    sample_rows = rows[:80]
    for idx, header in enumerate(headers):
        score = max(6, len(str(header or '').strip()) * 1.25)
        for row in sample_rows:
            if idx >= len(row):
                continue
            val = str(row[idx] or '').strip()
            if not val:
                continue
            score = max(score, min(36, len(val) * 0.72))
        widths.append(score)
    total = sum(widths) or 1
    normalized = [max(5.5, (w / total) * 100.0) for w in widths]
    total2 = sum(normalized) or 1
    return [(w / total2) * 100.0 for w in normalized]
def _table_css_profile(report: ReportModel) -> tuple[str, float, float]:
    visible_cols = max(1, len(report.visible_columns))
    if visible_cols <= 8:
        return "fixed", _scaled_pt(BASE_TABLE_FONT_PT + 0.4, 12.0), _scaled_pt(HEADER_TABLE_FONT_PT + 0.6, 13.0)
    if visible_cols <= 11:
        return "auto", _scaled_pt(BASE_TABLE_FONT_PT, 11.5), _scaled_pt(HEADER_TABLE_FONT_PT, 12.5)
    return "auto", _scaled_pt(max(8.6, BASE_TABLE_FONT_PT - 0.8), 10.0), _scaled_pt(max(9.4, HEADER_TABLE_FONT_PT - 0.6), 11.0)
def _widget_png_bytes(widget: QWidget, max_width: int | None = None) -> bytes | None:
    try:
        pm = widget.grab()
        if pm.isNull():
            return None
        if max_width and pm.width() > max_width:
            pm = pm.scaledToWidth(max_width, Qt.SmoothTransformation)
        buf = BytesIO()
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        ba = QByteArray()
        qb = QBuffer(ba)
        qb.open(QIODevice.WriteOnly)
        pm.save(qb, "PNG")
        return bytes(ba.data())
    except Exception:
        return None
def _build_table_html(report: ReportModel) -> str:
    report = _normalize_report(report)
    subtitle_lines = [escape(str(s)) for s in report.subtitle_lines]
    notes = [escape(str(s)) for s in report.notes]
    headers = [c.label for c in report.visible_columns]
    rows = [row[: len(headers)] for row in report.rows]
    alignments = _column_alignments(headers, rows)
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    col_widths = _estimate_col_width_percentages(headers, rows)
    colgroup_html = "".join(
        f"<col style='width:{w:.2f}%' />" for w in col_widths
    )
    header_html = "".join(
        f'<th class="{alignments[i]}">{escape(str(h))}</th>' for i, h in enumerate(headers)
    )
    body_rows: list[str] = []
    for row in rows:
        row_class = "total" if _is_total_row(row) else ""
        cells = []
        for i, v in enumerate(row):
            align = alignments[i] if i < len(alignments) else "text"
            cells.append(f'<td class="{align}">{escape(str(v))}</td>')
        body_rows.append(f"<tr class=\"{row_class}\">{''.join(cells)}</tr>")
    notes_html = "".join(f"<div class='note'>{n}</div>" for n in notes)
    subtitle_html = "".join(f"<div class='sub'>{s}</div>" for s in subtitle_lines)
    filter_lines = [escape(str(s)) for s in report.context.filters_summary]
    filters_html = "".join(f"<span class='filter-chip'>{flt}</span>" for flt in filter_lines)
    direction = "rtl" if report.context.rtl else "ltr"
    company_name = escape(report.context.branding.company_name or "HR System Pro")
    company_subtitle = escape(report.context.branding.subtitle or "")
    logo_html = _logo_html()
    table_layout, body_font_pt, header_font_pt = _table_css_profile(report)
    return f"""
    <html>
    <head>
    <meta charset='utf-8'>
    <style>
      @page {{ size: A4; margin: 5mm; }}
      body {{ font-family: {COMPANY_FONT}; direction: {direction}; color: #1F2937; margin: 0; padding: 0; }}
      .wrap {{ padding: 0; }}
      .report-header {{ border: 1px solid #D6E0EA; border-radius: 8px; padding: 4px 6px; margin-bottom: 6px; background: #F8FBFF; }}
      .brand-table {{ width: 100%; border-collapse: collapse; margin-bottom: 2px; }}
      .brand-table td {{ border: none; vertical-align: middle; }}
      .brand-logo-cell {{ width: 26px; }}
      .logo {{ width: {LOGO_MAX_WIDTH}px; height: {LOGO_MAX_HEIGHT}px; object-fit: contain; }}
      .company-name {{ font-size: {_scaled_pt(12, 12)}pt; font-weight: 700; color: {COLOR_PRIMARY_DARK}; line-height: 1.1; }}
      .company-subtitle {{ font-size: {_scaled_pt(8.8, 9)}pt; color: #5B6B7D; line-height: 1.1; }}
      .title {{ text-align: center; font-size: {_scaled_pt(TITLE_FONT_PT, 16)}pt; font-weight: 700; margin: 2px 0; color: {COLOR_PRIMARY_DARK}; }}
      .sub {{ text-align: center; color: #4B5563; margin-bottom: 1px; font-size: {_scaled_pt(SUBTITLE_FONT_PT, 10)}pt; }}
      .meta {{ text-align: center; margin-top: 2px; font-size: {_scaled_pt(META_FONT_PT, 9.5)}pt; color: {COLOR_META}; }}
      .filters {{ text-align: center; margin-top: 2px; }}
      .filter-chip {{ display: inline-block; margin: 1px; padding: 2px 6px; border-radius: 999px; background: #EAF2FB; border: 1px solid #D0E0F2; color: {COLOR_PRIMARY}; font-size: {_scaled_pt(META_FONT_PT, 9.5)}pt; }}
      table.report {{ width: 100%; border-collapse: collapse; table-layout: {table_layout}; }}
      thead {{ display: table-header-group; }}
      th, td {{ border: 1px solid {COLOR_BORDER}; padding: 5px 6px; font-size: {body_font_pt}pt; vertical-align: middle; word-wrap: break-word; }}
      th {{ background: {COLOR_PRIMARY}; color: white; font-weight: bold; text-align: center; font-size: {header_font_pt}pt; }}
      tbody tr:nth-child(even) td {{ background: {COLOR_ALT}; }}
      tr.total td {{ background: {COLOR_TOTAL}; font-weight: 700; }}
      td.text {{ text-align: right; }}
      td.num, th.num, td.date, th.date {{ text-align: center; white-space: nowrap; }}
      .footer {{ margin-top: 5px; padding-top: 3px; border-top: 1px solid #D6E0EA; font-size: {_scaled_pt(META_FONT_PT, 9.5)}pt; color: {COLOR_META}; text-align: center; }}
      .note {{ text-align: center; color: #4B5563; margin-top: 3px; font-size: {_scaled_pt(META_FONT_PT, 9.5)}pt; }}
    </style>
    </head>
    <body>
      <div class='wrap'>
        <div class='report-header'>
          <table class='brand-table'>
            <tr>
              <td class='brand-logo-cell'>{logo_html}</td>
              <td>
                <div class='company-name'>{company_name}</div>
                <div class='company-subtitle'>{company_subtitle}</div>
              </td>
            </tr>
          </table>
          <div class='title'>{escape(report.title)}</div>
          {subtitle_html}
          <div class='meta'>تاريخ التصدير: {exported_at} &nbsp;|&nbsp; عدد السجلات: {len(rows)}</div>
          {f"<div class='filters'>{filters_html}</div>" if filters_html else ''}
        </div>
        <table class='report'>
          <colgroup>{colgroup_html}</colgroup>
          <thead><tr>{header_html}</tr></thead>
          <tbody>{''.join(body_rows)}</tbody>
        </table>
        {notes_html}
        <div class='footer'>تم إنشاء هذا التقرير من النظام بالحالة الحالية المعروضة على الشاشة وهو مناسب للطباعة والأرشفة.</div>
      </div>
    </body>
    </html>
    """
def _apply_printer_defaults(printer: QPrinter, orientation=QPageLayout.Landscape):
    printer.setOutputFormat(QPrinter.PdfFormat)
    try:
        printer.setResolution(160)
    except Exception:
        pass
    try:
        layout = QPageLayout(QPageSize(QPageSize.A4), orientation, QMarginsF(5, 5, 5, 5))
        printer.setPageLayout(layout)
    except Exception:
        try:
            printer.setPageOrientation(QPrinter.Landscape if orientation == QPageLayout.Landscape else QPrinter.Portrait)
        except Exception:
            pass
def _printer_paint_rect(printer: QPrinter):
    try:
        return printer.pageLayout().paintRectPixels(printer.resolution())
    except Exception:
        painter = QPainter(printer)
        try:
            return painter.viewport()
        finally:
            painter.end()
def _create_text_document(report: ReportModel, printer: QPrinter | None = None) -> QTextDocument:
    report = _normalize_report(report)
    doc = QTextDocument()
    doc.setDocumentMargin(10)
    doc.setDefaultTextOption(QTextOption(Qt.AlignRight if report.context.rtl else Qt.AlignLeft))
    doc.setHtml(_build_table_html(report))
    if printer is not None:
        rect = _printer_paint_rect(printer)
        if rect is not None:
            try:
                doc.setPageSize(QSizeF(rect.width(), rect.height()))
            except Exception:
                pass
    return doc
def _save_pdf_report(parent, report: ReportModel, pdf_path: str, orientation=None) -> bool:
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFileName(str(pdf_path))
    _apply_printer_defaults(printer, orientation=orientation or _estimate_orientation(report))
    try:
        doc = _create_text_document(report, printer)
        doc.print_(printer)
        _show_info(parent, "تم", f"تم تصدير ملف PDF بنجاح\n{pdf_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير PDF\n{e}")
        return False
# ===== public API =====


def _semantic_excel_fill(header_text: str):
    try:
        from openpyxl.styles import PatternFill
    except Exception:
        return None
    h = str(header_text or '').strip().replace("\n", " ")
    if not h:
        return None
    if 'الفرع' in h:
        return PatternFill('solid', fgColor='DDEBF7')
    if 'فيزا' in h:
        return PatternFill('solid', fgColor='E2F0D9')
    if 'مانوال' in h:
        return PatternFill('solid', fgColor='FCE4D6')
    if h == 'فوري' or 'فوري' in h:
        return PatternFill('solid', fgColor='FFF2CC')
    if 'عمولة' in h:
        return PatternFill('solid', fgColor='FFF2CC')
    if 'الإجمالي' in h or 'اجمالي' in h or 'صافي المرتبات' in h:
        return PatternFill('solid', fgColor='DDEBF7')
    if 'عدد' in h:
        return PatternFill('solid', fgColor='EAF2FB')
    return None


def _apply_excel_print_setup(ws, header_row: int = 1):
    try:
        from openpyxl.utils import get_column_letter
        ws.sheet_view.rightToLeft = True
        ws.page_setup.orientation = 'landscape'
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_options.horizontalCentered = True
        ws.print_options.verticalCentered = False
        ws.page_margins.left = 0.18
        ws.page_margins.right = 0.18
        ws.page_margins.top = 0.28
        ws.page_margins.bottom = 0.28
        ws.page_margins.header = 0.15
        ws.page_margins.footer = 0.15
        if header_row:
            ws.print_title_rows = f'1:{header_row}'
        if ws.max_row and ws.max_column:
            ws.print_area = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    except Exception:
        pass

def export_table_to_excel(
    parent,
    table: QTableWidget,
    default_filename: str = "export.xlsx",
    sheet_name: str = "Data",
    title: str = "",
    subtitle_lines: Iterable[str] | None = None,
) -> bool:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except Exception as e:
        _show_error(parent, "خطأ", f"openpyxl غير متاح لتصدير Excel\n{e}")
        return False
    report = _normalize_report(
        build_report_model_from_table(table, title=title or "تقرير", subtitle_lines=subtitle_lines or [])
    )
    if not report.rows:
        _show_info(parent, "تنبيه", "لا توجد بيانات للتصدير.")
        return False
    path = choose_save_path(parent, "تصدير إلى Excel", default_filename, "Excel (*.xlsx)", ".xlsx")
    if not path:
        return False
    wb = Workbook()
    ws = wb.active
    ws.title = (sheet_name or "Data")[:31]
    try:
        ws.sheet_view.rightToLeft = True
        ws.page_setup.orientation = "landscape"
        ws.page_margins.left = 0.25
        ws.page_margins.right = 0.25
        ws.page_margins.top = 0.35
        ws.page_margins.bottom = 0.35
    except Exception:
        pass
    thin = Side(style="thin", color="B8C4D3")
    table_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="2F5597")
    header_font = Font(color="FFFFFF", bold=True, size=_scaled_pt(15, 14))
    zebra_fill = PatternFill("solid", fgColor="EEF4FB")
    total_fill = PatternFill("solid", fgColor="FFF2CC")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    semantic_fills = {}
    row_cursor = 1
    merged_to = max(1, len(report.columns))
    if report.context.branding.company_name:
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
        c = ws.cell(row=row_cursor, column=1, value=report.context.branding.company_name)
        c.font = Font(bold=True, size=_scaled_pt(19, 16))
        c.alignment = center
        row_cursor += 1
    ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
    c = ws.cell(row=row_cursor, column=1, value=report.title)
    c.font = Font(bold=True, size=_scaled_pt(17, 15))
    c.alignment = center
    row_cursor += 1
    for line in report.subtitle_lines:
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
        c = ws.cell(row=row_cursor, column=1, value=line)
        c.alignment = center
        row_cursor += 1
    ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
    meta = ws.cell(
        row=row_cursor,
        column=1,
        value=f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d %H:%M')} | عدد السجلات: {len(report.rows)}",
    )
    meta.alignment = center
    meta.font = Font(size=_scaled_pt(13, 12), italic=True)
    row_cursor += 1
    headers = [col.label for col in report.visible_columns]
    for cidx, header in enumerate(headers, start=1):
        semantic_fills[cidx] = _semantic_excel_fill(header)
        cell = ws.cell(row=row_cursor, column=cidx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center
        cell.border = table_border
    header_row = row_cursor
    row_cursor += 1
    for ridx, row in enumerate(report.rows, start=row_cursor):
        is_total = _is_total_row(row)
        for cidx, value in enumerate(row[: len(headers)], start=1):
            cell = ws.cell(row=ridx, column=cidx, value=value)
            cell.alignment = center
            cell.border = table_border
            if is_total:
                cell.fill = total_fill
                cell.font = Font(bold=True, size=_scaled_pt(13, 12))
            else:
                cell.font = Font(size=_scaled_pt(13, 12))
                if (ridx - row_cursor) % 2 == 1:
                    cell.fill = zebra_fill
        ws.row_dimensions[ridx].height = 24
    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for cell in ws[col_letter]:
            max_len = max(max_len, len(str(cell.value or "")))
        ws.column_dimensions[col_letter].width = min(60, max(18, int(max_len * 1.22) + 6))
    try:
        ws.freeze_panes = f"A{header_row + 1}"
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}"
        ws.print_title_rows = f"1:{header_row}"
    except Exception:
        pass
    summary = wb.create_sheet(title="Summary")
    try:
        summary.sheet_view.rightToLeft = True
    except Exception:
        pass
    summary["A1"] = report.context.branding.company_name or "HR System Pro"
    summary["A2"] = report.title
    summary["A3"] = f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    summary["A4"] = f"عدد السجلات: {len(report.rows)}"
    for idx, line in enumerate(report.subtitle_lines, start=5):
        summary.cell(row=idx, column=1, value=line)
    summary.column_dimensions["A"].width = 72
    try:
        wb.save(path)
        _show_info(parent, "تم", f"تم تصدير الملف بنجاح\n{path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير الملف\n{e}")
        return False
def export_widget_to_pdf(
    parent,
    widget: QWidget,
    default_filename: str = "report.pdf",
    title: str = "",
    subtitle_lines=None,
    pdf_path: str | None = None,
    prefer_table: bool = True,
) -> bool:
    target = widget
    if prefer_table and not isinstance(widget, QTableWidget):
        try:
            inner = widget.findChild(QTableWidget)
            if inner is not None:
                target = inner
        except Exception:
            pass
    if not pdf_path:
        pdf_path = choose_save_path(parent, "تصدير إلى PDF", default_filename, "PDF (*.pdf)", ".pdf")
    if not pdf_path:
        return False
    try:
        if isinstance(target, QTableWidget):
            report = _normalize_report(
                build_report_model_from_table(
                    target,
                    title=title or "تقرير",
                    subtitle_lines=subtitle_lines or [],
                    screen_name=title or "report",
                )
            )
            if not report.rows:
                _show_info(parent, "تنبيه", "لا توجد بيانات للتصدير.")
                return False
            return _save_pdf_report(parent, report, str(pdf_path))
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFileName(str(pdf_path))
        _apply_printer_defaults(printer)
        pix = _grab_widget_full_pixmap(target)
        if pix.isNull():
            raise RuntimeError("تعذر التقاط صورة للمحتوى")
        painter = QPainter(printer)
        try:
            rect = painter.viewport()
            margin = 24
            target_rect = rect.adjusted(margin, margin, -margin, -margin)
            scale = min(target_rect.width() / max(1, pix.width()), 1.0)
            draw_w = max(1, int(pix.width() * scale))
            page_draw_h = max(1, target_rect.height())
            src_h_per_page = max(1, int(page_draw_h / max(scale, 0.0001)))
            src_y = 0
            while src_y < pix.height():
                if src_y > 0:
                    printer.newPage()
                this_src_h = min(src_h_per_page, pix.height() - src_y)
                this_draw_h = max(1, int(this_src_h * scale))
                x = target_rect.x() + max(0, int((target_rect.width() - draw_w) / 2))
                y = target_rect.y()
                painter.drawPixmap(QRect(x, y, draw_w, this_draw_h), pix, QRect(0, src_y, pix.width(), this_src_h))
                src_y += this_src_h
        finally:
            painter.end()
        _show_info(parent, "تم", f"تم تصدير ملف PDF بنجاح\n{pdf_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير PDF\n{e}")
        return False
def export_widget_to_image(parent, widget: QWidget, default_filename: str = "report.png", image_path: str | None = None) -> bool:
    if not image_path:
        image_path = choose_save_path(parent, "تصدير صورة", default_filename, "PNG Image (*.png)", ".png")
    if not image_path:
        return False
    try:
        pm = _grab_widget_full_pixmap(widget)
        if pm.isNull():
            raise RuntimeError("تعذر التقاط الصورة")
        framed = QPixmap(pm.width() + 40, pm.height() + 70)
        framed.fill(QColor("white"))
        painter = QPainter(framed)
        try:
            painter.setPen(QColor(COLOR_PRIMARY_DARK))
            painter.drawText(20, 25, _detect_branding().company_name or "HR System Pro")
            painter.drawPixmap(20, 40, pm)
        finally:
            painter.end()
        if not framed.save(str(image_path), "PNG"):
            raise RuntimeError("تعذر حفظ الصورة")
        _show_info(parent, "تم", f"تم حفظ الصورة بنجاح\n{image_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"تعذر حفظ الصورة\n{e}")
        return False
def export_tables_bundle_to_excel(
    parent,
    tables,
    default_filename: str = "bundle.xlsx",
    sheet_names=None,
    title: str = "",
    subtitle_lines: Iterable[str] | None = None,
    xlsx_path: str | None = None,
) -> bool:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except Exception as e:
        _show_error(parent, "خطأ", f"openpyxl غير متاح لتصدير Excel\n{e}")
        return False
    valid_tables = [t for t in (tables or []) if isinstance(t, QTableWidget)]
    if not valid_tables:
        _show_info(parent, "تنبيه", "لا توجد جداول للتصدير.")
        return False
    if not xlsx_path:
        xlsx_path = choose_save_path(parent, "تصدير إلى Excel", default_filename, "Excel (*.xlsx)", ".xlsx")
    if not xlsx_path:
        return False
    thin = Side(style="thin", color="B8C4D3")
    table_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="2F5597")
    header_font = Font(color="FFFFFF", bold=True, size=_scaled_pt(15, 14))
    zebra_fill = PatternFill("solid", fgColor="EEF4FB")
    total_fill = PatternFill("solid", fgColor="FFF2CC")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    semantic_fills = {}
    wb = Workbook()
    wb.remove(wb.active)
    for idx, table in enumerate(valid_tables):
        report = _normalize_report(
            build_report_model_from_table(table, title=title or f"تقرير {idx+1}", subtitle_lines=subtitle_lines or [])
        )
        ws = wb.create_sheet(title=((sheet_names[idx] if sheet_names and idx < len(sheet_names) else f"Data_{idx+1}")[:31]))
        try:
            ws.sheet_view.rightToLeft = True
            ws.page_setup.orientation = "landscape"
            ws.page_margins.left = 0.25
            ws.page_margins.right = 0.25
            ws.page_margins.top = 0.35
            ws.page_margins.bottom = 0.35
        except Exception:
            pass
        row_cursor = 1
        merged_to = max(1, len(report.columns))
        if report.context.branding.company_name:
            ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
            c = ws.cell(row=row_cursor, column=1, value=report.context.branding.company_name)
            c.font = Font(bold=True, size=_scaled_pt(19, 16))
            c.alignment = center
            row_cursor += 1
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
        c = ws.cell(row=row_cursor, column=1, value=report.title)
        c.font = Font(bold=True, size=_scaled_pt(17, 15))
        c.alignment = center
        row_cursor += 1
        for line in report.subtitle_lines:
            ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
            c = ws.cell(row=row_cursor, column=1, value=line)
            c.alignment = center
            row_cursor += 1
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=merged_to)
        meta = ws.cell(
            row=row_cursor,
            column=1,
            value=f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d %H:%M')} | عدد السجلات: {len(report.rows)}",
        )
        meta.alignment = center
        meta.font = Font(size=_scaled_pt(13, 12), italic=True)
        row_cursor += 1
        headers = [col.label for col in report.visible_columns]
        for cidx, header in enumerate(headers, start=1):
            semantic_fills[cidx] = _semantic_excel_fill(header)
            cell = ws.cell(row=row_cursor, column=cidx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center
            cell.border = table_border
        header_row = row_cursor
        row_cursor += 1
        for ridx, row in enumerate(report.rows, start=row_cursor):
            is_total = _is_total_row(row)
            for cidx, value in enumerate(row[: len(headers)], start=1):
                cell = ws.cell(row=ridx, column=cidx, value=value)
                cell.alignment = center
                cell.border = table_border
                if is_total:
                    cell.fill = total_fill
                    cell.font = Font(bold=True, size=_scaled_pt(13, 12))
                else:
                    cell.font = Font(size=_scaled_pt(13, 12))
                    if semantic_fills.get(cidx) is not None:
                        cell.fill = semantic_fills[cidx]
                    elif (ridx - row_cursor) % 2 == 1:
                        cell.fill = zebra_fill
            ws.row_dimensions[ridx].height = 24
        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for cell in ws[col_letter]:
                max_len = max(max_len, len(str(cell.value or "")))
            ws.column_dimensions[col_letter].width = min(60, max(18, int(max_len * 1.22) + 6))
        try:
            ws.freeze_panes = f"A{header_row + 1}"
            ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}"
        except Exception:
            pass
        _apply_excel_print_setup(ws, header_row=header_row)
    summary = wb.create_sheet(title="Summary")
    try:
        summary.sheet_view.rightToLeft = True
    except Exception:
        pass
    summary["A1"] = _detect_branding().company_name
    summary["A2"] = title or "تجميع تقارير"
    summary["A3"] = f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    summary["A4"] = f"عدد الجداول: {len(valid_tables)}"
    if subtitle_lines:
        for idx, line in enumerate([str(s) for s in subtitle_lines if str(s).strip()], start=5):
            summary.cell(row=idx, column=1, value=line)
    summary.column_dimensions["A"].width = 72
    try:
        wb.save(xlsx_path)
        _show_info(parent, "تم", f"تم تصدير الملف بنجاح\n{xlsx_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير الملف\n{e}")
        return False
def insert_widget_image_to_worksheet(ws, widget: QWidget, title: str = "", anchor_cell: str = "A1", max_width: int = 1100) -> bool:
    try:
        from openpyxl.drawing.image import Image as XLImage
        png = _widget_png_bytes(widget, max_width=max_width)
        if not png:
            return False
        if title:
            ws[anchor_cell] = title
        img = XLImage(BytesIO(png))
        row = 2
        try:
            row = ws[anchor_cell].row + 1
        except Exception:
            pass
        img.anchor = f"A{row}"
        ws.add_image(img)
        ws.row_dimensions[row].height = 220
        return True
    except Exception:
        return False
def export_widgets_report_to_pdf(parent, widgets, default_filename: str = "report.pdf", title: str = "تقرير", subtitle_lines=None, pdf_path: str | None = None) -> bool:
    if not pdf_path:
        pdf_path = choose_save_path(parent, "تصدير إلى PDF", default_filename, "PDF (*.pdf)", ".pdf")
    if not pdf_path:
        return False
    valid = [(str(name or "محتوى"), w) for name, w in (widgets or []) if isinstance(w, QWidget)]
    if not valid:
        _show_info(parent, "تنبيه", "لا يوجد محتوى مرئي للتصدير.")
        return False
    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFileName(str(pdf_path))
        _apply_printer_defaults(printer, orientation=QPageLayout.Landscape)
        painter = QPainter(printer)
        try:
            for idx, (section_title, widget) in enumerate(valid):
                if idx > 0:
                    printer.newPage()
                rect = painter.viewport()
                painter.fillRect(rect, QColor("white"))
                painter.setPen(QColor(COLOR_PRIMARY_DARK))
                title_font = painter.font()
                title_font.setPointSizeF(_scaled_pt(TITLE_FONT_PT, 16))
                title_font.setBold(True)
                painter.setFont(title_font)
                painter.drawText(rect.adjusted(20, 12, -20, 0), Qt.AlignTop | Qt.AlignHCenter, title)
                sub_y = 42
                if subtitle_lines:
                    sub_font = painter.font()
                    sub_font.setPointSizeF(_scaled_pt(SUBTITLE_FONT_PT, 10))
                    sub_font.setBold(False)
                    painter.setFont(sub_font)
                    painter.setPen(QColor(COLOR_META))
                    painter.drawText(rect.adjusted(20, sub_y, -20, 0), Qt.AlignTop | Qt.AlignHCenter, " | ".join([str(s) for s in subtitle_lines if str(s).strip()]))
                    sub_y += 18
                sec_font = painter.font()
                sec_font.setPointSizeF(_scaled_pt(HEADER_TABLE_FONT_PT, 12))
                sec_font.setBold(True)
                painter.setFont(sec_font)
                painter.setPen(QColor("#111827"))
                painter.drawText(rect.adjusted(20, sub_y, -20, 0), Qt.AlignTop | Qt.AlignRight, section_title)
                top = sub_y + 24
                pm = widget.grab()
                if pm.isNull():
                    continue
                target = rect.adjusted(18, top, -18, -18)
                scaled = pm.scaled(target.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                x = target.x() + max(0, int((target.width() - scaled.width()) / 2))
                y = target.y() + max(0, int((target.height() - scaled.height()) / 2))
                painter.drawPixmap(x, y, scaled)
        finally:
            painter.end()
        _show_info(parent, "تم", f"تم تصدير ملف PDF بنجاح\n{pdf_path}")
        return True
    except Exception as e:
        _show_error(parent, "خطأ", f"فشل تصدير PDF\n{e}")
        return False
def print_widget(parent, widget: QWidget, title: str = "طباعة") -> bool:
    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(title)
        _apply_printer_defaults(printer, orientation=QPageLayout.Landscape)
        dlg = QPrintDialog(printer, parent)
        if dlg.exec() != QPrintDialog.Accepted:
            return False
        if isinstance(widget, QTableWidget):
            report = _normalize_report(build_report_model_from_table(widget, title=title or "تقرير"))
            doc = _create_text_document(report, printer)
            doc.print_(printer)
            return True
        pix = widget.grab()
        painter = QPainter(printer)
        try:
            rect = painter.viewport()
            scaled = pix.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x = rect.x() + max(0, int((rect.width() - scaled.width()) / 2))
            y = rect.y() + max(0, int((rect.height() - scaled.height()) / 2))
            painter.drawPixmap(x, y, scaled)
        finally:
            painter.end()
        return True
    except Exception as e:
        _show_warning(parent, "تنبيه", f"تعذر الطباعة\n{e}")
        return False

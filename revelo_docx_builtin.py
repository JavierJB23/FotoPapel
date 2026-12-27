"""Conversor DOCX -> PDF integrado, sin Microsoft Word, LibreOffice ni Internet.

Usa exclusivamente python-docx, Pillow y ReportLab, que Revelo ya necesita.
Es una conversión estructurada (no un clon del motor de diseño de Word): conserva
texto con estilos, tablas, imágenes incrustadas y saltos explícitos. Contenidos
avanzados como SmartArt, objetos flotantes o campos dinámicos pueden diferir.
El original es solo de lectura; el PDF es temporal y va al lector PDF de Revelo.
"""
from __future__ import annotations

from html import escape
from io import BytesIO
from pathlib import Path
import re
import zipfile

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table as WordTable
from docx.text.paragraph import Paragraph as WordParagraph
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as PDFImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MAX_DOCX_UNCOMPRESSED = 350 * 1024 * 1024
MAX_PACKAGE_PARTS = 3000
MAX_INLINE_IMAGE_BYTES = 30 * 1024 * 1024


def _check_zip(source: Path) -> None:
    try:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if not entries or len(entries) > MAX_PACKAGE_PARTS:
                raise ValueError('El archivo DOCX contiene demasiados elementos.')
            if sum(item.file_size for item in entries) > MAX_DOCX_UNCOMPRESSED:
                raise ValueError('El archivo DOCX es demasiado grande al descomprimirse.')
            if not {'[Content_Types].xml', 'word/document.xml'}.issubset(archive.namelist()):
                raise ValueError('El archivo no es un documento DOCX válido.')
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError('El archivo no es un documento DOCX válido.') from exc


def _font_name() -> str:
    normal = 'Helvetica'
    candidates = (
        (Path('C:/Windows/Fonts/arial.ttf'), Path('C:/Windows/Fonts/arialbd.ttf')),
        (Path('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf'),
         Path('/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf')),
        (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
         Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')),
    )
    for regular, bold in candidates:
        if regular.is_file() and bold.is_file():
            try:
                if 'ReveloDocx' not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont('ReveloDocx', str(regular)))
                    pdfmetrics.registerFont(TTFont('ReveloDocx-Bold', str(bold)))
                    pdfmetrics.registerFontFamily('ReveloDocx', normal='ReveloDocx',
                                                  bold='ReveloDocx-Bold',
                                                  italic='ReveloDocx', boldItalic='ReveloDocx-Bold')
                normal = 'ReveloDocx'
                break
            except (OSError, ValueError):
                continue
    return normal


def _points(value, default: float = 0.0) -> float:
    try:
        return float(value.pt) if value is not None else default
    except (AttributeError, TypeError, ValueError):
        return default


def _color(value) -> str | None:
    try:
        rgb = value.rgb
        if rgb is not None:
            text = str(rgb)
            if re.fullmatch(r'[0-9a-fA-F]{6}', text):
                return '#' + text
    except (AttributeError, TypeError):
        pass
    return None


def _paragraph_style(item: WordParagraph, font_name: str, *, inside_table: bool = False) -> ParagraphStyle:
    style = item.style
    style_name = (style.name or '').lower() if style is not None else ''
    is_heading = style_name.startswith('heading') or style_name.startswith('título')
    effective_size = _points(item.style.font.size if style is not None else None, 0)
    if not effective_size:
        effective_size = 13 if is_heading else 10.5
    fmt = item.paragraph_format
    alignment = {0:TA_LEFT, 1:TA_CENTER, 2:TA_RIGHT, 3:TA_JUSTIFY}.get(item.alignment, TA_LEFT)
    bold = is_heading or bool(style is not None and style.font.bold)
    face = (font_name+'-Bold' if font_name != 'Helvetica' else 'Helvetica-Bold') if bold else font_name
    return ParagraphStyle(
        name='ReveloDocxStyle', fontName=face, fontSize=effective_size,
        leading=effective_size * 1.24, textColor=colors.HexColor('#1B2532'),
        spaceBefore=min(32, max(0, _points(fmt.space_before, 0))),
        spaceAfter=min(32, max(0, _points(fmt.space_after, 2 if not inside_table else 0))),
        leftIndent=_points(fmt.left_indent), rightIndent=_points(fmt.right_indent),
        firstLineIndent=_points(fmt.first_line_indent), alignment=alignment,
        allowWidows=0, allowOrphans=0,
    )


def _run_html(run) -> str:
    value = escape(run.text or '').replace('\t', '&nbsp;&nbsp;&nbsp;&nbsp;').replace('\n', '<br/>')
    if not value:
        return ''
    col = _color(run.font.color)
    if col:
        value = f'<font color="{col}">{value}</font>'
    if run.bold:
        value = '<b>' + value + '</b>'
    if run.italic:
        value = '<i>' + value + '</i>'
    if run.underline:
        value = '<u>' + value + '</u>'
    return value


def _markup(para: WordParagraph) -> str:
    result = ''.join(_run_html(run) for run in para.runs)
    style_name = (para.style.name or '').lower() if para.style is not None else ''
    if style_name.startswith('list bullet'):
        result = '&#8226;&nbsp; ' + result
    elif style_name.startswith('list number'):
        result = '1.&nbsp; ' + result
    return result


def _embedded_image_flowables(para: WordParagraph, part, width: float, height: float) -> list:
    images = []
    for blip in para._element.findall('.//' + qn('a:blip')):
        relation = blip.get(qn('r:embed'))
        if not relation:
            continue
        try:
            blob = part.related_parts[relation].blob
            if len(blob) > MAX_INLINE_IMAGE_BYTES:
                continue
            data = BytesIO(blob)
            with PILImage.open(data) as image:
                px_w, px_h = image.size
                if not px_w or not px_h:
                    continue
                if image.format not in ('PNG', 'JPEG'):
                    transformed = BytesIO()
                    image.convert('RGB').save(transformed, format='PNG')
                    data = transformed
            extent = para._element.find('.//' + qn('wp:extent'))
            if extent is not None:
                draw_w = float(extent.get('cx', 0) or 0) / 12700
                draw_h = float(extent.get('cy', 0) or 0) / 12700
            else:
                draw_w = px_w * 72 / 96
                draw_h = px_h * 72 / 96
            draw_w = max(1, draw_w)
            draw_h = max(1, draw_h)
            ratio = min(1.0, width/draw_w, height/draw_h)
            data.seek(0)
            item = PDFImage(data, width=draw_w*ratio, height=draw_h*ratio)
            images.append(item)
        except (KeyError, OSError, ValueError):
            continue
    return images


def _paragraph_flowables(item: WordParagraph, part, font: str, width: float, height: float,
                         *, inside_table: bool = False) -> list:
    result = []
    markup = _markup(item)
    fmt = item.paragraph_format
    if fmt.page_break_before and not inside_table:
        result.append(PageBreak())
    has_break = bool(item._element.findall('.//' + qn('w:br') + "[@" + qn('w:type') + "='page']"))
    if markup.strip():
        result.append(Paragraph(markup, _paragraph_style(item,font,inside_table=inside_table)))
    result.extend(_embedded_image_flowables(item, part, width, height))
    if has_break and not inside_table:
        result.append(PageBreak())
    elif not result and not inside_table:
        result.append(Spacer(1, 5))
    return result


def _table_flowable(table: WordTable, part, font: str, width: float, height: float):
    if not table.rows:
        return None
    if len(table.rows) > 500 or max(len(row.cells) for row in table.rows) > 25:
        raise ValueError("La tabla del documento supera los límites del conversor integrado.")
    col_count = max(len(row.cells) for row in table.rows)
    if not col_count:
        return None
    col_widths = [width / col_count] * col_count
    try:
        sizes = [_points(c.width) for c in table.columns[:col_count]]
        if all(s>0 for s in sizes):
            total = sum(sizes)
            col_widths = [width * s / total for s in sizes]
    except (AttributeError, ValueError, TypeError):
        pass
    data = []
    backgrounds = []
    for ri,row in enumerate(table.rows):
        cells = []
        for ci,cell in enumerate(row.cells[:col_count]):
            available_w = max(20, col_widths[ci] - 12)
            content = []
            for paragraph in cell.paragraphs:
                content.extend(_paragraph_flowables(paragraph,part,font,available_w,height,
                                                    inside_table=True))
            cells.append(content or Paragraph('&nbsp;',ParagraphStyle('Empty',fontName=font,fontSize=9)))
            shading = cell._tc.find('.//' + qn('w:shd'))
            if shading is not None:
                fill = shading.get(qn('w:fill'))
                if fill and re.fullmatch('[A-Fa-f0-9]{6}',fill):
                    backgrounds.append(('BACKGROUND',(ci,ri),(ci,ri),colors.HexColor('#'+fill)))
        while len(cells)<col_count:
            cells.append('')
        data.append(cells)
    pdf_table = Table(data,colWidths=col_widths,repeatRows=0,hAlign='LEFT',splitByRow=1)
    pdf_table.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
        ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
        ('LINEBELOW',(0,0),(-1,-1),0.3,colors.HexColor('#CFD6DF')),
        ('BOX',(0,0),(-1,-1),0.5,colors.HexColor('#CBD5DC')),
        *backgrounds,
    ]))
    return pdf_table


def convert_docx_without_office(source: Path, target: Path) -> Path:
    """Genera un PDF de trabajo independiente de aplicaciones ofimáticas."""
    source = Path(source)
    target = Path(target)
    _check_zip(source)
    try:
        word = Document(source)
    except Exception as exc:
        raise ValueError(f'No se puede leer el documento DOCX «{source.name}».') from exc
    first = word.sections[0]
    page_width = _points(first.page_width,595)
    page_height = _points(first.page_height,842)
    margins = (
        min(100,max(20,_points(first.left_margin,64))),
        min(100,max(20,_points(first.right_margin,64))),
        min(110,max(20,_points(first.top_margin,62))),
        min(110,max(20,_points(first.bottom_margin,62))),
    )
    left,right,top,bottom = margins
    avail_width = max(70,page_width-left-right)
    avail_height = max(110,page_height-top-bottom)
    font = _font_name()
    story=[]
    for node in word.element.body.iterchildren():
        if node.tag == qn('w:p'):
            paragraph = WordParagraph(node,word)
            story.extend(_paragraph_flowables(paragraph,word.part,font,avail_width,avail_height))
        elif node.tag == qn('w:tbl'):
            table = WordTable(node,word)
            t = _table_flowable(table,word.part,font,avail_width,avail_height)
            if t is not None:
                story.append(t)
                story.append(Spacer(1,5))
    if not any(isinstance(item,(Paragraph,Table,PDFImage)) for item in story):
        raise ValueError('El documento Word no contiene texto o imágenes compatibles para imprimir.')
    target.parent.mkdir(parents=True,exist_ok=True)
    try:
        pdf = SimpleDocTemplate(str(target),pagesize=(page_width,page_height),
                                leftMargin=left,rightMargin=right,
                                topMargin=top,bottomMargin=bottom,
                                pageCompression=1,title=source.stem,
                                allowSplitting=1)
        pdf.build(story)
        with target.open('rb') as handle:
            if handle.read(5)!=b'%PDF-':
                raise ValueError('El conversor integrado no ha generado un PDF válido.')
        return target
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise ValueError('No se pudo representar este DOCX sin Office; contiene un formato no compatible. '
                         'Para mantener la maquetación original, utiliza LibreOffice o Word.') from exc

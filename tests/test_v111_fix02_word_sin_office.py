"""FIX02 Word: fallback DOCX real, offline, reutiliza importación PDF."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from docx import Document
from docx.shared import Inches
from PIL import Image


def _document(source: Path, image: Path):
    doc=Document()
    doc.add_heading('CONTRATO DE PRUEBA',0)
    doc.add_paragraph('Documento con ñ, áéíóú y €; sin Microsoft Word instalado.')
    table=doc.add_table(rows=2,cols=2)
    table.style='Table Grid'
    table.cell(0,0).text='Nombre'
    table.cell(0,1).text='Ejemplo'
    table.cell(1,0).text='Importe'
    table.cell(1,1).text='25 €'
    doc.add_picture(str(image),width=Inches(1.7))
    doc.add_page_break()
    doc.add_heading('SEGUNDA PÁGINA',1)
    doc.add_paragraph('Texto verificable de la segunda página.')
    doc.save(source)


def test_docx_import_without_word_or_libreoffice_preserves_original_and_pages(tmp_path,monkeypatch):
    import revelo_word_import as word
    import pypdfium2 as pdfium
    monkeypatch.setattr(word,'_word_installed',lambda:False)
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    def never(*args,**kwargs):
        raise AssertionError('No debe ejecutar ningún motor externo')
    monkeypatch.setattr(word,'_word_via_com',never)
    monkeypatch.setattr(word,'_word_via_libreoffice',never)
    image=tmp_path/'logo.png'
    Image.new('RGB',(140,70),'#33AABB').save(image)
    original=tmp_path/'Documento de prueba.docx'
    _document(original,image)
    digest=hashlib.sha256(original.read_bytes()).hexdigest()
    exported=word.convert_word_to_pdf(original,tmp_path/'salida')
    assert exported.read_bytes().startswith(b'%PDF-')
    with pdfium.PdfDocument(str(exported)) as pdf:
        assert len(pdf)==2
        for i in range(len(pdf)):
            page=pdf[i]
            try:
                text=page.get_textpage().get_text_range()
                if i==0:
                    assert 'CONTRATO DE PRUEBA' in text
                    assert 'Nombre' in text and 'Importe' in text
                else:
                    assert 'SEGUNDA' in text
            finally:page.close()
    assert hashlib.sha256(original.read_bytes()).hexdigest()==digest


def test_native_docx_pdf_enters_existing_page_import_pipeline(tmp_path,monkeypatch):
    import revelo_word_import as word
    import pytest
    from importlib.util import find_spec
    if find_spec("pdf_import") is None:
        pytest.skip("El proyecto completo no está montado en esta prueba local")
    from pdf_import import import_pdf_pages
    monkeypatch.setattr(word,'_word_installed',lambda:False)
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    image=tmp_path/'imagen.png'
    Image.new('RGB',(140,70),'#116699').save(image)
    original=tmp_path/'Contrato.docx'
    _document(original,image)
    pdf=word.convert_word_to_pdf(original,tmp_path/'salida')
    images,sizes=import_pdf_pages(pdf,tmp_path/'paginas',dpi=80)
    assert len(images)==2
    assert len(sizes)==2
    assert all(p.exists() for p in images)
    with Image.open(images[0]) as first:
        assert first.width>200 and first.height>200


def test_legacy_doc_without_engine_is_not_misinterpreted_as_docx(tmp_path,monkeypatch):
    import revelo_word_import as word
    monkeypatch.setattr(word,'_word_installed',lambda:False)
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    old=tmp_path/'antiguo.doc';old.write_bytes(b'\xd0\xcf\x11\xe0' + b'\x00'*100)
    with pytest.raises(RuntimeError,match=r'\.doc.*Microsoft Word|LibreOffice'):
        word.convert_word_to_pdf(old,tmp_path/'salida')
    assert old.read_bytes().startswith(b'\xd0\xcf\x11\xe0')


def test_corrupt_docx_rejected_without_changing_original(tmp_path,monkeypatch):
    import revelo_word_import as word
    monkeypatch.setattr(word,'_word_installed',lambda:False)
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    invalid=tmp_path/'malo.docx';invalid.write_bytes(b'no es un DOCX')
    with pytest.raises(ValueError,match='DOCX válido'):
        word.convert_word_to_pdf(invalid,tmp_path/'salida')
    assert invalid.read_bytes()==b'no es un DOCX'


def test_office_absent_does_not_open_powershell(monkeypatch,tmp_path):
    import revelo_word_import as word
    calls=[]
    monkeypatch.setattr(word,'_word_installed',lambda:False)
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    monkeypatch.setattr(word.subprocess,'run',lambda *_a,**_k:calls.append(True))
    doc=Document();doc.add_paragraph('Revelo integrado')
    original=tmp_path/'simple.docx';doc.save(original)
    assert word.convert_word_to_pdf(original,tmp_path/'pdf').is_file()
    assert calls==[]

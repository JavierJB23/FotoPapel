"""REVELO v1.11 BLOCK 03 FIX01: Word real + UI que no oculta botones.

La conversión usa Office/LibreOffice del equipo (sin alterar originales). Los
casos sin Office se ejercitan con un convertidor simulado, sin exigir una
licencia instalada al runner de GitHub Actions.
"""
from __future__ import annotations

import hashlib
import shutil
import tempfile
import time
from pathlib import Path

import pytest
from PIL import Image


def test_word_extensions_and_originals_unchanged(tmp_path):
    from revelo_word_import import WORD_EXTENSIONS, convert_word_to_pdf, _powershell_literal
    assert {'.docx','.doc'}.issubset(WORD_EXTENSIONS)
    assert _powershell_literal("C:\\User's Files\\prueba.docx") == "'C:\\User''s Files\\prueba.docx'"
    with pytest.raises(ValueError):
        convert_word_to_pdf(tmp_path/'mal.exe', tmp_path/'convertido')
    doc = tmp_path/'falso.docx'
    doc.write_bytes(b'')
    with pytest.raises(ValueError,match='vacío'):
        convert_word_to_pdf(doc, tmp_path/'convertido')
    assert doc.read_bytes() == b''


def test_word_real_to_pdf_preserves_multiple_pages_when_converter_available(tmp_path):
    import revelo_word_import as word
    if not word._libreoffice_binary():
        # PowerShell está en todos los runners Windows, pero Microsoft Word no.
        # No confundir disponibilidad de COM con presencia del ejecutable PS.
        pytest.skip('LibreOffice no está instalado; conversión Word/COM se comprueba manualmente en Windows')
    from docx import Document
    import pypdfium2
    doc=Document()
    doc.add_heading('REVELO DOCUMENTO WORD',0)
    doc.add_paragraph('Primera página con maquetación y fotografía en español.')
    doc.add_page_break()
    doc.add_heading('SEGUNDA PÁGINA',1)
    doc.add_paragraph('Segundo contenido conservado al importarse.')
    source=tmp_path/'documento de prueba.docx'
    doc.save(source)
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    pdf=word.convert_word_to_pdf(source,tmp_path/'conversion')
    assert pdf.read_bytes().startswith(b'%PDF-')
    with pypdfium2.PdfDocument(str(pdf)) as rendered:
        assert len(rendered)>=2
        for i in range(2):
            page = rendered[i]
            try:
                assert page.get_size()[0]>100
            finally:
                page.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before


def test_word_error_when_no_engine_without_touching_original(monkeypatch,tmp_path):
    import revelo_word_import as word
    source=tmp_path/'informe.docx'
    source.write_bytes(b'not a real document but never alter original')
    monkeypatch.setattr(word,'_libreoffice_binary',lambda:None)
    monkeypatch.setattr(word,'_word_via_com', lambda *_args: (_ for _ in ()).throw(RuntimeError('Word COM no disponible')))
    with pytest.raises((ValueError,RuntimeError),match='Word|LibreOffice|DOCX|válido'):
        word.convert_word_to_pdf(source,tmp_path/'output')
    assert source.read_bytes()==b'not a real document but never alter original'


def test_copy_styles_dialog_stable_footer_and_no_native_listbox(tmp_path):
    import tkinter as tk
    from main import ReveloApp
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('Runner sin escritorio Tk')
    dialog=None
    try:
        app=ReveloApp(root)
        images=[]
        for i in range(3):
            p=tmp_path/f'prueba-{i}.png'
            Image.new('RGB',(140,85),(25*i,90,120)).save(p)
            images.append(p)
        app.paths=images.copy();app.pages=images.copy()
        app.details={p:(140,85) for p in images}
        app.path_labels={p:p.name for p in images}
        dialog=app.open_copy_styles(images[0])
        root.update()
        assert dialog is not None and dialog.winfo_exists()
        assert dialog.winfo_width()>=630
        # Ventana pequeña: los botones siguen visibles, no debajo del contenido.
        dialog.geometry('660x550+45+45')
        root.update()
        def walk(w):
            yield w
            for child in w.winfo_children():
                yield from walk(child)
        widgets=list(walk(dialog))
        assert not any(isinstance(w,tk.Listbox) for w in widgets)
        buttons=[w for w in widgets if isinstance(w,tk.Button)]
        apply=next(w for w in buttons if 'Aplicar a las seleccionadas' in w.cget('text'))
        cancel=next(w for w in buttons if w.cget('text')=='Cancelar')
        for btn in (apply,cancel):
            assert btn.winfo_ismapped()
            assert btn.winfo_rooty() >= dialog.winfo_rooty()
            assert btn.winfo_rooty()+btn.winfo_height() <= dialog.winfo_rooty()+dialog.winfo_height()+2
        assert any(isinstance(w,tk.Canvas) for w in widgets)
    finally:
        if dialog is not None and dialog.winfo_exists():dialog.destroy()
        root.destroy()


def test_word_import_uses_existing_pdf_pipeline_and_shows_original_name(monkeypatch,tmp_path):
    import tkinter as tk
    from main import ReveloApp
    import revelo_word_import as word
    from reportlab.pdfgen import canvas
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('Runner sin escritorio Tk')
    src=tmp_path/'Contrato de prueba.docx'
    src.write_bytes(b'fake word contents for integration test')
    def fake_conversion(source,dest):
        assert source==src
        dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
        pdf=dest/'revelo_word.pdf'
        c=canvas.Canvas(str(pdf), pagesize=(595,842))
        c.setFont('Helvetica',18)
        c.drawString(55,750,'El documento Word se ha convertido')
        c.save()
        return pdf
    monkeypatch.setattr(word,'convert_word_to_pdf',fake_conversion)
    app=None
    try:
        app=ReveloApp(root)
        app.import_paths([src])
        deadline=time.monotonic()+14
        while time.monotonic()<deadline:
            root.update()
            if not app.is_busy:break
            time.sleep(.025)
        assert not app.is_busy,'Importación en segundo plano no terminó'
        assert len(app.pages)==1
        photo=app.pages[0]
        assert 'Contrato de prueba.docx' in app.path_labels[photo]
        assert photo in app.pdf_origins
        assert app.pdf_origins[photo].suffix=='.pdf'
        assert src.read_bytes()==b'fake word contents for integration test'
    finally:
        if app is not None:
            try:app._on_close()
            except Exception:root.destroy()
        else:root.destroy()


def test_word_picker_and_drag_drop_share_same_import_path(monkeypatch,tmp_path):
    import tkinter as tk
    import main
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('Runner sin escritorio Tk')
    try:
        app=main.ReveloApp(root)
        params={}
        def picker(**kwargs):
            params.update(kwargs)
            return ()
        monkeypatch.setattr(main.filedialog,'askopenfilenames',picker)
        app.add_photos()
        filetypes=' '.join(pattern for name,pattern in params['filetypes'])
        assert '*.docx' in filetypes and '*.doc' in filetypes
        source=tmp_path/'Mi contrato.docx'
        source.write_bytes(b'prueba')
        selected=[]
        monkeypatch.setattr(app,'import_paths',lambda files:selected.extend(files))
        from types import SimpleNamespace
        app._on_file_drop(SimpleNamespace(data='{'+str(source)+'}'))
        assert selected==[source]
    finally:root.destroy()


def test_word_patch_is_integrated_after_previous_block03_without_uploading_ui_patch():
    from revelo_v111_fix01_patch import apply_fix01
    import revelo_v111_patch
    calls=[]
    apply_fix01(lambda filename,changes:calls.append((filename,changes)))
    assert len(calls)==1 and calls[0][0]=='main.py'
    assert len(calls[0][1])==4
    for before,after in calls[0][1]:
        assert before!=after and before and after
    import inspect
    code=inspect.getsource(revelo_v111_patch.apply_v111)
    assert 'apply_fix01(patch)' in code

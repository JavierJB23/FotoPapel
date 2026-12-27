"""Revelo 1.11: copia no destructiva y QR móvil de quince minutos."""
from __future__ import annotations

import copy
import io
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from PIL import Image


def _photo(folder, name, color):
    path = folder / name
    Image.new('RGB', (200, 110), color).save(path)
    return path


def test_style_copies_selected_fields_preserving_other_photos_and_caption_text(tmp_path):
    from revelo_style_copy import planned_styles
    a = _photo(tmp_path, 'a.png', 'red')
    b = _photo(tmp_path, 'b.png', 'green')
    c = _photo(tmp_path, 'c.png', 'blue')
    edits = {
        a: {'brightness':1.5,'contrast':1.2,'print_scale':0.8},
        b: {'brightness':0.6,'sharpness':2.0,'print_scale':1.2},
        c: {'brightness':0.4},
    }
    captions = {
        a: {'title':'Título A','detail':'Texto A','photo_scale':0.75,
            'title_color':'#123456','detail_font':'Georgia'},
        b: {'title':'Título B','detail':'Texto B','photo_scale':0.8,
            'title_color':'#ABCDEF'},
        c: {'title':'Título C','detail':'Texto C'},
    }
    wallpapers = {
        a: {'mode':'Color','color':'#112233','opacity':37},
        b: {'mode':'Color','color':'#FF0000','opacity':65},
        c: {'mode':'Color','color':'#FFFF00','opacity':15},
    }
    layouts = {a:{'rect':[0.2,0.25,0.4,0.35]},
               b:{'rect':[0.7,0.3,0.25,0.2]},
               c:{'rect':[0.45,0.4,0.2,0.2]}}
    before=copy.deepcopy((edits,captions,wallpapers,layouts))
    edit2,cap2,bg2,layout2=planned_styles(a,[b],
        {'image','scale','caption','background','layout_size'},
        edits,captions,wallpapers,layouts)
    assert edit2[b]['brightness']==1.5
    assert edit2[b]['contrast']==1.2
    assert edit2[b]['print_scale']==pytest.approx(0.6)
    assert cap2[b]['title']=='Título B' and cap2[b]['detail']=='Texto B'
    assert cap2[b]['title_color']=='#123456'
    assert cap2[b]['detail_font']=='Georgia'
    assert cap2[b]['photo_scale']==1.0
    assert bg2[b]['opacity']==37 and bg2[b]['color']=='#112233'
    assert layout2[b]['rect']==[0.7,0.3,0.4,0.35]
    assert bg2[c]==wallpapers[c] and edit2[c]==edits[c]
    assert (edits,captions,wallpapers,layouts)==before


def test_style_copy_has_no_mutation_on_invalid_input_or_no_targets(tmp_path):
    from revelo_style_copy import planned_styles
    a=_photo(tmp_path,'a.png','red');b=_photo(tmp_path,'b.png','blue')
    edits={a:{'brightness':1.2},b:{'brightness':.4}}
    caps={b:{'title':'NO CAMBIAR'}}
    backgrounds={a:{'mode':'Imagen','image':'/missing_wallpaper.png','opacity':50}}
    layouts={}
    before=copy.deepcopy((edits,caps,backgrounds,layouts))
    with pytest.raises(ValueError):
        planned_styles(a,[b],{'background'},edits,caps,backgrounds,layouts)
    with pytest.raises(ValueError):
        planned_styles(a,[a],{'image'},edits,caps,backgrounds,layouts)
    with pytest.raises(ValueError):
        planned_styles(a,[b],set(),edits,caps,backgrounds,layouts)
    assert (edits,caps,backgrounds,layouts)==before


def test_image_geometry_is_opt_in_and_background_can_revert_to_inherit(tmp_path):
    from revelo_style_copy import planned_styles
    a=_photo(tmp_path,'a.png','red');b=_photo(tmp_path,'b.png','blue')
    edits={a:{'turns':1,'contrast':1.5},b:{'turns':2,'contrast':.7}}
    wall={b:{'mode':'Color','color':'#AABBCC','opacity':88}}
    ed,_,bg,_=planned_styles(a,[b],{'image','background'},edits,{},wall,{})
    assert ed[b]['contrast']==1.5 and ed[b]['turns']==2
    assert b not in bg, 'Heredar fondo general borra solo la excepción destino'
    ed2,_,_,_=planned_styles(a,[b],{'geometry'},edits,{},wall,{})
    assert ed2[b]['turns']==1
    assert ed2[b]['contrast']==.7


def test_qr_page_has_large_selection_reuse_and_clear_terminal_states():
    from mobile_import import _mobile_page
    page=_mobile_page().decode('utf-8')
    for word in ('Selecciona las fotografías','Enviar fotos',
                 '15:00','Móvil desconectado','Tiempo agotado',
                 'Puedes seleccionar otra tanda','id="files"', 'id="send"',
                 'class="big pick"','class="big send"'):
        assert word in page, word
    assert '#files{position:absolute' in page and 'opacity:0' in page


def test_qr_upload_session_expires_on_server_and_preserves_security(tmp_path):
    from mobile_import import PhoneTransferServer
    received=[]
    server=PhoneTransferServer(tmp_path/'mobile',received.append,host='127.0.0.1')
    try:
        with urlopen(server.url.replace('/?t=','/status?t='),timeout=8) as r:
            state=json.load(r)
        assert state['state']=='active'
        assert 888 <= state['remaining_seconds'] <= 900
        assert server.deadline > time.monotonic()
        with pytest.raises(HTTPError) as unauth:
            urlopen(f'http://127.0.0.1:{server.port}/status',timeout=8)
        assert unauth.value.code==403

        # Caducar artificialmente el reloj del servidor: NO se espera 15 min.
        server.deadline=time.monotonic()-1
        with urlopen(server.url.replace('/?t=','/status?t='),timeout=8) as r:
            assert json.load(r)['state']=='expired'
        body=io.BytesIO();Image.new('RGB',(60,60),'blue').save(body,format='PNG')
        request=Request(server.url.replace('/?t=','/upload?t='),method='POST',
                        data=body.getvalue(),headers={'X-Filename':'foto.png'})
        with pytest.raises(HTTPError) as rejection:
            urlopen(request,timeout=8)
        assert rejection.value.code==410
        assert not received and not list((tmp_path/'mobile').iterdir())
    finally:
        server.stop()


def test_qr_active_session_accepts_multiple_batches_without_re_scan(tmp_path):
    from mobile_import import PhoneTransferServer
    received=[]
    server=PhoneTransferServer(tmp_path/'uploads',received.append,host='127.0.0.1')
    try:
        url=server.url.replace('/?t=','/upload?t=')
        for i in range(3):
            file=io.BytesIO();Image.new('RGB',(30,20),(10*i,40,70)).save(file,'PNG')
            req=Request(url,method='POST',data=file.getvalue(),
                        headers={'X-Filename':f'foto{i}.png'})
            with urlopen(req,timeout=8) as res:
                assert json.load(res)['ok']
        assert len(received)==3 and server.session_state()=='active'
        with urlopen(server.url.replace('/?t=','/status?t='),timeout=8) as r:
            assert json.load(r)['received']==3
    finally:
        server.stop()


def test_style_dialog_is_connected_to_photo_cards(tmp_path):
    import tkinter as tk
    from main import ReveloApp
    from processor import source_dimensions
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('No hay escritorio Tk completo')
    dialog=None
    try:
        app=ReveloApp(root)
        a=_photo(tmp_path,'a.png','red');b=_photo(tmp_path,'b.png','blue')
        app.paths=[a,b];app.pages=[a,b]
        app.details={p:source_dimensions(p) for p in (a,b)}
        app.path_labels={p:p.name for p in (a,b)}
        app.render_library();root.update()
        def walk(w):
            yield w
            for child in w.winfo_children(): yield from walk(child)
        assert any(isinstance(w,tk.Button) and 'Copiar estilos' in w.cget('text')
                   for w in walk(app.library_area.inner))
        dialog=app.open_copy_styles(a)
        root.update()
        assert dialog is not None and dialog.winfo_exists()
        assert any(isinstance(w,tk.Button) and 'Aplicar a las seleccionadas' in w.cget('text')
                   for w in walk(dialog))
    finally:
        if dialog is not None and dialog.winfo_exists():dialog.destroy()
        root.destroy()


def test_qr_desktop_displays_countdown_and_expires_without_accepting_uploads(monkeypatch):
    """Integración Windows: el temporizador visible y el servidor comparten plazo."""
    import tkinter as tk
    import mobile_import
    import main
    monkeypatch.setattr(mobile_import, 'local_ip', lambda: '127.0.0.1')
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('Sin escritorio Tk')
    app=None
    try:
        app=main.ReveloApp(root)
        app.open_mobile_import()
        root.update()
        server=app.mobile_server
        assert server is not None and server.session_state()=='active'
        assert app._qr15_clock.cget('text')[:2] in ('15','14')
        server.deadline=time.monotonic()-1
        root.after(650,root.quit)
        root.mainloop()
        assert 'TIEMPO AGOTADO' in app.mobile_status.get()
        assert server.session_state()=='expired'
        app._close_mobile_import()
        assert server.session_state()=='disconnected'
    finally:
        if app is not None:app._close_mobile_import()
        root.destroy()

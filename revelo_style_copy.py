"""Revelo v1.11.0 — Copiar estilos entre fotografías (sin modificar originales).

Toda transferencia de estilos se valida de forma transaccional: se preparan
copias de todos los diccionarios, se comprueban, y solo entonces la interfaz
las publica. La posición y la foto original nunca se copian implícitamente.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from photo_edits import validate_edits
from advanced_layout import validate_caption, has_caption
from layout_editor import validate_layout_item
from revelo_backgrounds import validate_background_spec
from editorial_theme import apply_window_skin

BG = '#081928'
SURFACE = '#103044'
PANEL = '#193A4E'
TEXT = '#F1F6FB'
MUTED = '#9CB1C7'
ACCENT = '#4CE8D4'

IMAGE_KEYS = ('brightness', 'contrast', 'saturation', 'sharpness', 'auto_correct')
GEOMETRY_KEYS = ('turns', 'flip_h', 'flip_v', 'straighten', 'crop', 'ops')
CAPTION_STYLE_KEYS = ('title_font', 'detail_font', 'title_size', 'detail_size',
                      'title_color', 'detail_color', 'align')
GROUPS = ('image', 'geometry', 'scale', 'caption', 'background', 'layout_size')
LABELS = {
    'image': 'Brillo, contraste, color y nitidez',
    'geometry': 'Giros, volteos y recortes (opcional)',
    'scale': 'Escala de impresión',
    'caption': 'Tipografía, colores y alineación de pies de foto',
    'background': 'Fondo individual y opacidad',
    'layout_size': 'Tamaño del recuadro en diseño libre (opcional)',
}


def planned_styles(source, targets, choices, photo_edits, captions, backgrounds, layouts):
    """Calcula cuatro estados independientes, sin cambiar argumentos originales.

    ``source`` siempre se excluye de ``targets``. Las leyendas de destino
    conservan exactamente sus textos. Fondo ausente significa 'heredar general'.
    """
    chosen = set(choices)
    if not chosen or not chosen.issubset(GROUPS):
        raise ValueError('Selecciona al menos un estilo válido.')
    if not isinstance(source, Path):
        source = Path(source)
    destinations = list(dict.fromkeys(Path(p) for p in targets if Path(p) != source))
    if not destinations:
        raise ValueError('Selecciona al menos una fotografía de destino diferente.')
    updated_edits = deepcopy(photo_edits)
    updated_captions = deepcopy(captions)
    updated_backgrounds = deepcopy(backgrounds)
    updated_layouts = deepcopy(layouts)

    src_edit = validate_edits(photo_edits.get(source))
    src_caption = validate_caption(captions.get(source))
    src_layout = validate_layout_item(layouts.get(source))
    src_background = validate_background_spec(backgrounds.get(source))
    if 'background' in chosen and src_background.get('mode') == 'Imagen':
        wallpaper = Path(src_background['image'])
        if not wallpaper.is_file():
            raise ValueError('No se encuentra la imagen del fondo original.')

    for dest in destinations:
        if 'image' in chosen or 'geometry' in chosen or 'scale' in chosen:
            edit = validate_edits(updated_edits.get(dest))
            for group, keys in (('image', IMAGE_KEYS), ('geometry', GEOMETRY_KEYS)):
                if group in chosen:
                    for name in keys:
                        edit[name] = deepcopy(src_edit[name])
            if 'scale' in chosen:
                # Un antiguo pie de foto podía acumular otro multiplicador.
                # Al copiar la escala resultante se normaliza a uno solo.
                src_factor = float(src_caption.get('photo_scale', 1.0))
                edit['print_scale'] = round(src_edit['print_scale'] * src_factor, 5)
            edit = validate_edits(edit)
            updated_edits[dest] = edit
        if 'caption' in chosen or 'scale' in chosen:
            caption = validate_caption(updated_captions.get(dest))
            if 'caption' in chosen:
                # No transferir texto, ni posición de leyenda, ni placement:
                # cada foto mantiene su contenido y posición individuales.
                for name in CAPTION_STYLE_KEYS:
                    if name in src_caption:
                        caption[name] = deepcopy(src_caption[name])
                    else:
                        caption.pop(name, None)
            if 'scale' in chosen:
                caption['photo_scale'] = 1.0
            updated_captions[dest] = validate_caption(caption)
        if 'background' in chosen:
            if src_background:
                updated_backgrounds[dest] = deepcopy(src_background)
            else:
                updated_backgrounds.pop(dest, None)
        if 'layout_size' in chosen and 'rect' in src_layout:
            layout = validate_layout_item(updated_layouts.get(dest))
            if 'rect' in layout:
                x, y, _, _ = layout['rect']
                _, _, w, h = src_layout['rect']
                layout['rect'] = [x, y, w, h]
                if 'stretch' in src_layout:
                    layout['stretch'] = src_layout['stretch']
                updated_layouts[dest] = validate_layout_item(layout)

    return updated_edits, updated_captions, updated_backgrounds, updated_layouts


def install(ReveloApp):
    def open_copy_styles(self, source_path=None):
        if self.is_busy:
            return
        photos = [p for p in self.paths if p not in self.special_pages]
        if len(photos) < 2:
            messagebox.showinfo('Copiar estilos',
                'Necesitas al menos dos fotografías para copiar sus ajustes.', parent=self.root)
            return
        previous = getattr(self, '_style_copy_window', None)
        if previous is not None and previous.winfo_exists():
            previous.lift()
            previous.focus_set()
            return
        source = source_path if source_path in photos else photos[0]
        dialog = tk.Toplevel(self.root)
        self._style_copy_window = dialog
        dialog.title('Revelo · Copiar y pegar estilos')
        dialog.geometry('720x745')
        dialog.minsize(640, 600)
        dialog.configure(bg=BG)
        frame = tk.Frame(dialog, bg=BG, padx=26, pady=20)
        frame.pack(fill='both', expand=True)
        self._label(frame, 'COPIAR ESTILOS ENTRE FOTOGRAFÍAS', size=17,
                    weight='bold').pack(anchor='w')
        self._label(frame, 'Elige la foto de origen, marca las de destino y selecciona qué ajustes copiar. '
                    'Las imágenes originales nunca se modifican.',
                    size=10, color=MUTED, wraplength=650, justify='left').pack(anchor='w',pady=(7,15))

        def title_for(p):
            return self.path_labels.get(p, p.name)
        source_area = tk.Frame(frame, bg=SURFACE, padx=14, pady=12)
        source_area.pack(fill='x', pady=(0,11))
        self._label(source_area, 'FOTOGRAFÍA DE ORIGEN', color=ACCENT,
                    weight='bold').pack(anchor='w')
        options = [title_for(p) for p in photos]
        source_idx = tk.IntVar(value=photos.index(source))
        from tkinter import ttk
        selector = ttk.Combobox(source_area, state='readonly', values=[f'{i+1:02d} · {name}'
                     for i,name in enumerate(options)], width=65)
        selector.current(source_idx.get())
        selector.pack(fill='x',pady=(8,0))

        targets_area=tk.Frame(frame, bg=SURFACE, padx=14, pady=12)
        targets_area.pack(fill='both', expand=True, pady=(0,10))
        self._label(targets_area, 'FOTOGRAFÍAS DE DESTINO', color=ACCENT,
                    weight='bold').pack(anchor='w',pady=(0,7))
        listing=tk.Listbox(targets_area, selectmode='multiple', exportselection=False,
                           bg=PANEL, fg=TEXT, selectbackground='#236A6E',
                           selectforeground='#FFFFFF', relief='flat', highlightthickness=0,
                           font=('Segoe UI',10), height=7)
        listing.pack(fill='both', expand=True)
        current_destinations=[]
        def refill(*_):
            old = {current_destinations[i] for i in listing.curselection()
                   if i<len(current_destinations)}
            current_destinations.clear()
            current_destinations.extend(p for p in photos if p != photos[selector.current()])
            listing.delete(0,'end')
            for p in current_destinations:
                listing.insert('end',title_for(p))
            for i,p in enumerate(current_destinations):
                if p in old: listing.selection_set(i)
        refill()
        selector.bind('<<ComboboxSelected>>',refill)
        choicesbar = tk.Frame(targets_area,bg=SURFACE)
        choicesbar.pack(fill='x',pady=(6,0))
        self._button(choicesbar,'Seleccionar todas',
                     lambda:listing.selection_set(0,'end'),small=True).pack(side='left')
        self._button(choicesbar,'Ninguna',
                     lambda:listing.selection_clear(0,'end'),small=True).pack(side='left',padx=(8,0))

        fields=tk.Frame(frame,bg=SURFACE,padx=14,pady=10)
        fields.pack(fill='x')
        self._label(fields,'QUÉ AJUSTES COPIAR',color=ACCENT,
                    weight='bold').pack(anchor='w',pady=(0,7))
        enabled={}
        for key in GROUPS:
            value=tk.BooleanVar(value=(key in ('image','scale')))
            enabled[key]=value
            tk.Checkbutton(fields,text=LABELS[key],variable=value,
                           bg=SURFACE,fg=TEXT,selectcolor=PANEL,
                           activebackground=SURFACE,activeforeground=TEXT,
                           font=('Segoe UI',10),anchor='w').pack(fill='x',pady=1)

        footer = tk.Frame(frame,bg=BG)
        footer.pack(fill='x',pady=(15,0))
        def close():
            self._style_copy_window=None
            if dialog.winfo_exists(): dialog.destroy()
        def apply():
            picks=[current_destinations[i] for i in listing.curselection()]
            groups={key for key,var in enabled.items() if var.get()}
            try:
                source=photos[selector.current()]
                edits,captions,backgrounds,layouts=planned_styles(source,picks,groups,
                    self.photo_edits,self.captions,self.background_overrides,self.layout_items)
                # Todas las comprobaciones se hacen antes de cambiar el estado.
                self.photo_edits=edits
                self.captions=captions
                self.background_overrides=backgrounds
                self.layout_items=layouts
                self.thumbnails.clear()
                self.thumbnails_small.clear()
                self.sheet_thumbnails.clear()
                self.render_library();self.render_order()
                if self.preview_window is not None and self.preview_window.winfo_exists():
                    self._show_preview_page()
                self.feedback.set(f'✓ Estilos copiados a {len(picks)} fotografía(s).')
                close()
            except (ValueError, OSError) as exc:
                messagebox.showwarning('Copiar estilos',str(exc),parent=dialog)
        self._button(footer,'Aplicar a las seleccionadas',apply,accent=True).pack(side='right')
        self._button(footer,'Cancelar',close,small=True).pack(side='right',padx=(0,12))
        dialog.protocol('WM_DELETE_WINDOW',close)
        apply_window_skin(dialog,compact=True)
        return dialog
    ReveloApp.open_copy_styles = open_copy_styles

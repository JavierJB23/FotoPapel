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
    """Ventana con pie fijo y selección de destinos moderna (sin Listbox)."""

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
            return previous

        source = source_path if source_path in photos else photos[0]
        dialog = tk.Toplevel(self.root)
        self._style_copy_window = dialog
        dialog.title('Revelo · Copiar y pegar estilos')
        dialog.configure(bg=BG)
        # Altura adaptada a la pantalla; el pie permanece fijo aunque haya scroll.
        screen_h = max(600, dialog.winfo_screenheight())
        screen_w = max(720, dialog.winfo_screenwidth())
        width = min(830, max(660, screen_w - 100))
        height = min(780, max(530, screen_h - 125))
        dialog.geometry(f'{width}x{height}')
        dialog.minsize(630, 490)

        outer = tk.Frame(dialog, bg=BG, padx=22, pady=12)
        outer.pack(fill='both', expand=True)

        def close():
            self._style_copy_window = None
            if dialog.winfo_exists():
                dialog.destroy()

        # PRIMERO se reserva el pie: Pack nunca lo sacrifica al crecer el centro.
        footer = tk.Frame(outer, bg=BG, height=65)
        footer.pack(side='bottom', fill='x')
        footer.pack_propagate(False)
        tk.Frame(footer, bg='#326273', height=1).pack(fill='x', pady=(3, 10))
        footer_actions = tk.Frame(footer, bg=BG)
        footer_actions.pack(fill='x')

        content_host = tk.Frame(outer, bg=BG)
        content_host.pack(side='top', fill='both', expand=True)
        scrollbar = tk.Scrollbar(content_host, orient='vertical', width=12,
                                bg=PANEL, troughcolor=BG, activebackground=ACCENT)
        scrollbar.pack(side='right', fill='y')
        canvas = tk.Canvas(content_host, bg=BG, borderwidth=0,
                           highlightthickness=0, yscrollcommand=scrollbar.set)
        canvas.pack(side='left', fill='both', expand=True)
        scrollbar.configure(command=canvas.yview)
        body = tk.Frame(canvas, bg=BG, padx=5, pady=3)
        body_id = canvas.create_window((0, 0), window=body, anchor='nw')
        body.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(body_id, width=e.width))

        def wheel(event):
            if event.delta:
                canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
            elif getattr(event, 'num', None) in (4, 5):
                canvas.yview_scroll(-1 if event.num == 4 else 1, 'units')
            return 'break'
        # Los binds locales no capturan el scroll de las demás ventanas.
        def bind_scroll(widget):
            widget.bind('<MouseWheel>', wheel, add='+')
            widget.bind('<Button-4>', wheel, add='+')
            widget.bind('<Button-5>', wheel, add='+')
            for ch in widget.winfo_children():
                bind_scroll(ch)

        self._label(body, 'COPIAR ESTILOS ENTRE FOTOGRAFÍAS', size=16,
                    weight='bold').pack(anchor='w', pady=(0, 5))
        self._label(body, 'Elige una fotografía de origen, los destinos y los ajustes que quieres compartir. '
                    'Los originales, los títulos y los textos no se modifican.',
                    color=MUTED, size=10, wraplength=690, justify='left').pack(anchor='w', pady=(0, 14))

        def title_for(p):
            return self.path_labels.get(p, p.name)

        source_area = tk.Frame(body, bg=SURFACE, padx=15, pady=11)
        source_area.pack(fill='x', pady=(0, 11))
        self._label(source_area, '01  ·  FOTOGRAFÍA DE ORIGEN', color=ACCENT,
                    weight='bold').pack(anchor='w')
        from tkinter import ttk
        selector = ttk.Combobox(source_area, state='readonly',
            values=[f'{i+1:02d} · {title_for(p)}' for i,p in enumerate(photos)],
            font=('Segoe UI', 10))
        selector.current(photos.index(source))
        selector.pack(fill='x', pady=(8, 0), ipady=3)

        target_area = tk.Frame(body, bg=SURFACE, padx=15, pady=11)
        target_area.pack(fill='x', pady=(0, 11))
        target_top = tk.Frame(target_area, bg=SURFACE)
        target_top.pack(fill='x', pady=(0, 8))
        self._label(target_top, '02  ·  FOTOGRAFÍAS DE DESTINO', color=ACCENT,
                    weight='bold').pack(side='left')
        count_label = self._label(target_top, '0 seleccionadas', color=MUTED, size=9)
        count_label.pack(side='right')
        actions = tk.Frame(target_area, bg=SURFACE)
        actions.pack(fill='x', pady=(0, 8))
        dest_rows = tk.Frame(target_area, bg=SURFACE)
        dest_rows.pack(fill='x')
        selected = {}
        current_destinations = []
        destination_widgets = {}

        def refresh_count(*_):
            count = sum(bool(v.get()) for v in selected.values())
            count_label.configure(text=f'{count} seleccionada' if count == 1 else f'{count} seleccionadas')
            for p, widgets in list(destination_widgets.items()):
                if not widgets[0].winfo_exists():
                    continue
                checked = bool(selected.get(p) and selected[p].get())
                row, icon, caption = widgets
                bg = '#20585C' if checked else PANEL
                row.configure(bg=bg)
                icon.configure(bg=ACCENT if checked else '#315266',
                               fg=BG if checked else TEXT,
                               text='✓' if checked else '+')
                caption.configure(bg=bg, fg=TEXT)

        def choose_all(value):
            for v in selected.values():
                v.set(value)
            refresh_count()

        self._button(actions, 'Seleccionar todas', lambda: choose_all(True),
                     small=True).pack(side='left')
        self._button(actions, 'Ninguna', lambda: choose_all(False),
                     small=True).pack(side='left', padx=(9, 0))

        def refill(*_):
            old = {p for p,v in selected.items() if v.get()}
            current_destinations[:] = [p for p in photos if p != photos[selector.current()]]
            selected.clear()
            destination_widgets.clear()
            for ch in dest_rows.winfo_children():
                ch.destroy()
            for i,p in enumerate(current_destinations):
                selected[p] = tk.BooleanVar(value=p in old)
                row = tk.Frame(dest_rows, bg=PANEL, padx=9, pady=6,
                               highlightthickness=1, highlightbackground='#316176')
                row.pack(fill='x', pady=(0, 5))
                icon = tk.Label(row, font=('Segoe UI', 11, 'bold'), width=2,
                                relief='flat', padx=6, pady=3)
                icon.pack(side='left', padx=(0, 11))
                caption = tk.Label(row, text=f'{i+1:02d}  {title_for(p)}',
                                   font=('Segoe UI', 10), anchor='w',
                                   justify='left', wraplength=570)
                caption.pack(side='left', fill='x', expand=True, pady=3)
                destination_widgets[p] = (row, icon, caption)
                def toggle(_ev=None, path=p):
                    selected[path].set(not selected[path].get())
                    refresh_count()
                for w in (row, icon, caption):
                    w.bind('<Button-1>', toggle)
                bind_scroll(row)
            refresh_count()
            canvas.yview_moveto(0)
        refill()
        selector.bind('<<ComboboxSelected>>', refill)

        fields = tk.Frame(body, bg=SURFACE, padx=15, pady=11)
        fields.pack(fill='x', pady=(0, 10))
        self._label(fields, '03  ·  QUÉ AJUSTES COPIAR', color=ACCENT,
                    weight='bold').pack(anchor='w', pady=(0, 9))
        choices_grid = tk.Frame(fields, bg=SURFACE)
        choices_grid.pack(fill='x')
        choices_grid.grid_columnconfigure(0, weight=1)
        choices_grid.grid_columnconfigure(1, weight=1)
        enabled = {}
        for i,key in enumerate(GROUPS):
            var = tk.BooleanVar(value=key in ('image','scale'))
            enabled[key] = var
            chk = tk.Checkbutton(choices_grid, text=LABELS[key], variable=var,
                  indicatoron=False, relief='flat', borderwidth=0, highlightthickness=0,
                  font=('Segoe UI', 9), anchor='w', padx=11, pady=9,
                  bg=PANEL, fg=TEXT, selectcolor='#206663',
                  activebackground='#245469', activeforeground=TEXT,
                  cursor='hand2')
            chk.grid(row=i//2, column=i%2, sticky='ew', padx=(0, 7) if i%2 == 0 else (7, 0), pady=4)

        status = self._label(footer_actions, 'Puedes desplazarte sin perder los botones.',
                             color=MUTED, size=9)
        status.pack(side='left', fill='x', expand=True)

        def apply():
            picks = [p for p in current_destinations if selected[p].get()]
            groups = {key for key, var in enabled.items() if var.get()}
            try:
                source = photos[selector.current()]
                edits, captions, backgrounds, layouts = planned_styles(source, picks, groups,
                    self.photo_edits, self.captions, self.background_overrides, self.layout_items)
                self.photo_edits = edits
                self.captions = captions
                self.background_overrides = backgrounds
                self.layout_items = layouts
                self.thumbnails.clear()
                self.thumbnails_small.clear()
                self.sheet_thumbnails.clear()
                self.render_library()
                self.render_order()
                if self.preview_window is not None and self.preview_window.winfo_exists():
                    self._show_preview_page()
                self.feedback.set(f'✓ Estilos copiados a {len(picks)} fotografía(s).')
                close()
            except (ValueError, OSError) as exc:
                messagebox.showwarning('Copiar estilos', str(exc), parent=dialog)

        self._button(footer_actions, 'Aplicar a las seleccionadas', apply,
                     accent=True).pack(side='right')
        self._button(footer_actions, 'Cancelar', close,
                     small=True).pack(side='right', padx=(0, 10))

        dialog.protocol('WM_DELETE_WINDOW', close)
        dialog.bind('<Escape>', lambda _ev: close())
        apply_window_skin(dialog, compact=True)
        # Soporta el desplazamiento aunque la ventana sea pequeña.
        bind_scroll(body)
        return dialog

    ReveloApp.open_copy_styles = open_copy_styles

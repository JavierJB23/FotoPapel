"""REVELO v1.11 BLOCK 03 FIX01 — integrar Word sin tocar el motor PDF.

Se ejecuta al FINAL del parche acumulado, con main.py ya actualizado a v1.11.
Cada anclaje se exige único: si cambia el checkout, se detiene ANTES de compilar.
"""


def apply_fix01(patch):
    patch('main.py', [
        (
            '        names = filedialog.askopenfilenames(\n'
            '            title="Selecciona fotos o documentos PDF", filetypes=[\n'
            '                ("Fotos y PDF", "*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.heic *.heif *.pdf"),\n'
            '                ("Documentos PDF", "*.pdf"),\n'
            '                ("Imágenes", "*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.heic *.heif"),\n'
            '                ("Todos los archivos", "*.*"),\n'
            '            ],\n',
            '        names = filedialog.askopenfilenames(\n'
            '            title="Selecciona fotografías, PDF o documentos Word", filetypes=[\n'
            '                ("Fotos, PDF y Word", "*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.heic *.heif *.pdf *.docx *.doc"),\n'
            '                ("Documentos Word", "*.docx *.doc"),\n'
            '                ("Documentos PDF", "*.pdf"),\n'
            '                ("Imágenes", "*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.heic *.heif"),\n'
            '                ("Todos los archivos", "*.*"),\n'
            '            ],\n',
        ),
        (
            "                                            if p.is_file() and (p.suffix.lower() in SUPPORTED_EXTENSIONS\n"
            "                                                                or p.suffix.lower() == '.pdf')),",
            "                                            if p.is_file() and (p.suffix.lower() in SUPPORTED_EXTENSIONS\n"
            "                                                                or p.suffix.lower() in ('.pdf','.docx','.doc'))),",
        ),
        (
            "                elif path.is_file() and (path.suffix.lower() in SUPPORTED_EXTENSIONS\n"
            "                                         or path.suffix.lower() == '.pdf'):",
            "                elif path.is_file() and (path.suffix.lower() in SUPPORTED_EXTENSIONS\n"
            "                                         or path.suffix.lower() in ('.pdf','.docx','.doc')):",
        ),
        (
            "                elif source.suffix.lower() in SUPPORTED_EXTENSIONS:\n",
            "                elif source.suffix.lower() in ('.docx', '.doc'):\n"
            "                    # Conversión completamente local, en el hilo de importación.\n"
            "                    # Word/LibreOffice exporta la maquetación al mismo lector PDF.\n"
            "                    try:\n"
            "                        conversions = getattr(self, '_word_conversions', {})\n"
            "                        previous_pdf = conversions.get(source)\n"
            "                        if previous_pdf is not None and previous_pdf in self.pdf_origins.values():\n"
            "                            continue  # Este Word ya está cargado en el documento.\n"
            "                        from revelo_word_import import convert_word_to_pdf\n"
            "                        folder = Path(self.pdf_temp.name) / ('word_' + uuid.uuid4().hex)\n"
            "                        result_pdf = convert_word_to_pdf(source, folder)\n"
            "                        image_paths, page_sizes = import_pdf_pages(result_pdf, folder / 'paginas',\n"
            "                            progress=lambda i,n,name: self.updates.put(('import_progress', i, n, source.name)))\n"
            "                        paper, has_mixed = matched_paper(page_sizes)\n"
            "                        if detected_paper is None:\n"
            "                            detected_paper = paper\n"
            "                        mixed_pdf = mixed_pdf or has_mixed\n"
            "                        for page_number, image in enumerate(image_paths, 1):\n"
            "                            items.append((image, source_dimensions(image),\n"
            "                                          f'{source.name} · pág. {page_number}', result_pdf))\n"
            "                        conversions = dict(conversions)\n"
            "                        conversions[source] = result_pdf\n"
            "                        self._word_conversions = conversions\n"
            "                    except (OSError, ValueError, RuntimeError) as error:\n"
            "                        errors.append(f'{source.name}: {error}')\n"
            "                elif source.suffix.lower() in SUPPORTED_EXTENSIONS:\n",
        ),
    ])

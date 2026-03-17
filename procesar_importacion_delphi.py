#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para procesar XMLs descargados y prepararlos para importación con Delphi

Este script:
1. Busca XMLs descargados de Aruba
2. Los organiza en la estructura esperada por SaveInvoiceDocumentsByFile
3. Genera un script/lista para importar con tu código Delphi
"""

import os
import json
from pathlib import Path
from aruba_downloader import load_config

def find_downloaded_xmls(docs_path: Path) -> list:
    """Encuentra todos los XMLs descargados"""
    xmls = []
    for item in docs_path.iterdir():
        if item.is_dir():
            # Buscar XMLs en la carpeta
            for xml_file in item.glob('*.xml'):
                if not xml_file.name.endswith('.p7m'):
                    xmls.append(xml_file)
    return xmls

def prepare_for_delphi_import(xml_path: Path, import_base: Path) -> Path:
    """
    Prepara un XML para importación:
    - Copia XML a import_base/[nombre_xml]/[nombre].xml
    - Copia PDFs relacionados
    - Copia attachments
    
    Returns:
        Ruta al XML en la carpeta de importación
    """
    # Nombre base sin extensión
    base_name = xml_path.stem.replace('.xml', '')
    
    # Crear subcarpeta
    import_dir = import_base / base_name
    import_dir.mkdir(parents=True, exist_ok=True)
    
    # Copiar XML
    dest_xml = import_dir / xml_path.name
    if not dest_xml.exists():
        import shutil
        shutil.copy2(xml_path, dest_xml)
        print(f"  Copiado XML: {dest_xml}")
    
    # Buscar PDFs en la carpeta original
    source_dir = xml_path.parent
    for pdf in source_dir.glob('*.pdf'):
        dest_pdf = import_dir / pdf.name
        if not dest_pdf.exists():
            import shutil
            shutil.copy2(pdf, dest_pdf)
            print(f"  Copiado PDF: {dest_pdf.name}")
    
    # Buscar attachments (archivos que no son XML ni PDF con el nombre base)
    for att in source_dir.glob('*'):
        if att.is_file() and att.suffix.upper() not in ['.XML', '.PDF', '.ZIP']:
            # Verificar si no es el PDF principal
            if not att.name.startswith(base_name):
                dest_att = import_dir / att.name
                if not dest_att.exists():
                    import shutil
                    shutil.copy2(att, dest_att)
                    print(f"  Copiado attachment: {att.name}")
    
    return dest_xml

def generate_delphi_import_script(xml_paths: list, output_file: Path):
    """Genera un script Pascal con las llamadas a importar"""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("// Script generado automáticamente para importar facturas de Aruba\n")
        f.write("// Ejecutar después de descargar facturas\n\n")
        f.write("procedure ImportArubaInvoices(AConn: TADOConnection);\n")
        f.write("var\n")
        f.write("  XmlPath: string;\n")
        f.write("begin\n")
        f.write("  if AConn = nil or not AConn.Connected then\n")
        f.write("    raise Exception.Create('Conexión no disponible');\n\n")
        
        for xml_path in xml_paths:
            # Convertir ruta Windows a formato Pascal (escapar backslashes)
            pascal_path = str(xml_path).replace('\\', '\\')
            f.write(f"  // {Path(xml_path).name}\n")
            f.write(f"  XmlPath := '{pascal_path}';\n")
            f.write(f"  if FileExists(XmlPath) then\n")
            f.write(f"  begin\n")
            f.write(f"    try\n")
            f.write(f"      ImportFPAFile(AConn, XmlPath);\n")
            f.write(f"      SaveInvoiceDocumentsByFile(AConn, XmlPath, False);\n")
            f.write(f"      WriteLn('Importado: ', ExtractFileName(XmlPath));\n")
            f.write(f"    except\n")
            f.write(f"      on E: Exception do\n")
            f.write(f"        WriteLn('Error importando ', ExtractFileName(XmlPath), ': ', E.Message);\n")
            f.write(f"    end;\n")
            f.write(f"  end;\n\n")
        
        f.write("end;\n")

def main():
    print("="*60)
    print("PREPARACIÓN DE ARCHIVOS PARA IMPORTACIÓN DELPHI")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    docs_path = Path(config.get('download_path') or 'DOCS')
    import_path = config.get('import_path', '')
    
    if not import_path:
        import_path = input('Ruta base para importación (ej: \\\\192.168.199.100\\fileserp\\DocumentosProveedores70\\Facturas\\): ').strip()
        if not import_path:
            print("Error: Se requiere ruta de importación")
            return 1
    
    import_base = Path(import_path)
    import_base.mkdir(parents=True, exist_ok=True)
    
    print(f"Buscando XMLs en: {docs_path}")
    print(f"Preparando en: {import_base}")
    print()
    
    # Buscar XMLs descargados
    xmls = find_downloaded_xmls(docs_path)
    print(f"Encontrados {len(xmls)} XMLs descargados")
    print()
    
    if not xmls:
        print("No hay XMLs para procesar")
        return 0
    
    # Preparar cada XML
    prepared_xmls = []
    for xml_path in xmls:
        print(f"Procesando: {xml_path.name}")
        try:
            dest_xml = prepare_for_delphi_import(xml_path, import_base)
            prepared_xmls.append(dest_xml)
        except Exception as e:
            print(f"  Error: {e}")
    
    print()
    print(f"Preparados {len(prepared_xmls)} XMLs para importación")
    print()
    
    # Generar script Delphi
    script_path = Path('import_aruba_invoices.pas')
    generate_delphi_import_script(prepared_xmls, script_path)
    print(f"Script Delphi generado: {script_path}")
    print()
    print("Para importar, ejecuta en Delphi:")
    print("  ImportArubaInvoices(AConn);")
    
    return 0

if __name__ == "__main__":
    exit(main())



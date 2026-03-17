#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descargador e Importador Automático de Facturas Aruba
Descarga facturas de Aruba e importa automáticamente a SQL Server
"""

import json
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config
from fpa_importer import FPAImporter

def main():
    print("="*60)
    print("DESCARGADOR E IMPORTADOR AUTOMÁTICO DE FACTURAS ARUBA")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # ===== CONFIGURACIÓN ARUBA =====
    username = config.get('username', '') or input('Usuario Aruba: ').strip()
    password = config.get('password', '') or input('Contraseña Aruba: ').strip()
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    download_path = config.get('download_path') or None
    
    if not username or not password:
        print("Error: Se requiere usuario y contraseña de Aruba")
        return 1
    
    # ===== CONFIGURACIÓN SQL SERVER =====
    print("\n--- Configuración SQL Server ---")
    sql_config = config.get('sql_server', {})
    
    connection_string = sql_config.get('connection_string', '')
    if not connection_string:
        server = sql_config.get('server', '') or input('Servidor SQL Server: ').strip()
        database = sql_config.get('database', '') or input('Base de datos: ').strip()
        sql_username = sql_config.get('username', '') or input('Usuario SQL: ').strip()
        sql_password = sql_config.get('password', '') or input('Contraseña SQL: ').strip()
        
        if not all([server, database, sql_username, sql_password]):
            print("Error: Se requieren todos los datos de SQL Server")
            return 1
    else:
        server = database = sql_username = sql_password = None
    
    # ===== CONFIGURACIÓN RUTAS =====
    if download_path is None:
        download_path = str(Path(__file__).parent / "DOCS")
    
    import_base_path = config.get('import_path', '')
    if not import_base_path:
        import_base_path = input('Ruta para archivos de importación [Enter para usar download_path]: ').strip()
        if not import_base_path:
            import_base_path = download_path
    
    print()
    print("Configuración:")
    print(f"  Aruba - Usuario: {username}")
    print(f"  Aruba - Ambiente: {'Producción' if is_production else 'Demo'}")
    if receiver_country:
        print(f"  Aruba - Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"  Aruba - Receiver VAT Code: {receiver_vatcode}")
    print(f"  SQL - Servidor: {server or '(connection string)'}")
    print(f"  SQL - Base de datos: {database or '(connection string)'}")
    print(f"  Ruta descarga: {download_path}")
    print(f"  Ruta importación: {import_base_path}")
    print()
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=download_path,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None
    )
    
    # Obtener ruta de red de documentos
    documents_network_path = sql_config.get('documents_network_path') or config.get('documents_network_path')
    
    # Crear importador
    if connection_string:
        importer = FPAImporter(
            connection_string=connection_string,
            documents_network_path=documents_network_path
        )
    else:
        importer = FPAImporter(
            server=server,
            database=database,
            username=sql_username,
            password=sql_password,
            documents_network_path=documents_network_path
        )
    
    # Descargar facturas nuevas
    print("="*60)
    print("PASO 1: Descargando facturas de Aruba")
    print("="*60)
    print()
    
    try:
        downloader.download_new_invoices()
    except Exception as e:
        print(f"Error descargando facturas: {e}")
        return 1
    
    # Buscar XMLs descargados para importar
    print()
    print("="*60)
    print("PASO 2: Importando XMLs a SQL Server")
    print("="*60)
    print()
    
    docs_path = Path(download_path)
    xmls_to_import = []
    
    # Buscar XMLs sin firmar en las carpetas
    for item in docs_path.iterdir():
        if item.is_dir():
            for xml_file in item.glob('*.xml'):
                # Solo XMLs sin firmar (no .p7m)
                if not xml_file.name.endswith('.p7m') and 'unsigned' not in xml_file.name.lower():
                    xmls_to_import.append(xml_file)
    
    if not xmls_to_import:
        print("No hay XMLs nuevos para importar")
        return 0
    
    print(f"Encontrados {len(xmls_to_import)} XMLs para importar")
    print()
    
    imported_count = 0
    failed_count = 0
    
    for xml_path in xmls_to_import:
        print(f"Importando: {xml_path.name}")
        try:
            if importer.import_xml(xml_path):
                imported_count += 1
                print(f"  [OK] Importado exitosamente")
                
                # Guardar documentos en BD
                invoice_folder = xml_path.parent
                importer.save_documents_for_file(xml_path.name, invoice_folder)
            else:
                failed_count += 1
                print(f"  [ERROR] Falló la importación")
        except Exception as e:
            failed_count += 1
            print(f"  [ERROR] {e}")
        print()
    
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"XMLs importados exitosamente: {imported_count}")
    print(f"XMLs con errores: {failed_count}")
    print()
    
    return 0 if failed_count == 0 else 1

if __name__ == "__main__":
    exit(main())


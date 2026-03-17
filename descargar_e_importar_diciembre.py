#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para descargar e importar todas las facturas de diciembre
Descarga desde Aruba e importa automáticamente a SQL Server
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config
from fpa_importer import FPAImporter

def main():
    print("="*60)
    print("DESCARGA E IMPORTACIÓN DE FACTURAS DE DICIEMBRE")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Configuración Aruba - Usar demo
    username = config.get('username', '')
    password = config.get('password', '')
    is_production = False  # Forzar demo
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    download_path = config.get('download_path', 'DOCS')
    
    # Configuración SQL
    sql_config = config.get('sql_server', {})
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    sql_username = sql_config.get('username', '')
    sql_password = sql_config.get('password', '')
    documents_network_path = sql_config.get('documents_network_path') or config.get('documents_network_path')
    
    print("Configuración:")
    print(f"  Aruba - Usuario: {username}")
    print(f"  Aruba - Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  SQL - Servidor: {server}")
    print(f"  SQL - Base de datos: {database}")
    print(f"  Ruta descarga: {download_path}")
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
    
    # Crear importador
    importer = FPAImporter(
        server=server,
        database=database,
        username=sql_username,
        password=sql_password,
        documents_network_path=documents_network_path
    )
    
    # PASO 1: Descargar facturas de diciembre
    print("="*60)
    print("PASO 1: Descargando facturas de diciembre de Aruba")
    print("="*60)
    print()
    
    # Buscar facturas de diciembre (2025-12-01 a 2025-12-31)
    start_date = datetime(2025, 12, 1)
    end_date = datetime(2025, 12, 31)
    
    print(f"Buscando facturas del {start_date.strftime('%Y-%m-%d')} al {end_date.strftime('%Y-%m-%d')}")
    print()
    
    downloaded_count = 0
    
    # Iterar en ventanas de 2 días (limitación de la API)
    current_date = start_date
    while current_date <= end_date:
        window_end = min(current_date + timedelta(days=1), end_date)  # Ventana de 2 días
        
        print(f"Buscando facturas del {current_date.strftime('%Y-%m-%d')} al {window_end.strftime('%Y-%m-%d')}")
        
        try:
            # Buscar facturas en este rango
            invoices = downloader.search_received_invoices(
                start_date=current_date,
                end_date=window_end,
                receiver_country=receiver_country,
                receiver_vatcode=receiver_vatcode
            )
            
            if invoices and 'content' in invoices:
                content = invoices['content']
                if content:
                    print(f"  Encontradas {len(content)} factura(s) en este rango")
                    for invoice in content:
                        invoice_id = invoice.get('id', '')
                        if invoice_id:
                            if downloader.is_invoice_downloaded(invoice_id):
                                print(f"  Saltando factura {invoice_id} (ya descargada)")
                                continue
                            
                            print(f"  Descargando factura: {invoice_id}")
                            try:
                                # Descargar detalle
                                invoice_detail = downloader.download_invoice_detail(invoice_id)
                                if invoice_detail:
                                    # Guardar archivos
                                    filename = invoice_detail.get('filename', f'invoice_{invoice_id}.xml.p7m')
                                    if downloader.save_invoice_files(invoice_detail, invoice_id, filename):
                                        downloader.save_downloaded_invoice(invoice_id)
                                        downloaded_count += 1
                                        print(f"    [OK] Descargada")
                                        
                                        # Importar inmediatamente
                                        xml_path = None
                                        invoice_dir = Path(downloader.download_path) / invoice_id
                                        for xml_file in invoice_dir.glob('*.xml'):
                                            if 'unsigned' not in xml_file.name.lower() and not xml_file.name.endswith('.p7m'):
                                                xml_path = xml_file
                                                break
                                        
                                        if xml_path:
                                            print(f"    Importando a SQL Server...")
                                            try:
                                                if importer.import_xml(xml_path):
                                                    print(f"    [OK] Importada a SQL Server")
                                                    # Guardar documentos
                                                    importer.save_documents_for_file(xml_path.name, xml_path.parent)
                                                    print(f"    [OK] Documentos guardados")
                                                else:
                                                    print(f"    [ADVERTENCIA] Ya estaba importada")
                                            except Exception as e:
                                                print(f"    [ERROR] Error importando: {e}")
                            except Exception as e:
                                print(f"    [ERROR] Error descargando: {e}")
                else:
                    print(f"  No hay facturas en este rango")
        except Exception as e:
            print(f"  [ERROR] Error buscando facturas: {e}")
        
        # Avanzar a la siguiente ventana
        current_date = window_end + timedelta(days=1)
        print()
    
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Facturas descargadas: {downloaded_count}")
    print()
    
    # PASO 2: Importar cualquier XML que quede sin importar
    print("="*60)
    print("PASO 2: Verificando XMLs pendientes de importar")
    print("="*60)
    print()
    
    docs_path = Path(download_path)
    xmls_to_import = []
    
    for item in docs_path.iterdir():
        if item.is_dir():
            for xml_file in item.glob('*.xml'):
                if 'unsigned' not in xml_file.name.lower() and not xml_file.name.endswith('.p7m'):
                    xmls_to_import.append(xml_file)
    
    if xmls_to_import:
        print(f"Encontrados {len(xmls_to_import)} XMLs para verificar")
        print()
        
        imported_count = 0
        skipped_count = 0
        
        for xml_path in xmls_to_import:
            print(f"Verificando: {xml_path.name}")
            try:
                if importer.import_xml(xml_path):
                    imported_count += 1
                    print(f"  [OK] Importado")
                    # Guardar documentos
                    importer.save_documents_for_file(xml_path.name, xml_path.parent)
                    print(f"  [OK] Documentos guardados")
                else:
                    skipped_count += 1
                    print(f"  [SALTADO] Ya importado")
            except Exception as e:
                print(f"  [ERROR] {e}")
            print()
        
        print(f"Importados: {imported_count}, Saltados: {skipped_count}")
    else:
        print("No hay XMLs pendientes")
    
    return 0

if __name__ == "__main__":
    exit(main())


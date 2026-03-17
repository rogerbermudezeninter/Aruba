#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para descargar e importar todas las facturas de 2025 de producción
Descarga desde Aruba Producción e importa automáticamente a SQL Server
"""

import json
import base64
from datetime import datetime, timedelta
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config
from fpa_importer import FPAImporter

def save_invoice_files_no_zip(downloader, invoice_data: dict, invoice_id: str, base_filename: str):
    """Guarda los archivos de una factura SIN ZIP, en carpeta con nombre del XML"""
    try:
        # Crear directorio con el nombre del XML (sin extensión)
        xml_name = base_filename.replace('.xml.p7m', '').replace('.xml', '').replace('.p7m', '')
        invoice_dir = downloader.download_path / xml_name
        invoice_dir.mkdir(parents=True, exist_ok=True)
        
        # Guardar archivo firmado si está disponible
        if 'file' in invoice_data and invoice_data['file']:
            file_data = base64.b64decode(invoice_data['file'])
            signed_file = invoice_dir / base_filename
            with open(signed_file, 'wb') as f:
                f.write(file_data)
            downloader.logger.info(f"Archivo firmado guardado: {signed_file.name}")
        
        # Guardar archivo sin firmar si está disponible
        if 'unsignedFile' in invoice_data and invoice_data['unsignedFile']:
            unsigned_data = base64.b64decode(invoice_data['unsignedFile'])
            # Si el filename original tiene .p7m, guardar como .xml
            # Si no tiene .p7m, guardar el firmado con .p7m y el sin firmar como .xml
            if base_filename.endswith('.p7m') or base_filename.endswith('.xml.p7m'):
                unsigned_file = invoice_dir / base_filename.replace('.xml.p7m', '.xml').replace('.p7m', '.xml')
            else:
                # Si el filename original no tiene .p7m, guardar el firmado con .p7m
                if 'file' in invoice_data and invoice_data['file']:
                    # Ya se guardó el firmado, ahora guardar el sin firmar
                    unsigned_file = invoice_dir / base_filename
                else:
                    unsigned_file = invoice_dir / base_filename
            
            with open(unsigned_file, 'wb') as f:
                f.write(unsigned_data)
            downloader.logger.info(f"Archivo sin firmar guardado: {unsigned_file.name}")
            
            # Extraer y guardar attachments/allegati del XML
            attachments = downloader._extract_attachments_from_xml(invoice_data['unsignedFile'])
            for att_name, att_data in attachments:
                # Excluir archivos .zip
                if att_name.lower().endswith('.zip'):
                    downloader.logger.info(f"Attachment .zip excluido: {att_name}")
                    continue
                att_file = invoice_dir / att_name
                with open(att_file, 'wb') as f:
                    f.write(att_data)
                downloader.logger.info(f"Attachment guardado: {att_name}")
        
        # Guardar archivo PDF si está disponible
        if 'pdfFile' in invoice_data and invoice_data['pdfFile']:
            pdf_data = base64.b64decode(invoice_data['pdfFile'])
            pdf_file = invoice_dir / base_filename.replace('.xml.p7m', '.pdf').replace('.xml', '.pdf').replace('.p7m', '.pdf')
            with open(pdf_file, 'wb') as f:
                f.write(pdf_data)
            downloader.logger.info(f"Archivo PDF guardado: {pdf_file.name}")
        
        return True, invoice_dir
        
    except Exception as e:
        downloader.logger.error(f"Error al guardar archivos de factura: {e}")
        return False, None

def main():
    print("="*60)
    print("DESCARGA E IMPORTACIÓN DE FACTURAS DE 2025 (PRODUCCIÓN)")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Credenciales de producción
    username = config.get('username', '')
    password = config.get('password', '')
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', 'IT')
    receiver_vatcode = config.get('receiver_vatcode', '01880020126')
    
    if not username or not password:
        print("[ERROR] Se requiere usuario y contraseña en config.json")
        return 1
    
    # Configuración SQL
    sql_config = config.get('sql_server', {})
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    sql_username = sql_config.get('username', '')
    sql_password = sql_config.get('password', '')
    documents_network_path = sql_config.get('documents_network_path') or config.get('documents_network_path')
    
    print("Configuración:")
    print(f"  Aruba - Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Aruba - Usuario: {username}")
    print(f"  SQL - Servidor: {server}")
    print(f"  SQL - Base de datos: {database}")
    print()
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode
    )
    
    # Crear importador
    importer = FPAImporter(
        server=server,
        database=database,
        username=sql_username,
        password=sql_password,
        documents_network_path=documents_network_path
    )
    
    # Buscar facturas de 2025 (todo el año)
    print("="*60)
    print("PASO 1: Descargando facturas de 2025")
    print("="*60)
    print()
    
    total_facturas_encontradas = 0
    facturas_descargadas = 0
    facturas_importadas = 0
    
    # 2025: del 1 de enero al 31 de diciembre
    start_2025 = datetime(2025, 1, 1, 0, 0, 0)
    end_2025 = datetime(2025, 12, 31, 23, 59, 59)
    
    # Buscar en ventanas de 2 días (límite de la API de Aruba)
    current_start = start_2025
    ventana_num = 1
    total_ventanas = ((end_2025 - start_2025).days // 2) + 1
    
    while current_start <= end_2025:
        current_end = min(current_start + timedelta(days=2) - timedelta(seconds=1), end_2025)
        
        print(f"Ventana {ventana_num}/{total_ventanas}: {current_start.strftime('%Y-%m-%d')} hasta {current_end.strftime('%Y-%m-%d')}", end=" ... ")
        
        # Buscar facturas
        result = downloader.search_received_invoices(
            start_date=current_start,
            end_date=current_end,
            page=1,
            size=100,
            receiver_country=receiver_country,
            receiver_vatcode=receiver_vatcode
        )
        
        if result:
            total_elements = result.get('totalElements', 0)
            total_pages = result.get('totalPages', 1)
            content = result.get('content', [])
            
            if total_elements > 0:
                print(f"[OK] {total_elements} factura(s) encontrada(s)")
                total_facturas_encontradas += total_elements
                
                # Procesar todas las páginas
                page = 1
                while page <= total_pages:
                    if page > 1:
                        result = downloader.search_received_invoices(
                            start_date=current_start,
                            end_date=current_end,
                            page=page,
                            size=100,
                            receiver_country=receiver_country,
                            receiver_vatcode=receiver_vatcode
                        )
                        if result:
                            content = result.get('content', [])
                        else:
                            break
                    
                    # Procesar cada factura
                    for invoice_item in content:
                        invoice_id = invoice_item.get('id')
                        filename = invoice_item.get('filename', f'invoice_{invoice_id}.xml')
                        
                        if not invoice_id:
                            continue
                        
                        # Verificar si ya está descargada
                        was_downloaded = downloader._is_invoice_downloaded(invoice_id)
                        if was_downloaded:
                            print(f"  - {filename} (ID: {invoice_id[:12]}...) ya descargada, omitiendo...")
                            continue
                        
                        print(f"  - Descargando {filename} (ID: {invoice_id[:12]}...)")
                        
                        # Descargar detalle completo
                        invoice_detail = downloader.download_invoice_detail(invoice_id)
                        
                        if invoice_detail:
                            # Guardar archivos (sin ZIP)
                            success, invoice_dir = save_invoice_files_no_zip(
                                downloader, invoice_detail, invoice_id, filename
                            )
                            
                            if success:
                                downloader._save_downloaded_invoice(invoice_id)
                                facturas_descargadas += 1
                                
                                # Importar inmediatamente
                                xml_path = None
                                if invoice_dir and invoice_dir.exists():
                                    # Buscar XML sin firmar primero
                                    for xml_file in invoice_dir.glob('*.xml'):
                                        if 'unsigned' not in xml_file.name.lower() and not xml_file.name.endswith('.p7m'):
                                            xml_path = xml_file
                                            break
                                    # Si no hay XML sin firmar, buscar .p7m
                                    if not xml_path:
                                        for xml_file in invoice_dir.glob('*.p7m'):
                                            xml_path = xml_file
                                            break
                                
                                if xml_path:
                                    print(f"    Importando a SQL Server...")
                                    try:
                                        if importer.import_xml(xml_path):
                                            print(f"    [OK] Importada a SQL Server")
                                            # Guardar documentos
                                            importer.save_documents_for_file(xml_path.name, xml_path.parent)
                                            print(f"    [OK] Documentos guardados en red")
                                            facturas_importadas += 1
                                        else:
                                            print(f"    [ADVERTENCIA] Ya estaba importada o sin cambios")
                                    except Exception as e:
                                        print(f"    [ERROR] Error importando: {e}")
                            else:
                                print(f"    [ERROR] Error al guardar archivos")
                        else:
                            print(f"    [ERROR] No se pudo obtener el detalle")
                    
                    page += 1
            else:
                print("0 facturas")
        else:
            print("[ERROR] Error en la busqueda")
        
        # Siguiente ventana
        current_start = current_end + timedelta(seconds=1)
        ventana_num += 1
        
        # Pausa pequeña para no saturar la API
        import time
        time.sleep(0.5)
    
    print()
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Total de facturas encontradas en 2025: {total_facturas_encontradas}")
    print(f"Facturas descargadas: {facturas_descargadas}")
    print(f"Facturas importadas a SQL Server: {facturas_importadas}")
    print()
    
    return 0

if __name__ == "__main__":
    exit(main())


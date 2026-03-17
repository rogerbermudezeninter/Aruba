#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para descargar todas las facturas de diciembre del demo
Estructura: carpeta con nombre del XML, dentro los documentos (sin ZIP)
"""

import json
import base64
from datetime import datetime, timedelta
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config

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
            unsigned_file = invoice_dir / base_filename.replace('.xml.p7m', '.xml').replace('.p7m', '.xml')
            with open(unsigned_file, 'wb') as f:
                f.write(unsigned_data)
            downloader.logger.info(f"Archivo sin firmar guardado: {unsigned_file.name}")
            
            # Extraer y guardar attachments/allegati del XML
            attachments = downloader._extract_attachments_from_xml(invoice_data['unsignedFile'])
            for att_name, att_data in attachments:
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
    print("DESCARGA DE FACTURAS DE DICIEMBRE (DEMO)")
    print("Estructura: Carpeta con nombre XML, documentos dentro (sin ZIP)")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Forzar demo temporalmente
    username = "PREMIUM800000003111"
    password = "Fatturaelet26!"
    is_production = False
    receiver_country = "IT"
    receiver_vatcode = "01880020126"
    
    print(f"Ambiente: Demo")
    print(f"Usuario: {username}")
    print(f"Receiver Country: {receiver_country}")
    print(f"Receiver VAT Code: {receiver_vatcode}")
    print()
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None
    )
    
    # Buscar facturas de diciembre 2025
    print("Buscando facturas de diciembre 2025...")
    print("(Buscando en ventanas de 2 días debido a limitación de la API)")
    print()
    
    total_facturas_encontradas = 0
    facturas_descargadas = 0
    facturas_ya_descargadas = 0
    
    # Diciembre 2025: del 1 al 31
    start_december = datetime(2025, 12, 1, 0, 0, 0)
    end_december = datetime(2025, 12, 31, 23, 59, 59)
    
    # Buscar en ventanas de 2 días
    current_start = start_december
    ventana_num = 1
    
    while current_start <= end_december:
        current_end = min(current_start + timedelta(days=2) - timedelta(seconds=1), end_december)
        
        print(f"Ventana {ventana_num}: {current_start.strftime('%Y-%m-%d')} hasta {current_end.strftime('%Y-%m-%d')}", end=" ... ")
        
        # Buscar facturas
        result = downloader.search_received_invoices(
            current_start, current_end, page=1, size=100,
            receiver_country=receiver_country if receiver_country else None,
            receiver_vatcode=receiver_vatcode if receiver_vatcode else None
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
                            current_start, current_end, page=page, size=100,
                            receiver_country=receiver_country if receiver_country else None,
                            receiver_vatcode=receiver_vatcode if receiver_vatcode else None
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
                        
                        # Verificar si ya fue descargada
                        if downloader._is_invoice_downloaded(invoice_id):
                            facturas_ya_descargadas += 1
                            print(f"  - {filename} (ID: {invoice_id[:12]}...) ya descargada")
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
                                
                                # Mostrar archivos descargados
                                if invoice_dir and invoice_dir.exists():
                                    archivos = list(invoice_dir.glob('*'))
                                    print(f"    [OK] {len(archivos)} archivo(s) guardado(s) en: {invoice_dir.name}/")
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
    
    print()
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Total de facturas encontradas: {total_facturas_encontradas}")
    print(f"Facturas nuevas descargadas: {facturas_descargadas}")
    print(f"Facturas ya descargadas: {facturas_ya_descargadas}")
    print()
    print(f"Archivos guardados en: {downloader.download_path}")
    print()
    
    if facturas_descargadas > 0:
        print("Estructura de carpetas:")
        print("  DOCS/")
        print("    [nombre_xml]/")
        print("      [nombre].xml.p7m  (firmado)")
        print("      [nombre].xml      (sin firmar)")
        print("      [nombre].pdf       (si está disponible)")
        print()
    
    return 0

if __name__ == "__main__":
    exit(main())


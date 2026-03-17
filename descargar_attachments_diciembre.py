#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para descargar attachments de todas las facturas de diciembre ya descargadas
"""

import json
import base64
from datetime import datetime, timedelta
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("DESCARGA DE ATTACHMENTS DE FACTURAS DE DICIEMBRE")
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
    print()
    
    total_attachments_descargados = 0
    facturas_con_attachments = 0
    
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
                        
                        # Obtener nombre de carpeta (sin extensión)
                        xml_name = filename.replace('.xml.p7m', '').replace('.xml', '').replace('.p7m', '')
                        invoice_dir = downloader.download_path / xml_name
                        
                        # Verificar si la carpeta existe (factura ya descargada)
                        if not invoice_dir.exists():
                            continue
                        
                        print(f"  - Procesando {filename} (ID: {invoice_id[:12]}...)")
                        
                        # Descargar detalle completo
                        invoice_detail = downloader.download_invoice_detail(invoice_id)
                        
                        if invoice_detail and 'unsignedFile' in invoice_detail:
                            # Extraer attachments
                            attachments = downloader._extract_attachments_from_xml(invoice_detail['unsignedFile'])
                            
                            if attachments:
                                facturas_con_attachments += 1
                                print(f"    [OK] {len(attachments)} attachment(s) encontrado(s)")
                                
                                # Guardar cada attachment
                                for att_name, att_data in attachments:
                                    att_file = invoice_dir / att_name
                                    
                                    # Verificar si ya existe
                                    if att_file.exists():
                                        print(f"      - {att_name} ya existe, omitiendo")
                                    else:
                                        with open(att_file, 'wb') as f:
                                            f.write(att_data)
                                        total_attachments_descargados += 1
                                        print(f"      - [OK] {att_name} descargado ({len(att_data):,} bytes)")
                            else:
                                print(f"    [INFO] No hay attachments")
                    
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
    print(f"Facturas con attachments encontradas: {facturas_con_attachments}")
    print(f"Attachments nuevos descargados: {total_attachments_descargados}")
    print()
    print(f"Archivos guardados en: {downloader.download_path}")
    print()
    
    return 0

if __name__ == "__main__":
    exit(main())



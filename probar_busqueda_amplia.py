#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para buscar facturas en un rango amplio de fechas
"""

import json
from datetime import datetime, timedelta
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("BUSQUEDA AMPLIA DE FACTURAS EN DEMO")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    username = config.get('username', '')
    password = config.get('password', '')
    is_production = config.get('is_production', False)
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    
    if not username or not password:
        print("Error: Se requiere usuario y contraseña en config.json")
        return 1
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None
    )
    
    # Buscar en diferentes rangos de fechas
    rangos_fechas = [
        ("Ultimos 7 dias", 7),
        ("Ultimos 30 dias", 30),
        ("Ultimos 90 dias", 90),
        ("Ultimos 180 dias", 180),
        ("Ultimos 365 dias", 365),
    ]
    
    print(f"Ambiente: {'Produccion' if is_production else 'Demo'}")
    print(f"Usuario: {username}")
    if receiver_country:
        print(f"Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"Receiver VAT Code: {receiver_vatcode}")
    print()
    
    for nombre_rango, dias in rangos_fechas:
        print(f"\n{'='*60}")
        print(f"Buscando facturas: {nombre_rango}")
        print(f"{'='*60}")
        
        end_date = datetime.now().replace(hour=23, minute=59, second=59)
        start_date = (end_date - timedelta(days=dias)).replace(hour=0, minute=0, second=0)
        
        # Buscar facturas
        result = downloader.search_received_invoices(
            start_date, end_date, page=1, size=100,
            receiver_country=receiver_country if receiver_country else None,
            receiver_vatcode=receiver_vatcode if receiver_vatcode else None
        )
        
        if result:
            total_elements = result.get('totalElements', 0)
            total_pages = result.get('totalPages', 0)
            content = result.get('content', [])
            
            print(f"Total de facturas encontradas: {total_elements}")
            print(f"Total de paginas: {total_pages}")
            
            if content:
                print(f"\nPrimeras {min(5, len(content))} facturas encontradas:")
                for i, invoice in enumerate(content[:5], 1):
                    invoice_id = invoice.get('id', 'N/A')
                    filename = invoice.get('filename', 'N/A')
                    date = invoice.get('creationDate', 'N/A')
                    print(f"  {i}. ID: {invoice_id}")
                    print(f"     Archivo: {filename}")
                    print(f"     Fecha: {date}")
                    print()
                
                # Si hay facturas, intentar descargar la primera
                if content:
                    primera_factura = content[0]
                    invoice_id = primera_factura.get('id')
                    if invoice_id:
                        print(f"\n{'='*60}")
                        print(f"Intentando descargar factura ID: {invoice_id}")
                        print(f"{'='*60}")
                        
                        invoice_detail = downloader.download_invoice_detail(invoice_id)
                        if invoice_detail:
                            print("[OK] Detalle de factura obtenido")
                            
                            # Intentar guardar
                            if downloader.save_invoice_files(invoice_detail, invoice_id):
                                print(f"[OK] Factura {invoice_id} descargada exitosamente")
                                downloader._save_downloaded_invoice(invoice_id)
                                print(f"\nArchivos guardados en: {downloader.download_path / invoice_id}")
                                return 0
                            else:
                                print("[ERROR] Error al guardar archivos")
                        else:
                            print("[ERROR] No se pudo obtener el detalle de la factura")
                
                break  # Si encontramos facturas, no necesitamos buscar en más rangos
            else:
                print("No hay facturas en este rango")
        else:
            print("[ERROR] No se pudo realizar la busqueda")
    
    print("\n" + "="*60)
    print("No se encontraron facturas en ningun rango de fechas")
    print("="*60)
    return 0

if __name__ == "__main__":
    exit(main())



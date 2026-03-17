#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para buscar facturas en ventanas de 2 días (límite de la API)
"""

import json
from datetime import datetime, timedelta
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("BUSQUEDA DE FACTURAS EN VENTANAS DE 2 DIAS")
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
    
    print(f"Ambiente: {'Produccion' if is_production else 'Demo'}")
    print(f"Usuario: {username}")
    if receiver_country:
        print(f"Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"Receiver VAT Code: {receiver_vatcode}")
    print()
    
    # Buscar en ventanas de 2 días hacia atrás
    total_facturas_encontradas = 0
    facturas_para_descargar = []
    dias_a_buscar = 30  # Buscar en los últimos 30 días, en ventanas de 2 días
    
    print(f"Buscando facturas en los ultimos {dias_a_buscar} dias (ventanas de 2 dias)...")
    print()
    
    end_date = datetime.now().replace(hour=23, minute=59, second=59)
    
    for i in range(0, dias_a_buscar, 2):  # Avanzar de 2 en 2 días
        start_date = (end_date - timedelta(days=i+2)).replace(hour=0, minute=0, second=0)
        ventana_end = (end_date - timedelta(days=i)).replace(hour=23, minute=59, second=59)
        
        print(f"Ventana {i//2 + 1}: {start_date.strftime('%Y-%m-%d')} hasta {ventana_end.strftime('%Y-%m-%d')}", end=" ... ")
        
        # Buscar facturas
        result = downloader.search_received_invoices(
            start_date, ventana_end, page=1, size=100,
            receiver_country=receiver_country if receiver_country else None,
            receiver_vatcode=receiver_vatcode if receiver_vatcode else None
        )
        
        if result:
            total_elements = result.get('totalElements', 0)
            content = result.get('content', [])
            
            if total_elements > 0:
                print(f"[OK] {total_elements} factura(s) encontrada(s)")
                total_facturas_encontradas += total_elements
                
                # Agregar facturas a la lista
                for invoice in content:
                    invoice_id = invoice.get('id')
                    if invoice_id and not downloader._is_invoice_downloaded(invoice_id):
                        facturas_para_descargar.append({
                            'id': invoice_id,
                            'filename': invoice.get('filename', 'N/A'),
                            'date': invoice.get('creationDate', 'N/A')
                        })
            else:
                print("0 facturas")
        else:
            print("[ERROR] Error en la busqueda")
    
    print()
    print("="*60)
    print(f"RESUMEN")
    print("="*60)
    print(f"Total de facturas encontradas: {total_facturas_encontradas}")
    print(f"Facturas nuevas para descargar: {len(facturas_para_descargar)}")
    print()
    
    if facturas_para_descargar:
        print("Facturas encontradas:")
        for i, factura in enumerate(facturas_para_descargar[:10], 1):  # Mostrar máximo 10
            print(f"  {i}. ID: {factura['id']}")
            print(f"     Archivo: {factura['filename']}")
            print(f"     Fecha: {factura['date']}")
            print()
        
        if len(facturas_para_descargar) > 10:
            print(f"  ... y {len(facturas_para_descargar) - 10} mas")
            print()
        
        # Intentar descargar la primera factura nueva
        primera = facturas_para_descargar[0]
        print("="*60)
        print(f"Intentando descargar factura ID: {primera['id']}")
        print("="*60)
        
        invoice_detail = downloader.download_invoice_detail(primera['id'])
        if invoice_detail:
            print("[OK] Detalle de factura obtenido")
            
            # Intentar guardar
            if downloader.save_invoice_files(invoice_detail, primera['id']):
                print(f"[OK] Factura {primera['id']} descargada exitosamente")
                downloader._save_downloaded_invoice(primera['id'])
                print(f"\nArchivos guardados en: {downloader.download_path / primera['id']}")
                
                # Verificar que los archivos se crearon
                import os
                factura_dir = downloader.download_path / primera['id']
                if factura_dir.exists():
                    archivos = list(factura_dir.glob('*'))
                    print(f"\nArchivos descargados ({len(archivos)}):")
                    for archivo in archivos:
                        tamaño = archivo.stat().st_size
                        print(f"  - {archivo.name} ({tamaño:,} bytes)")
                
                return 0
            else:
                print("[ERROR] Error al guardar archivos")
        else:
            print("[ERROR] No se pudo obtener el detalle de la factura")
    else:
        print("No hay facturas nuevas para descargar")
        if total_facturas_encontradas > 0:
            print("(Todas las facturas encontradas ya fueron descargadas anteriormente)")
    
    return 0

if __name__ == "__main__":
    exit(main())



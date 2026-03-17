#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar la descarga de adjuntos/allegati
"""

import json
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("PRUEBA DE ADJUNTOS/ALLEGATI")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Usar demo
    username = "PREMIUM800000003111"
    password = "Fatturaelet26!"
    is_production = False
    receiver_country = "IT"
    receiver_vatcode = "01880020126"
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None
    )
    
    # Factura que tiene adjuntos según el usuario
    filename = "IT01610670356Y2025_AFFHT"
    
    # Primero buscar el ID de la factura
    from datetime import datetime, timedelta
    start_date = datetime(2025, 12, 16, 0, 0, 0)
    end_date = datetime(2025, 12, 16, 23, 59, 59)
    
    print(f"Buscando factura: {filename}")
    result = downloader.search_received_invoices(
        start_date, end_date, page=1, size=100,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode
    )
    
    invoice_id = None
    if result:
        content = result.get('content', [])
        for invoice in content:
            if invoice.get('filename', '').startswith(filename):
                invoice_id = invoice.get('id')
                print(f"ID encontrado: {invoice_id}")
                break
    
    if not invoice_id:
        print("No se encontró la factura")
        return 1
    
    # Descargar detalle completo
    print(f"\nDescargando detalle de factura ID: {invoice_id}")
    invoice_detail = downloader.download_invoice_detail(invoice_id)
    
    if invoice_detail:
        print("\nCampos disponibles en el detalle:")
        print(json.dumps(list(invoice_detail.keys()), indent=2))
        
        print("\nDetalle completo (primeros 2000 caracteres):")
        detail_str = json.dumps(invoice_detail, indent=2, ensure_ascii=False)
        print(detail_str[:2000])
        
        # Buscar campos relacionados con attachments
        print("\n\nBuscando campos relacionados con attachments/allegati:")
        for key in invoice_detail.keys():
            if 'attach' in key.lower() or 'allegat' in key.lower() or 'attachment' in key.lower():
                print(f"  - {key}: {type(invoice_detail[key])}")
        
        # Verificar si hay arrays o objetos anidados
        print("\nEstructura de campos complejos:")
        for key, value in invoice_detail.items():
            if isinstance(value, (dict, list)):
                print(f"  - {key}: {type(value).__name__}")
                if isinstance(value, dict) and len(value) > 0:
                    print(f"      Subcampos: {list(value.keys())[:5]}")
                elif isinstance(value, list) and len(value) > 0:
                    print(f"      Elementos: {len(value)}")
                    if len(value) > 0 and isinstance(value[0], dict):
                        print(f"      Primer elemento keys: {list(value[0].keys())[:5]}")
    else:
        print("No se pudo obtener el detalle")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())



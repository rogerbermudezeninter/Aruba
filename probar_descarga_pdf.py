#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar la descarga de PDFs
"""

from aruba_downloader import ArubaInvoiceDownloader, load_config
from pathlib import Path

def main():
    print("="*60)
    print("PRUEBA DE DESCARGA DE PDF")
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
    
    # Usar la factura que ya descargamos antes
    invoice_id = "69418c6b3c3e75983ffa0562"
    
    print(f"Descargando detalle de factura ID: {invoice_id}")
    print("(Incluyendo PDF si está disponible)")
    print()
    
    # Descargar detalle con PDF
    invoice_detail = downloader.download_invoice_detail(invoice_id)
    
    if invoice_detail:
        print("[OK] Detalle de factura obtenido")
        
        # Verificar si hay PDF disponible
        if 'pdfFile' in invoice_detail and invoice_detail['pdfFile']:
            print("[OK] PDF disponible en la respuesta")
            
            # Guardar archivos (incluyendo PDF)
            if downloader.save_invoice_files(invoice_detail, invoice_id):
                print("[OK] Archivos guardados exitosamente")
                
                # Verificar archivos descargados
                invoice_dir = downloader.download_path / invoice_id
                if invoice_dir.exists():
                    archivos = list(invoice_dir.glob('*'))
                    print(f"\nArchivos en la carpeta ({len(archivos)}):")
                    for archivo in sorted(archivos):
                        tamaño = archivo.stat().st_size
                        tipo = "PDF" if archivo.suffix == '.pdf' else "ZIP" if archivo.suffix == '.zip' else "XML"
                        print(f"  - {archivo.name} ({tamaño:,} bytes) [{tipo}]")
                    
                    # Verificar si hay PDF
                    pdfs = list(invoice_dir.glob('*.pdf'))
                    if pdfs:
                        print(f"\n[OK] PDF descargado exitosamente: {pdfs[0].name}")
                    else:
                        print("\n[ADVERTENCIA] No se encontró archivo PDF en la carpeta")
                else:
                    print("[ERROR] No se encontró la carpeta de la factura")
            else:
                print("[ERROR] Error al guardar archivos")
        else:
            print("[INFO] No hay PDF disponible para esta factura")
            print("       (El campo 'pdfFile' no está presente en la respuesta)")
            
            # Verificar si hay información sobre disponibilidad de PDF
            if 'pddAvailable' in invoice_detail:
                print(f"       pddAvailable: {invoice_detail['pddAvailable']}")
    else:
        print("[ERROR] No se pudo obtener el detalle de la factura")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())



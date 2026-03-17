#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba que usa la carpeta DOCS para descargar
"""

import sys
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader

def main():
    """Prueba la descarga en la carpeta DOCS"""
    print("=== Prueba de Descarga en carpeta DOCS ===")
    print()
    
    if len(sys.argv) < 3:
        print("Uso: python test_with_docs.py <username> <password> [production|demo]")
        print()
        print("Ejemplo:")
        print("  python test_with_docs.py mi_usuario mi_password production")
        return 1
    
    username = sys.argv[1]
    password = sys.argv[2]
    is_production = True
    
    if len(sys.argv) > 3:
        is_production = sys.argv[3].lower() == 'production'
    
    # Usar carpeta DOCS en el directorio actual
    download_path = Path.cwd() / "DOCS"
    
    print(f"Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"Ruta de descarga: {download_path}")
    print()
    
    try:
        # Crear descargador
        downloader = ArubaInvoiceDownloader(
            username=username,
            password=password,
            download_path=str(download_path),
            is_production=is_production
        )
        
        # Ejecutar descarga
        if downloader.download_new_invoices():
            print()
            print("✓ Descarga completada exitosamente")
            print(f"Facturas guardadas en: {download_path}")
            return 0
        else:
            print()
            print("✗ La descarga tuvo errores. Revisa el log ArubaDownloader.log")
            return 1
            
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())




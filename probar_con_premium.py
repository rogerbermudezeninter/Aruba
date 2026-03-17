#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar con parámetros Premium
"""

from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader
import getpass

def main():
    print("=" * 50)
    print("  PRUEBA DE DESCARGA CON CUENTA PREMIUM")
    print("=" * 50)
    print()
    
    username = "PREMIUM800000003111"
    password = "Fatturaelet26!"
    is_production = False  # DEMO
    
    # Para cuentas Premium, necesitamos estos parámetros
    # Puedes obtenerlos de tu cuenta Aruba o probar con valores comunes
    print("Para cuentas Premium se requieren parámetros adicionales:")
    receiver_country = input("Código país receptor (ej: IT) [Enter para omitir]: ").strip() or None
    receiver_vatcode = input("Partita IVA receptor [Enter para omitir]: ").strip() or None
    
    download_path = Path.cwd() / "DOCS"
    
    print()
    print("Configuración:")
    print(f"  Usuario: {username}")
    print(f"  Ambiente: Demo")
    print(f"  Receiver Country: {receiver_country or 'No especificado'}")
    print(f"  Receiver VAT Code: {receiver_vatcode or 'No especificado'}")
    print(f"  Ruta de descarga: {download_path}")
    print()
    
    try:
        # Crear descargador
        downloader = ArubaInvoiceDownloader(
            username=username,
            password=password,
            download_path=str(download_path),
            is_production=is_production,
            receiver_country=receiver_country,
            receiver_vatcode=receiver_vatcode
        )
        
        # Ejecutar descarga
        print("Iniciando descarga...")
        print("-" * 50)
        
        if downloader.download_new_invoices():
            print("-" * 50)
            print()
            print("✓ DESCARGA COMPLETADA EXITOSAMENTE")
            print(f"Facturas guardadas en: {download_path}")
            return 0
        else:
            print("-" * 50)
            print()
            print("✗ LA DESCARGA TUVO ERRORES")
            print("Revisa el archivo ArubaDownloader.log para más detalles")
            return 1
            
    except Exception as e:
        print(f"✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())




#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script interactivo para probar la descarga de facturas
"""

import getpass
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader

def main():
    print("=" * 50)
    print("  PRUEBA DE DESCARGA DE FACTURAS ARUBA")
    print("=" * 50)
    print()
    
    # Pedir credenciales
    username = input("Usuario Aruba: ").strip()
    if not username:
        print("Error: Se requiere usuario")
        return 1
    
    password = getpass.getpass("Contraseña Aruba: ").strip()
    if not password:
        print("Error: Se requiere contraseña")
        return 1
    
    # Preguntar ambiente
    print()
    ambiente = input("Ambiente [P]roducción o [D]emo? (P/d): ").strip().upper()
    is_production = ambiente != 'D'
    
    # Ruta de descarga
    download_path = Path.cwd() / "DOCS"
    
    print()
    print("Configuración:")
    print(f"  Usuario: {username}")
    print(f"  Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Ruta de descarga: {download_path}")
    print()
    
    input("Presiona Enter para comenzar la descarga...")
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
        print("Iniciando descarga...")
        print("-" * 50)
        
        if downloader.download_new_invoices():
            print("-" * 50)
            print()
            print("✓ DESCARGA COMPLETADA EXITOSAMENTE")
            print(f"Facturas guardadas en: {download_path}")
            print()
            
            # Mostrar qué se descargó
            if download_path.exists():
                folders = [d for d in download_path.iterdir() if d.is_dir()]
                if folders:
                    print(f"Facturas descargadas: {len(folders)}")
                    print("\nCarpetas creadas:")
                    for folder in folders[:10]:  # Mostrar solo las primeras 10
                        print(f"  - {folder.name}")
                    if len(folders) > 10:
                        print(f"  ... y {len(folders) - 10} más")
                else:
                    print("No se encontraron nuevas facturas para descargar")
            
            return 0
        else:
            print("-" * 50)
            print()
            print("✗ LA DESCARGA TUVO ERRORES")
            print("Revisa el archivo ArubaDownloader.log para más detalles")
            return 1
            
    except KeyboardInterrupt:
        print()
        print("\nOperación cancelada por el usuario")
        return 1
    except Exception as e:
        print()
        print(f"✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())




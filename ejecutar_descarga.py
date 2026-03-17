#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para ejecutar la descarga con las credenciales proporcionadas
"""

from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("=" * 60)
    print("  DESCARGA DE FACTURAS ARUBA")
    print("=" * 60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Credenciales
    username = config.get('username', '') or "PREMIUM800000003111"
    password = config.get('password', '') or "Fatturaelet26!"
    # IMPORTANTE: True = PRODUCCIÓN, False = DEMO
    is_production = config.get('is_production', True)  # Cambiado a True para PRODUCCIÓN
    
    # Para cuentas Premium, necesitamos estos parámetros
    receiver_country = config.get('receiver_country') or None
    receiver_vatcode = config.get('receiver_vatcode') or None
    
    # Configurar email si está habilitado
    email_config = None
    if config.get('email', {}).get('enabled', False):
        email_config = config['email']
    
    download_path = Path.cwd() / "DOCS"
    
    print("Configuración:")
    print(f"  Usuario: {username}")
    print(f"  Ambiente: {'PRODUCCIÓN' if is_production else 'DEMO'}")
    print(f"  Ruta de descarga: {download_path}")
    if receiver_country:
        print(f"  Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"  Receiver VAT Code: {receiver_vatcode}")
    print()
    
    try:
        # Crear descargador
        downloader = ArubaInvoiceDownloader(
            username=username,
            password=password,
            download_path=str(download_path),
            is_production=is_production,
            receiver_country=receiver_country,
            receiver_vatcode=receiver_vatcode,
            email_config=email_config
        )
        
        # Intentar obtener información del usuario para cuentas Premium
        print("Obteniendo información de la cuenta...")
        multicedenti = downloader.get_multicedenti()
        if multicedenti and len(multicedenti) > 0:
            # Usar el primer cedente/prestatore
            first_cedente = multicedenti[0] if isinstance(multicedenti, list) else multicedenti
            if isinstance(first_cedente, dict):
                # Buscar receiver info en el cedente
                if 'receiver' in first_cedente:
                    receiver = first_cedente['receiver']
                    receiver_country = receiver.get('countryCode') or receiver_country
                    receiver_vatcode = receiver.get('vatCode') or receiver_vatcode
                # O también puede estar en el nivel superior
                if not receiver_country:
                    receiver_country = first_cedente.get('countryCode')
                if not receiver_vatcode:
                    receiver_vatcode = first_cedente.get('vatCode')
                
                if receiver_country or receiver_vatcode:
                    print(f"  Encontrado: Country={receiver_country}, VAT={receiver_vatcode}")
                    downloader.receiver_country = receiver_country
                    downloader.receiver_vatcode = receiver_vatcode
        
        # Si aún no tenemos los parámetros, intentar con "IT" como default
        if not downloader.receiver_country:
            print("  Usando 'IT' como código país por defecto")
            downloader.receiver_country = "IT"
        
        print()
        
        # Ejecutar descarga
        print("Iniciando descarga...")
        print("-" * 60)
        print()
        
        if downloader.download_new_invoices():
            print()
            print("-" * 60)
            print("[OK] DESCARGA COMPLETADA EXITOSAMENTE")
            print(f"Facturas guardadas en: {download_path}")
            print()
            
            # Mostrar qué se descargó
            if download_path.exists():
                folders = [d for d in download_path.iterdir() if d.is_dir()]
                if folders:
                    print(f"Facturas descargadas: {len(folders)}")
                    print("\nCarpetas creadas:")
                    for folder in sorted(folders)[:20]:  # Mostrar hasta 20
                        files = list(folder.iterdir())
                        print(f"  - {folder.name} ({len(files)} archivos)")
                    if len(folders) > 20:
                        print(f"  ... y {len(folders) - 20} más")
                else:
                    print("No se encontraron nuevas facturas para descargar")
                    print("(Puede que ya estén todas descargadas o no haya facturas en los últimos 2 días)")
            
            return 0
        else:
            print()
            print("-" * 60)
            print("[ERROR] LA DESCARGA TUVO ERRORES")
            print("Revisa el archivo ArubaDownloader.log para más detalles")
            return 1
            
    except KeyboardInterrupt:
        print()
        print("\nOperación cancelada por el usuario")
        return 1
    except Exception as e:
        print()
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())

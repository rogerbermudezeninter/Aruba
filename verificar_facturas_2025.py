#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para verificar cuántas facturas hay en 2025 antes de descargarlas
"""

from datetime import datetime, timedelta
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("VERIFICACIÓN DE FACTURAS DE 2025")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Credenciales de producción
    username = config.get('username', '')
    password = config.get('password', '')
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', 'IT')
    receiver_vatcode = config.get('receiver_vatcode', '01880020126')
    
    if not username or not password:
        print("[ERROR] Se requiere usuario y contraseña en config.json")
        return 1
    
    print("Configuración:")
    print(f"  Ambiente: {'PRODUCCIÓN' if is_production else 'Demo'}")
    print(f"  Usuario: {username}")
    print()
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode
    )
    
    # Autenticar
    if not downloader.authenticate():
        print("[ERROR] No se pudo autenticar")
        return 1
    
    print("="*60)
    print("Buscando facturas de 2025...")
    print("="*60)
    print()
    
    # 2025: del 1 de enero al 31 de diciembre
    start_2025 = datetime(2025, 1, 1, 0, 0, 0)
    end_2025 = datetime(2025, 12, 31, 23, 59, 59)
    
    total_facturas = 0
    facturas_por_mes = {}
    
    # Buscar por meses usando ventanas de 2 días (límite de la API)
    for month in range(1, 13):
        month_start = datetime(2025, month, 1, 0, 0, 0)
        if month == 12:
            month_end = datetime(2025, 12, 31, 23, 59, 59)
        else:
            month_end = datetime(2025, month + 1, 1, 0, 0, 0) - timedelta(seconds=1)
        
        month_name = month_start.strftime('%B %Y')
        print(f"{month_name:20} ... ", end="", flush=True)
        
        month_total = 0
        current_start = month_start
        
        try:
            # Buscar en ventanas de 2 días dentro del mes
            while current_start <= month_end:
                current_end_window = min(current_start + timedelta(days=2) - timedelta(seconds=1), month_end)
                
                result = downloader.search_received_invoices(
                    start_date=current_start,
                    end_date=current_end_window,
                    page=1,
                    size=1,  # Solo necesitamos el total
                    receiver_country=receiver_country,
                    receiver_vatcode=receiver_vatcode
                )
                
                if result:
                    total_elements = result.get('totalElements', 0)
                    month_total += total_elements
                
                current_start = current_end_window + timedelta(seconds=1)
            
            facturas_por_mes[month_name] = month_total
            total_facturas += month_total
            print(f"{month_total:4} factura(s)")
        except Exception as e:
            print(f"ERROR: {e}")
    
    print()
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Total de facturas en 2025: {total_facturas}")
    print()
    
    if total_facturas > 0:
        print("Distribución por mes:")
        for month, count in facturas_por_mes.items():
            if count > 0:
                print(f"  {month:20}: {count:4} factura(s)")
        print()
        print("¿Deseas proceder con la descarga e importación?")
        print("Ejecuta: python descargar_e_importar_2025.py")
    else:
        print("No se encontraron facturas en 2025")
    
    return 0

if __name__ == "__main__":
    exit(main())


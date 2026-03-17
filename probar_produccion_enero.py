#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar producción: verificar conexión y buscar facturas de enero
"""

import json
from datetime import datetime, timedelta
from aruba_downloader import ArubaInvoiceDownloader, load_config

def main():
    print("="*60)
    print("PRUEBA DE PRODUCCIÓN - VERIFICACIÓN Y BÚSQUEDA DE ENERO")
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
        print()
        print("Por favor, agrega las credenciales de producción a config.json:")
        print('  "username": "tu_usuario_aruba",')
        print('  "password": "tu_contraseña_aruba",')
        print()
        return 1
    
    print("Configuración:")
    print(f"  Ambiente: {'PRODUCCIÓN' if is_production else 'Demo'}")
    print(f"  Usuario: {username}")
    print(f"  Receiver Country: {receiver_country}")
    print(f"  Receiver VAT Code: {receiver_vatcode}")
    print()
    
    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,  # No descargar, solo buscar
        is_production=is_production,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode
    )
    
    # PASO 1: Verificar conexión (autenticación)
    print("="*60)
    print("PASO 1: Verificando conexión (autenticación)")
    print("="*60)
    print()
    
    try:
        # Intentar autenticarse
        print("Intentando autenticarse...")
        if downloader.authenticate():
            print("[OK] Autenticación exitosa")
            if downloader.access_token:
                print(f"    Token obtenido: {downloader.access_token[:30]}...")
        else:
            print("[ERROR] No se pudo autenticar")
            return 1
    except Exception as e:
        print(f"[ERROR] Error en autenticación: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    print()
    
    # PASO 2: Buscar facturas de enero
    print("="*60)
    print("PASO 2: Buscando facturas de enero")
    print("="*60)
    print()
    
    # Enero del año actual
    current_year = datetime.now().year
    start_january = datetime(current_year, 1, 1, 0, 0, 0)
    end_january = datetime(current_year, 1, 31, 23, 59, 59)
    
    print(f"Buscando facturas desde: {start_january.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"                    hasta: {end_january.strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    total_facturas = 0
    facturas_encontradas = []
    
    try:
        # Buscar en ventanas de 3 días para evitar problemas de paginación
        current_start = start_january
        ventana_num = 1
        
        while current_start <= end_january:
            current_end = min(current_start + timedelta(days=3) - timedelta(seconds=1), end_january)
            
            print(f"Ventana {ventana_num}: {current_start.strftime('%Y-%m-%d')} hasta {current_end.strftime('%Y-%m-%d')}", end=" ... ")
            
            # Buscar facturas
            result = downloader.search_received_invoices(
                start_date=current_start,
                end_date=current_end,
                page=1,
                size=100,
                receiver_country=receiver_country,
                receiver_vatcode=receiver_vatcode
            )
            
            if result:
                total_elements = result.get('totalElements', 0)
                total_pages = result.get('totalPages', 1)
                content = result.get('content', [])
                
                if total_elements > 0:
                    print(f"[OK] {total_elements} factura(s)")
                    total_facturas += total_elements
                    
                    # Guardar información de las facturas
                    for invoice in content:
                        facturas_encontradas.append({
                            'id': invoice.get('id', 'N/A'),
                            'filename': invoice.get('filename', 'N/A'),
                            'creation_date': invoice.get('creationDate', 'N/A'),
                            'sender': invoice.get('sender', {}).get('denomination', 'N/A') if isinstance(invoice.get('sender'), dict) else 'N/A'
                        })
                    
                    # Si hay más páginas, obtenerlas
                    if total_pages > 1:
                        for page in range(2, total_pages + 1):
                            result_page = downloader.search_received_invoices(
                                start_date=current_start,
                                end_date=current_end,
                                page=page,
                                size=100,
                                receiver_country=receiver_country,
                                receiver_vatcode=receiver_vatcode
                            )
                            if result_page:
                                content_page = result_page.get('content', [])
                                for invoice in content_page:
                                    facturas_encontradas.append({
                                        'id': invoice.get('id', 'N/A'),
                                        'filename': invoice.get('filename', 'N/A'),
                                        'creation_date': invoice.get('creationDate', 'N/A'),
                                        'sender': invoice.get('sender', {}).get('denomination', 'N/A') if isinstance(invoice.get('sender'), dict) else 'N/A'
                                    })
                else:
                    print("0 facturas")
            else:
                print("[ERROR] Error en la búsqueda")
            
            # Siguiente ventana
            current_start = current_end + timedelta(seconds=1)
            ventana_num += 1
        
        print()
        print("="*60)
        print("RESUMEN")
        print("="*60)
        print(f"Total de facturas encontradas en enero {current_year}: {total_facturas}")
        print()
        
        if facturas_encontradas:
            print("Primeras 10 facturas encontradas:")
            print("-" * 60)
            for i, factura in enumerate(facturas_encontradas[:10], 1):
                print(f"{i}. {factura['filename']}")
                print(f"   ID: {factura['id'][:50]}...")
                print(f"   Fecha: {factura['creation_date']}")
                print(f"   Emisor: {factura['sender']}")
                print()
            
            if len(facturas_encontradas) > 10:
                print(f"... y {len(facturas_encontradas) - 10} factura(s) más")
        else:
            print("No se encontraron facturas en enero")
        
        print()
        print("="*60)
        print("[OK] VERIFICACION COMPLETA")
        print("="*60)
        print("[OK] Conexion a produccion: OK")
        print(f"[OK] Facturas de enero {current_year}: {total_facturas} encontrada(s)")
        print()
        
        return 0
        
    except Exception as e:
        print(f"[ERROR] Error buscando facturas: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())


#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba para el descargador de facturas Aruba
Este script prueba la conexión y autenticación sin descargar facturas
"""

import sys
from aruba_downloader import ArubaInvoiceDownloader

def test_connection(username: str, password: str, is_production: bool = True):
    """Prueba la conexión y autenticación con Aruba"""
    print("=== Prueba de Conexión Aruba ===")
    print()
    
    try:
        # Crear instancia del descargador
        downloader = ArubaInvoiceDownloader(
            username=username,
            password=password,
            is_production=is_production
        )
        
        print("1. Probando autenticación...")
        if downloader.authenticate():
            print("   ✓ Autenticación exitosa")
            print(f"   Token obtenido: {downloader.access_token[:20]}...")
        else:
            print("   ✗ Error en autenticación")
            return False
        
        print()
        print("2. Probando renovación de token...")
        if downloader.refresh_token():
            print("   ✓ Renovación de token exitosa")
            print(f"   Nuevo token: {downloader.access_token[:20]}...")
        else:
            print("   ✗ Error en renovación de token")
            return False
        
        print()
        print("3. Probando búsqueda de facturas (últimos 2 días)...")
        from datetime import datetime, timedelta
        end_date = datetime.now()
        start_date = end_date - timedelta(days=2)
        
        invoices = downloader.search_received_invoices(start_date, end_date, page=1, size=10)
        if invoices:
            total = invoices.get('totalElements', 0)
            content = invoices.get('content', [])
            print(f"   ✓ Búsqueda exitosa")
            print(f"   Total de facturas encontradas: {total}")
            print(f"   Facturas en esta página: {len(content)}")
            
            if content:
                print()
                print("   Primeras facturas encontradas:")
                for i, inv in enumerate(content[:3], 1):
                    invoice_id = inv.get('id', 'N/A')
                    filename = inv.get('filename', 'N/A')
                    print(f"   {i}. ID: {invoice_id}, Archivo: {filename}")
        else:
            print("   ✗ Error en búsqueda de facturas")
            return False
        
        print()
        print("=== Todas las pruebas pasaron exitosamente ===")
        return True
        
    except Exception as e:
        print(f"✗ Error inesperado: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Función principal de prueba"""
    if len(sys.argv) < 3:
        print("Uso: python test_aruba_downloader.py <username> <password> [production|demo]")
        print()
        print("Ejemplo:")
        print("  python test_aruba_downloader.py mi_usuario mi_password production")
        print("  python test_aruba_downloader.py mi_usuario mi_password demo")
        return 1
    
    username = sys.argv[1]
    password = sys.argv[2]
    is_production = True
    
    if len(sys.argv) > 3:
        is_production = sys.argv[3].lower() == 'production'
    
    print(f"Ambiente: {'Producción' if is_production else 'Demo'}")
    print()
    
    if test_connection(username, password, is_production):
        return 0
    else:
        return 1

if __name__ == "__main__":
    exit(main())




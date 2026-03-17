#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar tanto en demo como en producción
"""

from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader

def probar_ambiente(username, password, is_production):
    print(f"\n{'='*50}")
    print(f"  Probando en ambiente: {'PRODUCCIÓN' if is_production else 'DEMO'}")
    print(f"{'='*50}")
    
    try:
        downloader = ArubaInvoiceDownloader(
            username=username,
            password=password,
            download_path=str(Path.cwd() / "DOCS"),
            is_production=is_production
        )
        
        # Solo probar autenticación
        if downloader.authenticate():
            print("✓ Autenticación exitosa!")
            
            # Probar búsqueda de facturas
            from datetime import datetime, timedelta
            end_date = datetime.now()
            start_date = end_date - timedelta(days=2)
            
            invoices = downloader.search_received_invoices(start_date, end_date, page=1, size=5)
            if invoices:
                total = invoices.get('totalElements', 0)
                print(f"✓ Búsqueda exitosa - Total facturas: {total}")
                return True
            else:
                print("✗ Error en búsqueda")
                return False
        else:
            print("✗ Error en autenticación")
            return False
            
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def main():
    username = "PREMIUM800000003111"
    password = "Fatturaelet26!"
    
    print("Probando credenciales en ambos ambientes...")
    
    # Probar primero demo
    if probar_ambiente(username, password, False):
        print("\n✓ CREDENCIALES VÁLIDAS EN AMBIENTE DEMO")
        print("\n¿Quieres descargar facturas en demo? (s/n): ", end='')
        respuesta = input().strip().lower()
        if respuesta == 's':
            downloader = ArubaInvoiceDownloader(
                username=username,
                password=password,
                download_path=str(Path.cwd() / "DOCS"),
                is_production=False
            )
            downloader.download_new_invoices()
        return 0
    
    # Si demo no funciona, probar producción
    if probar_ambiente(username, password, True):
        print("\n✓ CREDENCIALES VÁLIDAS EN AMBIENTE PRODUCCIÓN")
        print("\n¿Quieres descargar facturas en producción? (s/n): ", end='')
        respuesta = input().strip().lower()
        if respuesta == 's':
            downloader = ArubaInvoiceDownloader(
                username=username,
                password=password,
                download_path=str(Path.cwd() / "DOCS"),
                is_production=True
            )
            downloader.download_new_invoices()
        return 0
    
    print("\n✗ Las credenciales no funcionan en ninguno de los ambientes")
    print("Por favor verifica:")
    print("  1. Que el usuario y contraseña sean correctos")
    print("  2. Que las credenciales sean para el ambiente correcto")
    return 1

if __name__ == "__main__":
    exit(main())




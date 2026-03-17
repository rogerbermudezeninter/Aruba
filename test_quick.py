#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prueba rápida - Solo verifica que el módulo se puede importar
"""

try:
    from aruba_downloader import ArubaInvoiceDownloader
    print("✓ Módulo aruba_downloader importado correctamente")
    
    # Verificar que la clase se puede instanciar (sin ejecutar autenticación)
    print("\nPara probar la conexión real, ejecuta:")
    print("  python test_aruba_downloader.py <usuario> <password> [production|demo]")
    print("\nO para descargar facturas:")
    print("  python aruba_downloader.py")
    
except ImportError as e:
    print(f"✗ Error al importar: {e}")
    print("\nInstala las dependencias con:")
    print("  pip install -r requirements.txt")




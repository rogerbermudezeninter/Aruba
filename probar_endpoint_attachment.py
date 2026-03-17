#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Probar diferentes endpoints posibles para attachments
"""

import requests
from aruba_downloader import ArubaInvoiceDownloader

def main():
    downloader = ArubaInvoiceDownloader(
        username="PREMIUM800000003111",
        password="Fatturaelet26!",
        download_path=None,
        is_production=False,
        receiver_country="IT",
        receiver_vatcode="01880020126"
    )
    
    # Asegurar autenticación
    downloader._ensure_authenticated()
    
    filename = "IT01610670356Y2025_AFFHT"
    invoice_id = "69418c5f3c3e75983ffa04f8"
    base_url = downloader.base_api_url
    
    # Probar diferentes endpoints posibles
    endpoints_to_try = [
        f"/api/v2/invoices-in/attachment?id={invoice_id}",
        f"/api/v2/invoices-in/attachment?filename={filename}",
        f"/api/v2/invoices-in/{invoice_id}/attachment",
        f"/api/v2/invoices-in/{invoice_id}/attachments",
        f"/api/v2/invoices-in/attachments?id={invoice_id}",
        f"/api/v2/invoices-in/attachments?filename={filename}",
        f"/api/v2/invoices-in/allegati?id={invoice_id}",
        f"/api/v2/invoices-in/allegati?filename={filename}",
    ]
    
    headers = downloader._get_headers()
    
    print("Probando diferentes endpoints para attachments:")
    print("="*60)
    
    for endpoint in endpoints_to_try:
        url = base_url + endpoint
        print(f"\nProbando: {endpoint}")
        try:
            response = downloader.session.get(url, headers=headers, timeout=10)
            print(f"  Status: {response.status_code}")
            if response.status_code == 200:
                print(f"  [OK] Endpoint encontrado!")
                print(f"  Content-Type: {response.headers.get('Content-Type', 'N/A')}")
                print(f"  Content-Length: {response.headers.get('Content-Length', 'N/A')}")
                if 'Content-Disposition' in response.headers:
                    print(f"  Content-Disposition: {response.headers['Content-Disposition']}")
                # Guardar una muestra
                content = response.content[:100]
                print(f"  Primeros bytes: {content[:50]}")
                break
            elif response.status_code == 404:
                print(f"  [NO ENCONTRADO]")
            else:
                print(f"  Respuesta: {response.text[:200]}")
        except Exception as e:
            print(f"  [ERROR] {e}")
    
    return 0

if __name__ == "__main__":
    exit(main())



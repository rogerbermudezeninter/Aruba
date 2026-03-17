#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Verificar el array invoices para ver si contiene información de attachments
"""

import json
from aruba_downloader import ArubaInvoiceDownloader
from datetime import datetime

def main():
    downloader = ArubaInvoiceDownloader(
        username="PREMIUM800000003111",
        password="Fatturaelet26!",
        download_path=None,
        is_production=False,
        receiver_country="IT",
        receiver_vatcode="01880020126"
    )
    
    # Factura con attachments
    filename = "IT01610670356Y2025_AFFHT"
    invoice_id = "69418c5f3c3e75983ffa04f8"
    
    invoice_detail = downloader.download_invoice_detail(invoice_id)
    
    if invoice_detail and 'invoices' in invoice_detail:
        invoices = invoice_detail['invoices']
        print(f"Array 'invoices' tiene {len(invoices)} elemento(s)")
        
        if len(invoices) > 0:
            print("\nPrimer elemento del array 'invoices':")
            print(json.dumps(invoices[0], indent=2, ensure_ascii=False))
            
            # Buscar campos relacionados con attachments
            print("\n\nBuscando campos relacionados con attachments en invoices[0]:")
            for key in invoices[0].keys():
                if 'attach' in key.lower() or 'allegat' in key.lower():
                    print(f"  - {key}: {invoices[0][key]}")
    
    return 0

if __name__ == "__main__":
    exit(main())



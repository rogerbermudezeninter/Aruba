#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba para verificar el envío de email con detalles de facturas
"""

import json
from pathlib import Path
from email_notifier import create_notifier_from_config
from datetime import datetime

def main():
    print("=" * 60)
    print("  PRUEBA DE EMAIL CON DETALLES DE FACTURAS")
    print("=" * 60)
    print()
    
    # Cargar configuración
    config_file = Path("config.json")
    if not config_file.exists():
        print("Error: No se encuentra config.json")
        return 1
    
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    # Crear notificador
    email_notifier = create_notifier_from_config(config)
    if not email_notifier:
        print("Error: No se pudo crear el notificador de email")
        return 1
    
    # Para pruebas, solo enviar a rogerbermudez@eninter.com
    email_notifier.to_emails = ["rogerbermudez@eninter.com"]
    email_notifier.cc_emails = []
    print(f"[PRUEBA] Enviando solo a: {email_notifier.to_emails}")
    
    # Simular resumen con 82 facturas nuevas
    print("Creando resumen de prueba con 82 facturas...")
    nuevas_facturas = []
    for i in range(1, 83):
        nuevas_facturas.append({
            'filename': f'IT01234567890_TEST{i:03d}.xml',
            'id': f'698000000000000000000000{i:03d}',
            'proveedor': f'Proveedor de Prueba {i}',
            'total': f'{100.00 + i:.2f} €'
        })
    
    summary = {
        'total_encontradas': 83,
        'descargadas': 83,
        'importadas': 82,
        'ya_importadas': 1,
        'nuevas_facturas': nuevas_facturas,
        'fecha_inicio': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'fecha_fin': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    
    print(f"Total de facturas en el resumen: {len(nuevas_facturas)}")
    print(f"Destinatarios: {email_notifier.to_emails}")
    if email_notifier.cc_emails:
        print(f"CC: {email_notifier.cc_emails}")
    print()
    print("Enviando email de prueba...")
    print("-" * 60)
    
    if email_notifier.send_summary_email(summary):
        print()
        print("[OK] Email enviado exitosamente")
        print()
        print("Verifica:")
        print("  1. Tu bandeja de entrada")
        print("  2. Tu carpeta de spam/correo no deseado")
        print("  3. Los filtros de email de tu empresa")
        print()
        print(f"El email debería incluir {len(nuevas_facturas)} facturas con proveedor y total")
        return 0
    else:
        print()
        print("[ERROR] No se pudo enviar el email")
        return 1

if __name__ == "__main__":
    exit(main())

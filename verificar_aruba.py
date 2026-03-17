#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de verificación para diagnosticar problemas con el descargador de Aruba
"""

import os
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta
import requests
from urllib.parse import quote_plus

def load_config(config_file: str = "config.json") -> dict:
    """Carga la configuración desde un archivo JSON"""
    default_config = {
        "username": "",
        "password": "",
        "download_path": "",
        "is_production": True,
        "receiver_country": "",
        "receiver_vatcode": ""
    }
    
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return {**default_config, **config}
        except Exception as e:
            print(f"Advertencia: Error al leer {config_file}: {e}")
    
    return default_config

def test_authentication(username: str, password: str, is_production: bool = True):
    """Prueba la autenticación"""
    print("\n" + "="*60)
    print("PASO 1: Verificando autenticación")
    print("="*60)
    
    if is_production:
        auth_url = "https://auth.fatturazioneelettronica.aruba.it/auth/signin"
    else:
        auth_url = "https://demoauth.fatturazioneelettronica.aruba.it/auth/signin"
    
    print(f"URL de autenticación: {auth_url}")
    print(f"Usuario: {username}")
    
    try:
        data = {
            'grant_type': 'password',
            'username': username,
            'password': password
        }
        
        response = requests.post(auth_url, data=data, timeout=30)
        
        print(f"\nCódigo de respuesta: {response.status_code}")
        
        if response.status_code == 200:
            json_response = response.json()
            access_token = json_response.get('access_token')
            refresh_token = json_response.get('refresh_token')
            
            if access_token:
                print("[OK] Autenticacion EXITOSA")
                print(f"   Token obtenido: {access_token[:20]}...")
                if refresh_token:
                    print(f"   Refresh token obtenido: {refresh_token[:20]}...")
                return access_token, refresh_token
            else:
                print("[ERROR] Token de acceso vacio")
                return None, None
        else:
            print(f"[ERROR] Error de autenticacion: {response.status_code}")
            print(f"   Respuesta: {response.text}")
            return None, None
            
    except requests.exceptions.Timeout:
        print("[ERROR] Timeout al conectar con el servidor")
        return None, None
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Error de conexion: {e}")
        return None, None
    except Exception as e:
        print(f"[ERROR] Error inesperado: {e}")
        return None, None

def test_search_invoices(access_token: str, is_production: bool = True, 
                         receiver_country: str = None, receiver_vatcode: str = None):
    """Prueba la búsqueda de facturas"""
    print("\n" + "="*60)
    print("PASO 2: Verificando búsqueda de facturas")
    print("="*60)
    
    if is_production:
        api_url = "https://ws.fatturazioneelettronica.aruba.it"
    else:
        api_url = "https://demows.fatturazioneelettronica.aruba.it"
    
    # Buscar facturas de los últimos 2 días
    end_date = datetime.now().replace(hour=23, minute=59, second=59)
    start_date = (end_date - timedelta(days=2)).replace(hour=0, minute=0, second=0)
    
    start_iso = start_date.strftime('%Y-%m-%dT00:00:00Z')
    end_iso = end_date.strftime('%Y-%m-%dT23:59:59Z')
    
    url = f"{api_url}/api/v2/invoices-in"
    params = {
        'creationStartDate': start_iso,
        'creationEndDate': end_iso,
        'page': 1,
        'size': 10  # Solo 10 para prueba
    }
    
    # Agregar parámetros obligatorios para cuentas Premium
    if receiver_country:
        params['receiverCountry'] = receiver_country
        print(f"   Usando receiverCountry: {receiver_country}")
    if receiver_vatcode:
        params['receiverVatcode'] = receiver_vatcode
        print(f"   Usando receiverVatcode: {receiver_vatcode}")
    
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Accept': 'application/json'
    }
    
    print(f"URL: {url}")
    print(f"Parámetros: {params}")
    print(f"Rango de fechas: {start_iso} hasta {end_iso}")
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        
        print(f"\nCódigo de respuesta: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            total_elements = result.get('totalElements', 0)
            total_pages = result.get('totalPages', 0)
            content = result.get('content', [])
            
            print("[OK] Busqueda EXITOSA")
            print(f"   Total de facturas encontradas: {total_elements}")
            print(f"   Total de paginas: {total_pages}")
            print(f"   Facturas en esta pagina: {len(content)}")
            
            if content:
                print("\n   Primeras facturas encontradas:")
                for i, invoice in enumerate(content[:3], 1):
                    invoice_id = invoice.get('id', 'N/A')
                    filename = invoice.get('filename', 'N/A')
                    date = invoice.get('creationDate', 'N/A')
                    print(f"   {i}. ID: {invoice_id}, Archivo: {filename}, Fecha: {date}")
            else:
                print("   [ADVERTENCIA] No hay facturas en el rango de fechas especificado")
            
            return True
        else:
            print(f"[ERROR] Error en busqueda: {response.status_code}")
            print(f"   Respuesta: {response.text}")
            
            # Analizar el error
            try:
                error_json = response.json()
                error_detail = error_json.get('Detail', '')
                error_message = error_json.get('Message', '')
                
                if 'receiverCountry' in error_detail or 'receiverCountry' in error_message:
                    print("\n   [ADVERTENCIA] PROBLEMA DETECTADO:")
                    print("   Tu cuenta requiere los parametros 'receiverCountry' y 'receiverVatcode'")
                    print("   Estos son obligatorios para cuentas Premium de Aruba")
                    print("\n   Solucion:")
                    print("   1. Agrega 'receiver_country' y 'receiver_vatcode' a tu config.json")
                    print("   2. O proporciona estos valores cuando ejecutes el programa")
                    print("\n   Ejemplo de config.json:")
                    print('   {')
                    print('     "username": "tu_usuario",')
                    print('     "password": "tu_password",')
                    print('     "receiver_country": "IT",  // Codigo pais (ej: "IT" para Italia)')
                    print('     "receiver_vatcode": "12345678901"  // Partita IVA')
                    print('   }')
            except:
                pass
            
            return False
            
    except requests.exceptions.Timeout:
        print("[ERROR] Timeout al conectar con el servidor")
        return False
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Error de conexion: {e}")
        return False
    except Exception as e:
        print(f"[ERROR] Error inesperado: {e}")
        return False

def main():
    """Función principal de verificación"""
    print("="*60)
    print("VERIFICADOR DE CONEXIÓN ARUBA")
    print("="*60)
    
    # Cargar configuración
    config = load_config()
    
    # Solicitar credenciales si no están en config
    username = config.get('username', '') or input('\nUsuario Aruba: ').strip()
    password = config.get('password', '') or input('Contraseña Aruba: ').strip()
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    
    if not username or not password:
        print("Error: Se requiere usuario y contraseña")
        return 1
    
    # Si no hay receiver_country, preguntar
    if not receiver_country:
        print("\n[NOTA] Si tu cuenta es Premium, necesitaras proporcionar:")
        receiver_country = input('Codigo pais del receptor (ej: IT, ES, DE) [Enter para omitir]: ').strip()
        if not receiver_country:
            receiver_country = None
    
    if not receiver_vatcode and receiver_country:
        receiver_vatcode = input('Partita IVA / VAT Code del receptor [Enter para omitir]: ').strip()
        if not receiver_vatcode:
            receiver_vatcode = None
    
    print(f"\nAmbiente: {'Producción' if is_production else 'Demo'}")
    
    # Paso 1: Autenticación
    access_token, refresh_token = test_authentication(username, password, is_production)
    
    if not access_token:
        print("\n[ERROR] No se pudo autenticar. Verifica tus credenciales.")
        return 1
    
    # Paso 2: Búsqueda de facturas
    success = test_search_invoices(access_token, is_production, receiver_country, receiver_vatcode)
    
    if success:
        print("\n" + "="*60)
        print("[OK] VERIFICACION COMPLETA - Todo funciona correctamente")
        print("="*60)
        return 0
    else:
        print("\n" + "="*60)
        print("[ERROR] VERIFICACION FALLIDA - Revisa los errores arriba")
        print("="*60)
        return 1

if __name__ == "__main__":
    exit(main())


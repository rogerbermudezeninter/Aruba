#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import pyodbc

conn = pyodbc.connect(
    'DRIVER={ODBC Driver 17 for SQL Server};'
    'SERVER=192.168.199.196;'
    'DATABASE=ERPCompras;'
    'UID=ErpCompras;'
    'PWD=vaQA8QxGx755Th6K;'
    'TrustServerCertificate=yes'
)

cursor = conn.cursor()

# Ejemplos con proveedor
cursor.execute("""
    SELECT TOP 10 
        codigo_articulo, 
        LEFT(nombre_articulo, 40) as nombre, 
        LEFT(proveedor, 40) as proveedor, 
        tipo, 
        precio_unitario 
    FROM historico_materiales_aruba 
    WHERE proveedor <> 'N/A' 
    ORDER BY id
""")

rows = cursor.fetchall()
print('Ejemplos con proveedor:')
print('='*120)
for r in rows:
    print(f'Codigo: {r[0][:25]:25} | Proveedor: {r[2][:35]:35} | Tipo: {r[3]:10} | Precio: {r[4]}')
print('='*120)

# Contar registros con proveedor
cursor.execute("SELECT COUNT(*) as total FROM historico_materiales_aruba WHERE proveedor <> 'N/A'")
row = cursor.fetchone()
print(f'Registros con proveedor: {row[0]}')

# Contar registros sin proveedor
cursor.execute("SELECT COUNT(*) as total FROM historico_materiales_aruba WHERE proveedor = 'N/A'")
row = cursor.fetchone()
print(f'Registros sin proveedor: {row[0]}')

# Resumen por tipo
cursor.execute("SELECT tipo, COUNT(*) as total FROM historico_materiales_aruba GROUP BY tipo")
rows = cursor.fetchall()
print('\nResumen por tipo:')
for r in rows:
    print(f'  {r[0]}: {r[1]}')

conn.close()

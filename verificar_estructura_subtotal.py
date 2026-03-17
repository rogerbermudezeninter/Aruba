#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import pyodbc
from pathlib import Path

def load_config():
    config_path = Path('config.json')
    if not config_path.exists():
        config_path = Path('PRODUCCION/config.json')
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db_connection(config):
    sql_config = config['sql_server']
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={sql_config['server']};"
        f"DATABASE={sql_config['database']};"
        f"UID={sql_config['username']};"
        f"PWD={sql_config['password']}"
    )
    return pyodbc.connect(conn_str)

config = load_config()
conn = get_db_connection(config)
cursor = conn.cursor()

print("=== ESTRUCTURA DE FPA_Subtotal ===\n")

# Obtener columnas
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, CHARACTER_MAXIMUM_LENGTH
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'FPA_Subtotal'
    ORDER BY ORDINAL_POSITION
""")

print("Columnas:")
for row in cursor.fetchall():
    col_name, data_type, is_nullable, max_length = row
    length_info = f"({max_length})" if max_length else ""
    print(f"  {col_name}: {data_type}{length_info} (NULL={is_nullable})")

# Obtener índices únicos
print("\nÍndices únicos:")
cursor.execute("""
    SELECT DISTINCT
        i.name AS IndexName,
        i.type_desc AS IndexType,
        i.is_unique
    FROM sys.indexes i
    WHERE i.object_id = OBJECT_ID('FPA_Subtotal')
        AND i.is_unique = 1
    ORDER BY i.name
""")

for row in cursor.fetchall():
    idx_name, idx_type, is_unique = row
    print(f"  {idx_name}: (Tipo: {idx_type}, Único: {is_unique})")
    
    # Obtener columnas del índice
    cursor2 = conn.cursor()
    cursor2.execute("""
        SELECT c.name
        FROM sys.index_columns ic
        INNER JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
        WHERE ic.object_id = OBJECT_ID('FPA_Subtotal')
            AND ic.index_id = (SELECT index_id FROM sys.indexes WHERE object_id = OBJECT_ID('FPA_Subtotal') AND name = ?)
        ORDER BY ic.key_ordinal
    """, (idx_name,))
    
    columns = [row[0] for row in cursor2.fetchall()]
    print(f"    Columnas: {', '.join(columns)}")

conn.close()

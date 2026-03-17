#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para descargar todos los artículos de una categoría específica
"""

import json
import pyodbc
import sys
from pathlib import Path
from typing import List, Dict

def get_categories(conn) -> List[str]:
    """Obtiene la lista de todas las categorías disponibles"""
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT DISTINCT category
            FROM listProducts
            WHERE category IS NOT NULL AND category <> ''
            ORDER BY category
        """)
        return [row[0] for row in cursor.fetchall()]
    finally:
        cursor.close()

def get_articles_by_category(conn, category: str) -> List[Dict]:
    """Obtiene todos los artículos de una categoría"""
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT 
                a.Codigo,
                a.Nombre,
                lp.category,
                a.Precio_Unidad,
                a.Precio_Coste,
                a.Proveedor_Habitual,
                a.Fabricante,
                a.Activo_Sn,
                a.Stock_Actual,
                lp.brand,
                lp.model,
                lp.price
            FROM listProducts lp
            INNER JOIN Articulos a ON lp.Id = a.Codigo
            WHERE lp.category = ?
            ORDER BY a.Nombre
        """, category)
        
        columns = [column[0] for column in cursor.description]
        articles = []
        for row in cursor.fetchall():
            article = dict(zip(columns, row))
            articles.append(article)
        return articles
    finally:
        cursor.close()

def save_articles_to_file(articles: List[Dict], category: str, output_dir: Path):
    """Guarda los artículos en un archivo CSV"""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Nombre de archivo seguro (sin caracteres especiales)
    safe_category = category.replace('/', '_').replace('\\', '_').replace(' ', '_')
    output_file = output_dir / f"articulos_{safe_category}.csv"
    
    import csv
    with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
        if not articles:
            return
        
        writer = csv.DictWriter(f, fieldnames=articles[0].keys())
        writer.writeheader()
        writer.writerows(articles)
    
    print(f"[OK] Artículos guardados en: {output_file}")
    print(f"  Total: {len(articles)} artículos")

def main():
    # Cargar configuración
    with open('config.json', 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    # Conectar a SQL Server
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={config['sql_server']['server']};"
        f"DATABASE={config['sql_server']['database']};"
        f"UID={config['sql_server']['username']};"
        f"PWD={config['sql_server']['password']}"
    )
    
    print("Conectando a la base de datos...")
    conn = pyodbc.connect(conn_str)
    
    try:
        # Obtener lista de categorías
        print("\n=== Categorías disponibles ===")
        categories = get_categories(conn)
        print(f"Total de categorías: {len(categories)}\n")
        
        for i, cat in enumerate(categories, 1):
            print(f"{i:2d}. {cat}")
        
        # Si se proporciona categoría como argumento, usarla
        if len(sys.argv) > 1:
            category_input = sys.argv[1]
            # Buscar por número o nombre
            try:
                category_index = int(category_input) - 1
                if 0 <= category_index < len(categories):
                    selected_category = categories[category_index]
                else:
                    print(f"\n❌ Error: Número de categoría inválido. Debe estar entre 1 y {len(categories)}")
                    return
            except ValueError:
                # Buscar por nombre (búsqueda parcial, case-insensitive)
                selected_category = None
                for cat in categories:
                    if category_input.lower() in cat.lower():
                        selected_category = cat
                        break
                
                if not selected_category:
                    print(f"\n❌ Error: Categoría '{category_input}' no encontrada")
                    print("   Usa un número (1-{}) o parte del nombre de la categoría".format(len(categories)))
                    return
        else:
            # Pedir categoría al usuario
            print(f"\n{'='*50}")
            print("Selecciona una categoría:")
            print("  - Ingresa el número (1-{})".format(len(categories)))
            print("  - O ingresa parte del nombre de la categoría")
            print(f"{'='*50}")
            
            category_input = input("\nCategoría: ").strip()
            
            # Buscar por número o nombre
            try:
                category_index = int(category_input) - 1
                if 0 <= category_index < len(categories):
                    selected_category = categories[category_index]
                else:
                    print(f"❌ Error: Número inválido. Debe estar entre 1 y {len(categories)}")
                    return
            except ValueError:
                # Buscar por nombre (búsqueda parcial, case-insensitive)
                selected_category = None
                matches = []
                for cat in categories:
                    if category_input.lower() in cat.lower():
                        matches.append(cat)
                
                if len(matches) == 1:
                    selected_category = matches[0]
                elif len(matches) > 1:
                    print(f"\n❌ Múltiples coincidencias encontradas:")
                    for i, cat in enumerate(matches, 1):
                        print(f"  {i}. {cat}")
                    return
                else:
                    print(f"❌ Error: Categoría '{category_input}' no encontrada")
                    return
        
        print(f"\n{'='*50}")
        print(f"Categoría seleccionada: {selected_category}")
        print(f"{'='*50}\n")
        
        # Obtener artículos de la categoría
        print("Descargando artículos...")
        articles = get_articles_by_category(conn, selected_category)
        
        if not articles:
            print(f"⚠ No se encontraron artículos en la categoría '{selected_category}'")
            return
        
        print(f"[OK] Encontrados {len(articles)} artículos")
        
        # Mostrar resumen
        print("\n=== Resumen ===")
        activos = sum(1 for a in articles if a.get('Activo_Sn') == 'S')
        print(f"  Total artículos: {len(articles)}")
        print(f"  Activos: {activos}")
        print(f"  Inactivos: {len(articles) - activos}")
        
        # Guardar en archivo
        output_dir = Path('DOCS') / 'Articulos_Categorias'
        save_articles_to_file(articles, selected_category, output_dir)
        
        # Mostrar algunos ejemplos
        print("\n=== Primeros 5 artículos ===")
        for i, art in enumerate(articles[:5], 1):
            print(f"{i}. {art.get('Nombre', 'N/A')} (Código: {art.get('Codigo', 'N/A')})")
        
        if len(articles) > 5:
            print(f"... y {len(articles) - 5} más")
        
    finally:
        conn.close()

if __name__ == '__main__':
    main()

"""Comprueba en tu PC que la key funciona: lista los modelos disponibles.

    python check_jev.py

No imprime la key en ningún caso.
"""
import config
import jev

if __name__ == "__main__":
    if not config.jev_key_available():
        raise SystemExit("❌ No se encontró JEV_API_KEY (ni en el entorno ni en el registro del usuario).")
    print("✅ JEV_API_KEY encontrada.")
    try:
        modelos = jev.list_models()
    except Exception as e:
        raise SystemExit(config.redact(str(e)))
    print("Modelos disponibles:")
    for m in modelos:
        print(f"  - {m.get('name')}  ({m.get('release_date', '')[:10]})  {m.get('description', '')}")
    print(f"Modelo configurado: {config.JEV_MODEL}")

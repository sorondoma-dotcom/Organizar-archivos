import argparse
import json
import platform
import subprocess
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Iterable

categorias = {
    "Documentos": [".pdf", ".docx", ".txt", ".xlsx"],
    "Imágenes": [".jpg", ".jpeg", ".png", ".gif"],
    "Videos": [".mp4", ".avi", ".mkv"],
    "Música": [".mp3", ".wav", ".flac"],
    "Programacion": [".py", ".js", ".html", ".css", ".java", ".php", ""],
}
categoria_por_defecto = "Otros"
historial_nombre = ".organizador_historial.json"


def construir_mapa_extensiones() -> dict[str, str]:
    """Crea el diccionario extension -> categoria en minúsculas."""
    extension_a_categoria: dict[str, str] = {}
    for categoria, exts in categorias.items():
        for ext in exts:
            extension_a_categoria[ext.lower()] = categoria
    return extension_a_categoria


def asegurar_destino_unico(destino_dir: Path, archivo: Path) -> Path:
    """Evita colisiones generando un nombre incremental cuando ya existe."""
    destino = destino_dir / archivo.name
    contador = 1
    while destino.exists():
        destino = destino_dir / f"{archivo.stem}_{contador}{archivo.suffix}"
        contador += 1
    return destino


def resolver_destino(destino_dir: Path, archivo: Path, estrategia: str) -> Path | None:
    destino = destino_dir / archivo.name
    if estrategia == "overwrite":
        if destino.exists():
            if destino.is_file():
                destino.unlink()
            else:
                return None
        return destino
    if estrategia == "skip":
        if destino.exists():
            print(f"Omitido {archivo.name} porque ya existe en {destino_dir.name}/")
            return None
        return destino
    return asegurar_destino_unico(destino_dir, archivo)


def archivos_a_organizar(carpeta_objetivo: Path) -> Iterable[Path]:
    carpetas_finales = set(categorias.keys()) | {categoria_por_defecto}
    for ruta in carpeta_objetivo.rglob("*"):
        if not ruta.is_file():
            continue
        if ruta.name == historial_nombre:
            continue
        try:
            partes = ruta.relative_to(carpeta_objetivo).parts
        except ValueError:
            # Archivo fuera del árbol (ocurre si la ruta es un symlink).
            continue
        if partes and partes[0] in carpetas_finales:
            continue
        yield ruta


def organizar_archivos(carpeta_objetivo: Path, estrategia: str) -> list[dict[str, str]]:
    carpeta_objetivo.mkdir(parents=True, exist_ok=True)
    mapa_extensiones = construir_mapa_extensiones()
    movimientos: list[dict[str, str]] = []

    for archivo in archivos_a_organizar(carpeta_objetivo):
        ext = archivo.suffix.lower()
        categoria = mapa_extensiones.get(ext, categoria_por_defecto)
        destino_dir = carpeta_objetivo / categoria
        destino_dir.mkdir(exist_ok=True)
        destino = resolver_destino(destino_dir, archivo, estrategia)
        if destino is None:
            continue
        archivo.rename(destino)
        movimientos.append({"src": str(archivo), "dest": str(destino)})
        print(f"Movido {archivo.name} a {categoria}/{destino.name}")

    return movimientos


def cargar_historial(ruta_historial: Path) -> list[dict[str, Any]]:
    if not ruta_historial.exists():
        return []
    try:
        return json.loads(ruta_historial.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def guardar_historial(ruta_historial: Path, historial: list[dict[str, Any]]) -> None:
    ruta_historial.write_text(json.dumps(historial, indent=2, ensure_ascii=False), encoding="utf-8")


def registrar_movimientos(carpeta_objetivo: Path, movimientos: list[dict[str, str]]) -> None:
    if not movimientos:
        return
    ruta_historial = carpeta_objetivo / historial_nombre
    historial = cargar_historial(ruta_historial)
    historial.append(
        {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "folder": str(carpeta_objetivo),
            "moves": movimientos,
        }
    )
    guardar_historial(ruta_historial, historial)


def deshacer_ultimo(carpeta_objetivo: Path) -> bool:
    ruta_historial = carpeta_objetivo / historial_nombre
    historial = cargar_historial(ruta_historial)
    for indice in range(len(historial) - 1, -1, -1):
        entrada = historial[indice]
        if entrada.get("folder") != str(carpeta_objetivo):
            continue
        for movimiento in reversed(entrada.get("moves", [])):
            origen = Path(movimiento["dest"])
            destino = Path(movimiento["src"])
            if not origen.exists():
                print(f"No se encontró {origen} para revertir.")
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            origen.rename(destino)
            print(f"Revertido {destino.name}")
        del historial[indice]
        guardar_historial(ruta_historial, historial)
        return True
    print("No hay movimientos para deshacer en esta carpeta.")
    return False


def enviar_notificacion(mensaje: str) -> None:
    try:
        from plyer import notification

        notification.notify(title="Organizador de archivos", message=mensaje, timeout=5)
        return
    except ImportError:
        sistema = platform.system()
        if sistema == "Darwin":
            subprocess.run([
                "osascript",
                "-e",
                f'display notification "{mensaje}" with title "Organizador"',
            ], check=False)
        elif sistema == "Linux":
            subprocess.run(["notify-send", "Organizador", mensaje], check=False)
        else:
            print(f"[Aviso] {mensaje}")


def seleccionar_carpeta() -> Path | None:
    """Abre el explorador de archivos para que el usuario seleccione una carpeta."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    carpeta = filedialog.askdirectory(title="Selecciona la carpeta a organizar")
    root.destroy()
    if not carpeta:
        return None
    return Path(carpeta)


def preguntar_accion() -> str | None:
    """Muestra un diálogo para elegir entre Organizar y Deshacer."""
    accion_elegida: str | None = None

    ventana = tk.Tk()
    ventana.title("Organizador de archivos")
    ventana.resizable(False, False)
    ventana.attributes("-topmost", True)

    # Centrar la ventana en la pantalla
    ancho, alto = 340, 150
    x = (ventana.winfo_screenwidth() // 2) - (ancho // 2)
    y = (ventana.winfo_screenheight() // 2) - (alto // 2)
    ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    tk.Label(ventana, text="¿Qué deseas hacer?", font=("Segoe UI", 12)).pack(pady=(18, 10))

    frame_botones = tk.Frame(ventana)
    frame_botones.pack(pady=5)

    def elegir(opcion: str) -> None:
        nonlocal accion_elegida
        accion_elegida = opcion
        ventana.destroy()

    tk.Button(
        frame_botones, text="📂  Organizar", width=14, font=("Segoe UI", 10),
        command=lambda: elegir("organizar"),
    ).pack(side=tk.LEFT, padx=8)

    tk.Button(
        frame_botones, text="↩  Deshacer", width=14, font=("Segoe UI", 10),
        command=lambda: elegir("deshacer"),
    ).pack(side=tk.LEFT, padx=8)

    ventana.protocol("WM_DELETE_WINDOW", ventana.destroy)
    ventana.mainloop()

    return accion_elegida


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Organiza archivos según su extensión.")
    parser.add_argument(
        "--target",
        type=Path,
        default=None,
        help="Carpeta que se organizará (si no se indica, se abre el explorador)",
    )
    parser.add_argument(
        "--duplicate-strategy",
        choices=["rename", "overwrite", "skip"],
        default="rename",
        help="Cómo manejar archivos duplicados",
    )
    parser.add_argument(
        "--undo",
        action="store_true",
        help="Revierte la última ejecución registrada en la carpeta objetivo",
    )
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Muestra una notificación al terminar",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.target is not None:
        carpeta_objetivo = args.target.expanduser()
    else:
        carpeta_objetivo = seleccionar_carpeta()
        if carpeta_objetivo is None:
            print("No se seleccionó ninguna carpeta. Saliendo.")
            return

    if args.undo:
        accion = "deshacer"
    elif args.target is not None:
        
        accion = "organizar"
    else:
        accion = preguntar_accion()
        if accion is None:
            print("No se eligió ninguna acción. Saliendo.")
            return

    if accion == "deshacer":
        exito = deshacer_ultimo(carpeta_objetivo)
        mensaje = "Deshacer completado" if exito else "No se pudo deshacer"
        print(mensaje)
        if args.notify:
            enviar_notificacion(mensaje)
        return

    movimientos = organizar_archivos(carpeta_objetivo, args.duplicate_strategy)
    registrar_movimientos(carpeta_objetivo, movimientos)
    resumen = (
        f"Se organizaron {len(movimientos)} archivos en {carpeta_objetivo}"
        if movimientos
        else "No se encontraron archivos para organizar"
    )
    print(resumen)
    if args.notify:
        enviar_notificacion(resumen)


if __name__ == "__main__":
    main()

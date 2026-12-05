"""Detección de oportunidades de limpieza y componentes protegidos de Windows."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.classifier import category_color, category_name
from app.core.models import CATEGORY_NAMES
from app.core.protection import is_protected_path, protected_reason
from app.utils.paths import normalize_path, path_is_within
from app.utils.winapi import (
    get_environment_paths,
    get_recycle_bin_info,
    get_allocated_size,
)

DAY = 86400

TEMP_DIR_NAMES = {"temp", "tmp", "temporary", "temporal"}
CACHE_DIR_NAMES = {
    "cache", "caches", "cacheddata", "gpucache", "code cache", "cachestorage",
    "crashpad", "thumbcache", "iconcache", "dxcache", "glcache", "shadercache",
    "cache2", "webcache", "inetcache", "_cacache", "npm-cache",
}
DEV_CACHE_DIR_NAMES = {
    "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".gradle", ".m2", ".nuget", ".cache", ".parcel-cache", ".next", ".nuxt",
    "target", "obj", "bower_components",
}
DOCKER_DIR_NAMES = {"docker", "dockerdesktop", "wsl", "wsl2", "containers"}
VM_DIR_NAMES = {"virtualbox vms", "vmware", "hyper-v", "virtual machines"}
GAME_DIR_NAMES = {"steamapps", "steam", "epic games", "gog games", "riot games", "xboxgames", "battle.net"}
PROTECTED_WINDOWS_DIR_NAMES = {
    "windows.old", "softwaredistribution", "package cache", "$recycle.bin",
    "system volume information", "winsxs", "installer", "recovery",
}


@dataclass(slots=True)
class CandidateSpec:
    path: str
    name: str
    size: int
    is_dir: bool
    level: str
    reason: str
    consequence: str
    category: str

    @property
    def deletable(self) -> bool:
        return self.level != "rojo" and not is_protected_path(self.path, self.is_dir)


def _cache_dir_match(name: str, lower_path: str) -> bool:
    lowered = name.casefold()
    if lowered in CACHE_DIR_NAMES or lowered in DEV_CACHE_DIR_NAMES:
        return True
    if lowered in TEMP_DIR_NAMES:
        return True
    markers = (
        "\\pip\\cache", "\\npm-cache", "\\nuget\\cache", "\\package cache",
        "\\softwaredistribution\\download", "\\microsoft\\edge\\user data",
        "\\google\\chrome\\user data", "\\mozilla\\firefox\\profiles",
    )
    return any(marker in lower_path for marker in markers)


def candidate_for_file(
    path: str,
    name: str,
    size: int,
    mtime: float,
    category: str,
) -> CandidateSpec | None:
    if size <= 0:
        return None
    if name.casefold() in {
        "pagefile.sys", "hiberfil.sys", "swapfile.sys", "bootmgr", "bcd",
    }:
        return CandidateSpec(
            path=path,
            name=name,
            size=size,
            is_dir=False,
            level="rojo",
            reason="Componente crítico de Windows.",
            consequence="No debe eliminarse desde Detectoom. Windows lo gestiona y podría impedir el arranque.",
            category=category,
        )

    reason = protected_reason(path, False)
    lower_path = "\\" + path.replace("/", "\\").lower()
    lower_name = name.casefold()
    age_days = max(0.0, (time.time() - mtime) / DAY) if mtime else 0.0

    if category == "temporales":
        if reason:
            return CandidateSpec(
                path, name, size, False, "rojo",
                "Archivo temporal dentro de una ubicación protegida de Windows.",
                "Utilice el Liberador de espacio de Windows; Detectoom no elimina archivos críticos.",
                category,
            )
        return CandidateSpec(
            path, name, size, False, "verde",
            "Archivo temporal reconocido.",
            "Puede estar en uso por una aplicación. Se enviará a la papelera de reciclaje.",
            category,
        )

    if category == "caches":
        level = "rojo" if reason else "verde"
        return CandidateSpec(
            path, name, size, False, level,
            "Archivo de caché reconocido." if not reason else "Caché dentro de una ubicación protegida.",
            "La aplicación puede volver a generar la caché. Si está en uso, ciérrela antes de limpiar.",
            category,
        )

    if category == "maquinas_virtuales" and size >= 100 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            "Disco de máquina virtual de gran tamaño.",
            "Eliminarlo puede hacer que una máquina virtual o un contenedor deje de funcionar.",
            category,
        )

    if category == "videojuegos" and size >= 1024 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            "Archivo de videojuego de gran tamaño.",
            "Desinstale el juego desde su cliente oficial para evitar dañar la instalación.",
            category,
        )

    if category == "instaladores" and size >= 50 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            "Instalador descargado de gran tamaño.",
            "Si todavía necesita reinstalar el programa, conserve una copia del instalador.",
            category,
        )

    if category == "comprimidos" and size >= 200 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            "Archivo comprimido de gran tamaño.",
            "Puede contener copias de seguridad o proyectos importantes; revíselo antes de eliminarlo.",
            category,
        )

    if category == "videos" and size >= 1024 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            "Video de gran tamaño.",
            "Podría ser un archivo personal o una grabación importante. Revíselo antes de eliminarlo.",
            category,
        )

    from app.core.protection import is_user_personal_path
    from app.utils.winapi import get_known_folder_path

    downloads = get_known_folder_path("374DE290-123F-4565-9164-39C4925E467B")
    if downloads and path_is_within(path, downloads) and age_days >= 90 and size >= 25 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, False, "amarillo",
            f"Descarga con más de {int(age_days)} días de antigüedad.",
            "Puede seguir siendo necesaria. Revise el archivo antes de enviarlo a la papelera.",
            category,
        )

    if (
        is_user_personal_path(path)
        and age_days >= 730
        and size >= 50 * 1024 * 1024
        and category in {"documentos", "imagenes", "videos", "musica", "comprimidos", "otros"}
    ):
        return CandidateSpec(
            path, name, size, False, "amarillo",
            f"Archivo personal sin modificar desde hace más de {int(age_days // 365)} años.",
            "Es un archivo personal. Detectoom nunca lo selecciona automáticamente; revíselo antes de eliminarlo.",
            category,
        )

    if lower_name in {"thumbs.db", "desktop.ini"}:
        return CandidateSpec(
            path, name, size, False, "verde",
            "Archivo de metadatos generado por el Explorador de Windows.",
            "Windows puede volver a crearlo; no contiene documentos personales.",
            category,
        )
    return None


def candidate_for_dir(
    path: str,
    name: str,
    size: int,
    mtime: float,
    category: str,
) -> CandidateSpec | None:
    if size <= 0:
        return None
    lower_name = name.casefold()
    lower_path = "\\" + path.replace("/", "\\").lower()
    reason = protected_reason(path, True)

    if lower_name == "windows.old":
        return CandidateSpec(
            path, name, size, True, "rojo",
            "Copia de una versión anterior de Windows.",
            "Utilice Configuración > Sistema > Almacenamiento o el Liberador de espacio de Windows para retirarla de forma segura.",
            "sistema",
        )
    if lower_name == "$recycle.bin":
        return CandidateSpec(
            path, name, size, True, "rojo",
            "Papelera de reciclaje.",
            "Gestione su contenido desde la Papelera de reciclaje de Windows.",
            "sistema",
        )
    if lower_name in {"softwaredistribution", "package cache", "installer", "winsxs"}:
        return CandidateSpec(
            path, name, size, True, "rojo",
            "Componente de actualizaciones o instalación de Windows.",
            "Puede afectar a Windows o a la reparación de programas. Utilice las herramientas oficiales.",
            "sistema",
        )
    if lower_name in {"system volume information", "recovery"}:
        return CandidateSpec(
            path, name, size, True, "rojo",
            "Componente protegido del sistema.",
            "No se debe modificar desde Detectoom.",
            "sistema",
        )

    if lower_name in DEV_CACHE_DIR_NAMES:
        level = "rojo" if reason else "verde"
        return CandidateSpec(
            path, name, size, True, level,
            "Caché de desarrollo o dependencias regenerables." if not reason else "Caché de desarrollo en una ubicación protegida.",
            "La carpeta puede regenerarse, pero puede requerir reinstalar dependencias o recompilar el proyecto.",
            "caches",
        )

    if lower_name in TEMP_DIR_NAMES:
        level = "rojo" if reason else "verde"
        return CandidateSpec(
            path, name, size, True, level,
            "Carpeta de archivos temporales reconocida." if not reason else "Carpeta temporal del sistema.",
            "Algunos archivos pueden estar en uso. Cierre las aplicaciones que los utilicen antes de limpiar.",
            "temporales",
        )

    if lower_name in CACHE_DIR_NAMES or _cache_dir_match(name, lower_path):
        level = "rojo" if reason else "verde"
        return CandidateSpec(
            path, name, size, True, level,
            "Caché reconocida de una aplicación o del sistema." if not reason else "Caché del sistema protegida.",
            "La aplicación volverá a generar la caché. Puede cerrar sesión en sitios web o ralentizar la primera apertura.",
            "caches",
        )

    if lower_name in DOCKER_DIR_NAMES or (lower_name == "docker" and size >= 500 * 1024 * 1024):
        return CandidateSpec(
            path, name, size, True, "amarillo",
            "Datos de contenedores, Docker o WSL.",
            "Eliminarla puede borrar imágenes, contenedores o distribuciones de Linux. Use las herramientas oficiales.",
            category,
        )

    if lower_name in VM_DIR_NAMES:
        return CandidateSpec(
            path, name, size, True, "amarillo",
            "Carpeta de máquinas virtuales.",
            "Puede contener sistemas virtuales completos. Elimínelos desde el programa de virtualización.",
            "maquinas_virtuales",
        )

    if lower_name in GAME_DIR_NAMES:
        return CandidateSpec(
            path, name, size, True, "amarillo",
            "Carpeta de videojuegos instalados.",
            "No elimine archivos manualmente. Use el cliente oficial para desinstalar el juego.",
            "videojuegos",
        )

    if lower_name == "downloads" and size >= 5 * 1024 * 1024 * 1024:
        return CandidateSpec(
            path, name, size, True, "amarillo",
            "Carpeta de descargas de gran tamaño.",
            "Contiene archivos personales. Revise su contenido y seleccione únicamente lo que no necesite.",
            "otros",
        )

    return None


def special_components(roots: list[str]) -> list[CandidateSpec]:
    """Componentes de Windows que se muestran solo con fines informativos."""
    components: list[CandidateSpec] = []
    seen: set[str] = set()
    for root in roots:
        drive = os.path.splitdrive(normalize_path(root))[0]
        if not drive:
            continue
        drive_root = drive + "\\"
        for special_name, description in (
            ("pagefile.sys", "Archivo de paginación de Windows"),
            ("hiberfil.sys", "Archivo de hibernación de Windows"),
            ("swapfile.sys", "Archivo de intercambio de Windows"),
        ):
            special_path = str(Path(drive_root) / special_name)
            key = os.path.normcase(special_path)
            if key in seen:
                continue
            if os.path.isfile(special_path):
                seen.add(key)
                try:
                    size = get_allocated_size(special_path, os.path.getsize(special_path))
                except OSError:
                    size = 0
                components.append(
                    CandidateSpec(
                        special_path,
                        special_name,
                        size,
                        False,
                        "rojo",
                        f"{description}.",
                        "Windows lo gestiona y no debe eliminarse desde Detectoom. Utilice Configuración > Sistema > Almacenamiento.",
                        "sistema",
                    )
                )
        windows_old = str(Path(drive_root) / "Windows.old")
        key = os.path.normcase(windows_old)
        if key not in seen and os.path.isdir(windows_old):
            seen.add(key)
            components.append(
                CandidateSpec(
                    windows_old,
                    "Windows.old",
                    0,
                    True,
                    "rojo",
                    "Copia de una instalación anterior de Windows.",
                    "Utilice Configuración > Sistema > Almacenamiento o el Liberador de espacio para retirarla.",
                    "sistema",
                )
            )

        recycle_path = str(Path(drive_root) / "$Recycle.Bin")
        rb_size, rb_items = get_recycle_bin_info(drive_root)
        if rb_items > 0 and os.path.normcase(recycle_path) not in seen:
            components.append(
                CandidateSpec(
                    recycle_path,
                    "Papelera de reciclaje",
                    rb_size,
                    True,
                    "rojo",
                    f"La papelera contiene {rb_items} elementos.",
                    "Ábrala y vacíela desde Windows para liberar realmente el espacio.",
                    "sistema",
                )
            )

    return components


def dedupe_candidates_for_total(candidates: list[CandidateSpec]) -> tuple[int, int, int]:
    """Suma candidatos gestionables sin contar dos veces una carpeta y su contenido."""
    deletable = [c for c in candidates if c.level in {"verde", "amarillo"}]
    dirs = sorted(
        (normalize_path(c.path) for c in deletable if c.is_dir),
        key=len,
    )
    unique_dirs: list[str] = []
    for path in dirs:
        if not any(path_is_within(path, parent) for parent in unique_dirs):
            unique_dirs.append(path)

    total = 0
    green = 0
    yellow = 0
    counted_paths: set[str] = set()
    for candidate in deletable:
        normalized = normalize_path(candidate.path)
        if any(path_is_within(normalized, parent) for parent in unique_dirs):
            if candidate.is_dir and normalized in unique_dirs:
                pass
            else:
                continue
        key = os.path.normcase(normalized)
        if key in counted_paths:
            continue
        counted_paths.add(key)
        total += candidate.size
        if candidate.level == "verde":
            green += candidate.size
        else:
            yellow += candidate.size
    return total, green, yellow


def candidate_display_level(level: str) -> str:
    return {"verde": "BAJO", "amarillo": "REVISAR", "rojo": "PROTEGIDO"}.get(level, level.upper())


def candidate_color(level: str) -> str:
    return {"verde": "#35C98B", "amarillo": "#F4B740", "rojo": "#F05D6B"}.get(level, "#9AA4B2")


def category_label(category: str) -> str:
    return CATEGORY_NAMES.get(category, category_name(category))


__all__ = [
    "CandidateSpec",
    "candidate_for_file",
    "candidate_for_dir",
    "special_components",
    "dedupe_candidates_for_total",
    "candidate_display_level",
    "candidate_color",
    "category_label",
    "category_color",
]

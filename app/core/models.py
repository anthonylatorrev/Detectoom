"""Modelos de datos compartidos por el núcleo, los servicios y la interfaz."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FLAG_HIDDEN = 1
FLAG_SYSTEM = 2
FLAG_REPARSE = 4
FLAG_CLOUD = 8
FLAG_HARDLINK_DUP = 16
FLAG_PROTECTED = 32
FLAG_SENSITIVE = 64
FLAG_INACCESSIBLE = 128


@dataclass(slots=True)
class DriveInfo:
    letter: str
    mountpoint: str
    label: str
    fs: str
    total: int
    used: int
    free: int
    percent: float
    drive_type: int
    is_removable: bool = False

    @property
    def display_name(self) -> str:
        base = f"{self.letter}:"
        return f"{self.label} ({base})" if self.label else f"Unidad local ({base})"

    @property
    def is_fixed(self) -> bool:
        return self.drive_type == 3 and not self.is_removable


@dataclass(slots=True)
class ScanConfig:
    roots: list[str]
    label: str
    mode: str = "location"
    exclusions: list[str] = field(default_factory=list)
    min_large_bytes: int = 100 * 1024 * 1024
    progress_interval: float = 0.25
    scan_id: int = 0


@dataclass(slots=True)
class ScanProgress:
    scan_id: int
    label: str
    current_path: str
    files: int
    dirs: int
    bytes: int
    elapsed: float
    inaccessible: int
    root_index: int
    root_total: int
    phase: str = "scanning"
    cancelled: bool = False


@dataclass(slots=True)
class ScanSummary:
    scan_id: int
    location: str
    roots: list[str]
    mode: str
    total_bytes: int
    alloc_bytes: int
    file_count: int
    dir_count: int
    inaccessible_count: int
    duration: float
    cancelled: bool
    status: str
    recoverable_bytes: int
    used_reported: int
    free_reported: int
    total_disk: int
    categories: dict[str, int]
    started_at: str
    finished_at: str
    mode_label: str = ""


@dataclass(slots=True)
class FileRow:
    id: int
    scan_id: int
    dir_id: int
    dir_path: str
    name: str
    size: int
    alloc_size: int
    mtime: float
    attrs: int
    flags: int
    category: str
    path: str = ""

    def __post_init__(self) -> None:
        if not self.path:
            self.path = f"{self.dir_path}\\{self.name}" if self.dir_path else self.name

    @property
    def is_hidden(self) -> bool:
        return bool(self.flags & FLAG_HIDDEN) or bool(self.attrs & 0x2)

    @property
    def is_system(self) -> bool:
        return bool(self.flags & FLAG_SYSTEM) or bool(self.attrs & 0x4)

    @property
    def is_protected(self) -> bool:
        return bool(self.flags & (FLAG_PROTECTED | FLAG_SENSITIVE))


@dataclass(slots=True)
class DirRow:
    id: int
    scan_id: int
    parent_id: int | None
    path: str
    name: str
    size: int
    alloc_size: int
    file_count: int
    dir_count: int
    mtime: float
    attrs: int
    flags: int
    depth: int = 0

    @property
    def is_hidden(self) -> bool:
        return bool(self.flags & FLAG_HIDDEN) or bool(self.attrs & 0x2)

    @property
    def is_protected(self) -> bool:
        return bool(self.flags & FLAG_PROTECTED)


@dataclass(slots=True)
class CandidateRow:
    id: int
    scan_id: int
    path: str
    name: str
    size: int
    is_dir: bool
    level: str
    reason: str
    consequence: str
    category: str
    deletable: bool

    @property
    def level_label(self) -> str:
        return {"verde": "BAJO", "amarillo": "REVISAR", "rojo": "PROTEGIDO"}.get(self.level, self.level.upper())


@dataclass(slots=True)
class DuplicateFile:
    path: str
    size: int
    mtime: float


@dataclass(slots=True)
class DuplicateGroup:
    size: int
    digest: str
    files: list[DuplicateFile]

    @property
    def recoverable(self) -> int:
        return self.size * max(0, len(self.files) - 1)


@dataclass(slots=True)
class InstalledApp:
    name: str
    publisher: str = ""
    version: str = ""
    install_date: str = ""
    estimated_size: int | None = None
    size_source: str = "desconocido"
    location: str = ""
    display_icon: str = ""
    uninstall_key: str = ""
    hive: str = ""


@dataclass(slots=True)
class DeletionItem:
    path: str
    size: int
    mtime: float
    is_dir: bool = False
    level: str = "amarillo"
    category: str = "otros"
    reason: str = ""
    consequence: str = ""
    file_id: int | None = None
    dir_id: int | None = None


@dataclass(slots=True)
class DeletionOutcome:
    path: str
    size: int
    success: bool
    error: str = ""


@dataclass(slots=True)
class DeletionResult:
    outcomes: list[DeletionOutcome] = field(default_factory=list)
    bytes_sent: int = 0
    recycle_bin_bytes: int = 0
    recycle_bin_items: int = 0
    scan_id: int | None = None

    @property
    def success_count(self) -> int:
        return sum(1 for item in self.outcomes if item.success)

    @property
    def failure_count(self) -> int:
        return sum(1 for item in self.outcomes if not item.success)


CATEGORY_NAMES: dict[str, str] = {
    "videos": "Videos",
    "imagenes": "Imágenes",
    "musica": "Música y audio",
    "documentos": "Documentos",
    "comprimidos": "Archivos comprimidos",
    "instaladores": "Instaladores",
    "aplicaciones": "Aplicaciones y sus datos",
    "temporales": "Archivos temporales",
    "caches": "Cachés",
    "maquinas_virtuales": "Máquinas virtuales",
    "videojuegos": "Videojuegos",
    "sistema": "Archivos del sistema",
    "otros": "Otros archivos",
    "no_identificado": "Espacio no identificado",
}

CATEGORY_COLORS: dict[str, str] = {
    "videos": "#F26D6D",
    "imagenes": "#FFB454",
    "musica": "#B58CFF",
    "documentos": "#6CA8FF",
    "comprimidos": "#F7C948",
    "instaladores": "#62D6B4",
    "aplicaciones": "#53B7E8",
    "temporales": "#9AA4B2",
    "caches": "#8D7CF6",
    "maquinas_virtuales": "#E06CB4",
    "videojuegos": "#67C77A",
    "sistema": "#7C8798",
    "otros": "#5C677D",
    "no_identificado": "#3C4454",
}

LEVEL_COLORS: dict[str, str] = {
    "verde": "#35C98B",
    "amarillo": "#F4B740",
    "rojo": "#F05D6B",
}

AnyDict = dict[str, Any]

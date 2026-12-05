"""Pruebas de núcleo: escáner, base de datos, duplicados, protección y borrado seguro."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from app.core.classifier import classify_file
from app.core.duplicates import DuplicateFinder
from app.core.models import DeletionItem
from app.core.protection import can_delete, is_protected_path
from app.core.scanner import RecursiveScanner
from app.core.models import ScanConfig
from app.database.db import Database
from app.services.deletion_service import delete_items

ROOT = Path(__file__).resolve().parent
TEST_ROOT = ROOT / "_tmp_core"


def write_file(path: Path, size: int, byte: bytes = b"A") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(byte * size)


class CoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        shutil.rmtree(TEST_ROOT, ignore_errors=True)
        TEST_ROOT.mkdir(parents=True)
        cls.scan_root = TEST_ROOT / "Arbol"
        write_file(cls.scan_root / "grande.bin", 1024 * 1024, b"A")
        write_file(cls.scan_root / "sub" / "medio.bin", 2 * 1024 * 1024, b"B")
        write_file(cls.scan_root / "sub" / "deep" / "video.mp4", 3 * 1024 * 1024, b"C")
        write_file(cls.scan_root / "Cache" / "cache.bin", 512 * 1024, b"D")
        write_file(cls.scan_root / "node_modules" / "dep.js", 256 * 1024, b"E")
        write_file(cls.scan_root / "duplicados" / "uno.txt", 200 * 1024, b"Z")
        write_file(cls.scan_root / "duplicados" / "dos.txt", 200 * 1024, b"Z")
        write_file(cls.scan_root / "duplicados" / "tres.txt", 200 * 1024, b"Y")
        cls.db_path = TEST_ROOT / "test.db"
        cls.db = Database(cls.db_path)
        cls.scan_id = cls.db.create_scan("Árbol de prueba", [str(cls.scan_root)], "location")
        config = ScanConfig(
            roots=[str(cls.scan_root)],
            label="Árbol de prueba",
            mode="location",
            scan_id=cls.scan_id,
        )
        cls.progress_updates = []
        scanner = RecursiveScanner(
            config,
            str(cls.db_path),
            progress_callback=cls.progress_updates.append,
        )
        scanner.run()
        cls.summary = cls.db.get_summary(cls.scan_id)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()
        shutil.rmtree(TEST_ROOT, ignore_errors=True)

    def test_totals_exactos(self) -> None:
        expected = (
            1 * 1024 * 1024
            + 2 * 1024 * 1024
            + 3 * 1024 * 1024
            + 512 * 1024
            + 256 * 1024
            + 3 * 200 * 1024
        )
        self.assertIsNotNone(self.summary)
        self.assertEqual(self.summary.total_bytes, expected)
        self.assertEqual(self.summary.file_count, 8)
        self.assertEqual(self.summary.dir_count, 6)
        self.assertEqual(self.summary.status, "completado")
        self.assertTrue(self.progress_updates)

    def test_archivo_y_carpeta_mas_pesados(self) -> None:
        top_file = self.db.get_largest_file(self.scan_id)
        self.assertIsNotNone(top_file)
        self.assertEqual(top_file.name, "video.mp4")
        self.assertEqual(top_file.size, 3 * 1024 * 1024)
        top_dir = self.db.get_largest_dir(self.scan_id)
        self.assertIsNotNone(top_dir)
        self.assertEqual(top_dir.name, "sub")
        self.assertEqual(top_dir.size, 5 * 1024 * 1024)

    def test_categorias_y_dedupe(self) -> None:
        categories = self.db.get_categories(self.scan_id)
        self.assertEqual(categories.get("videos"), 3 * 1024 * 1024)
        self.assertEqual(categories.get("caches"), 512 * 1024)
        recoverable, green, yellow = self.db.get_recoverable_summary(self.scan_id)
        self.assertGreaterEqual(recoverable, (512 + 256) * 1024)
        self.assertGreaterEqual(green, (512 + 256) * 1024)
        self.assertEqual(yellow, 0)

    def test_clasificacion(self) -> None:
        self.assertEqual(classify_file(r"C:\x\pelicula.mp4"), "videos")
        self.assertEqual(classify_file(r"C:\x\foto.jpg"), "imagenes")
        self.assertEqual(classify_file(r"C:\x\cancion.mp3"), "musica")
        self.assertEqual(classify_file(r"C:\x\documento.pdf"), "documentos")
        self.assertEqual(classify_file(r"C:\x\archivo.7z"), "comprimidos")
        self.assertEqual(classify_file(r"C:\x\setup.msi"), "instaladores")
        self.assertEqual(classify_file(r"C:\Users\u\AppData\Local\Temp\a.bin"), "temporales")
        self.assertEqual(classify_file(r"C:\Users\u\AppData\Local\App\Cache\a.bin"), "caches")

    def test_duplicados_y_enlaces_fisicos(self) -> None:
        hardlink = TEST_ROOT / "Arbol" / "duplicados" / "enlace.txt"
        try:
            os.link(TEST_ROOT / "Arbol" / "duplicados" / "uno.txt", hardlink)
        except OSError:
            hardlink = None
        finder = DuplicateFinder([str(TEST_ROOT / "Arbol")], 1024)
        groups = finder.run()
        found = [g for g in groups if g.size == 200 * 1024]
        self.assertTrue(found)
        paths = {os.path.normcase(f.path) for f in found[0].files}
        uno = os.path.normcase(str(TEST_ROOT / "Arbol" / "duplicados" / "uno.txt"))
        enlace = os.path.normcase(str(hardlink)) if hardlink else ""
        self.assertTrue(uno in paths or enlace in paths)
        self.assertIn(os.path.normcase(str(TEST_ROOT / "Arbol" / "duplicados" / "dos.txt")), paths)
        if hardlink:
            self.assertFalse(uno in paths and enlace in paths)

    def test_protecciones(self) -> None:
        self.assertTrue(is_protected_path(r"C:\Windows\System32\drivers\etc\hosts"))
        self.assertTrue(is_protected_path("C:\\"))
        self.assertFalse(can_delete(r"C:\Windows\notepad.exe")[0])
        ok, _ = can_delete(str(self.scan_root / "grande.bin"))
        self.assertTrue(ok)

    def test_historial_y_comparacion(self) -> None:
        scans = self.db.list_scans()
        self.assertGreaterEqual(len(scans), 1)
        found = [s for s in scans if s["id"] == self.scan_id]
        self.assertEqual(found[0]["location"], "Árbol de prueba")
        self.assertGreaterEqual(self.db.count_scans(), 1)

    def test_borrado_seguro_de_archivo_de_prueba(self) -> None:
        delete_root = TEST_ROOT / "Borrado"
        target = delete_root / "temporal_prueba.bin"
        write_file(target, 128 * 1024, b"Q")
        db_path = TEST_ROOT / "delete.db"
        db = Database(db_path)
        try:
            scan_id = db.create_scan("Borrado", [str(delete_root)], "location")
            RecursiveScanner(
                ScanConfig(roots=[str(delete_root)], label="Borrado", scan_id=scan_id),
                str(db_path),
            ).run()
            before_total = db.get_summary(scan_id).total_bytes
            item = DeletionItem(
                path=str(target),
                size=target.stat().st_size,
                mtime=target.stat().st_mtime,
                is_dir=False,
                level="amarillo",
            )
            result = delete_items(db, scan_id, [item])
            self.assertEqual(result.success_count, 1, [o.error for o in result.outcomes])
            self.assertFalse(target.exists())
            self.assertGreater(result.bytes_sent, 0)
            after_total = db.get_summary(scan_id).total_bytes
            self.assertLess(after_total, before_total)
        finally:
            db.close()

    def test_borrado_rechaza_rutas_protegidas(self) -> None:
        item = DeletionItem(path=r"C:\Windows\notepad.exe", size=1, mtime=0, is_dir=False)
        result = delete_items(self.db, self.scan_id, [item])
        self.assertEqual(result.success_count, 0)
        self.assertTrue(result.outcomes[0].error)

    def test_cancelacion(self) -> None:
        db_path = TEST_ROOT / "cancel.db"
        db = Database(db_path)
        scan_id = db.create_scan("cancel", [str(self.scan_root)], "location")
        scanner = RecursiveScanner(
            ScanConfig(roots=[str(self.scan_root)], label="cancel", scan_id=scan_id),
            str(db_path),
            cancel_check=lambda: True,
        )
        scanner.run()
        summary = db.get_summary(scan_id)
        self.assertTrue(summary.cancelled)
        self.assertEqual(summary.status, "cancelado")
        db.close()


if __name__ == "__main__":
    unittest.main()

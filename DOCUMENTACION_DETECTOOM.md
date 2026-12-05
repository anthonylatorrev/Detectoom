# Detectoom: documentación del proyecto y hoja de ruta

**Fecha de cierre de la versión documentada:** 5 de diciembre de 2026  
**Versión:** 1.0.0  
**Plataforma objetivo:** Windows 10/11 de 64 bits  
**Estado:** aplicación de escritorio funcional, compilada y validada; pendiente de productización para distribución masiva.

---

## 1. Resumen ejecutivo

Detectoom es una aplicación de escritorio local para Windows que analiza el almacenamiento, explica qué archivos y carpetas ocupan más espacio y permite realizar limpiezas seguras enviando elementos a la papelera de reciclaje.

El producto quedó implementado de extremo a extremo:

- Análisis recursivo de carpetas y unidades con progreso y cancelación.
- Índice local en SQLite para consultar grandes volúmenes sin cargar todo en memoria.
- Vista general con métricas, categorías, estado del disco y comparativa histórica.
- Explorador jerárquico, archivos grandes, aplicaciones instaladas y oportunidades de limpieza.
- Detección de duplicados por tamaño, hash parcial y SHA-256 completo.
- Historial de análisis, comparativas y registro de eliminaciones.
- Preferencias persistentes, temas oscuro/claro y exclusiones.
- Protección de rutas críticas y borrado exclusivamente recuperable.
- Ejecutable `onefile` con icono, metadatos de versión y recursos incluidos.

El ejecutable final fue compilado y verificado con pruebas de núcleo, smoke tests de interfaz, arranque real, autoanálisis y comprobación de metadatos.

---

## 2. Entregable actual

| Concepto | Valor |
|---|---|
| Ejecutable | `C:\Proyectos\python-tom\Detectoom\dist\Detectoom.exe` |
| Tamaño | 40.464.291 bytes (~40,5 MB) |
| Versión | 1.0.0 |
| Producto | Detectoom |
| Descripción | Detectoom - Descubre qué ocupa tu espacio |
| Compilación | 5 de diciembre de 2026, 17:19:47 |
| SHA-256 | `E95168A5E3A3D9189BB3BA65073EC2B533A84E540DEA02EAB0CBDF0C9032E1D4` |
| Modo de empaquetado | PyInstaller `onefile`, ventana sin consola |
| Icono | `assets/icons/detectoom.ico` |
| Metadatos | `version_info.txt` |

Verificación del hash:

```powershell
Get-FileHash .\dist\Detectoom.exe -Algorithm SHA256
```

> El hash corresponde a la compilación indicada. Cualquier cambio de código o recompilación genera un hash distinto.

---

## 3. Objetivo del producto

Detectoom busca responder tres preguntas con claridad:

1. **¿Qué ocupa mi espacio?**
2. **¿Qué puedo limpiar sin romper Windows o perder datos importantes?**
3. **¿Qué cambió desde el análisis anterior?**

La propuesta se apoya en cuatro principios:

- **Local:** no hay cuentas, telemetría ni envío de datos a internet.
- **Seguro:** el borrado usa la papelera de reciclaje y valida el estado actual del elemento.
- **Explicable:** cada oportunidad de limpieza muestra motivo, consecuencia y nivel de riesgo.
- **Recuperable:** se conserva historial de análisis y de eliminaciones.

---

## 4. Funcionalidades implementadas

### 4.1 Inicio o panel general

- Espacio total indexado y cantidad de archivos/carpetas.
- Categorías de contenido con tamaño y color.
- Información del disco principal: usado, libre y capacidad.
- Comparativa con el análisis anterior cuando existe.
- Accesos rápidos a exploración, limpieza, archivos grandes y duplicados.
- Estado del último análisis y del análisis en curso.

### 4.2 Explorador

- Navegación jerárquica por carpetas y archivos del análisis actual.
- Ruta actual, navegación atrás y subida de nivel.
- Búsqueda dentro de la carpeta.
- Ordenación por tamaño, nombre, fecha y tipo.
- Panel de detalles con acciones seguras.
- Apertura de carpeta contenedora y propiedades del elemento.
- Borrado recuperable con confirmación.

### 4.3 Archivos grandes

- Filtros por tamaño mínimo, categoría, fecha y ubicación.
- Búsqueda por nombre.
- Ordenación por tamaño, nombre y fecha.
- Selección múltiple y borrado seguro.
- Acceso a la carpeta contenedora.

### 4.4 Aplicaciones instaladas

- Lectura de aplicaciones desde el registro de Windows:
  - `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
  - `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall`
  - `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
- Nombre, editor, versión, fecha de instalación y ubicación.
- Tamaño reportado por el registro cuando está disponible.
- Estimación del tamaño real de carpetas instaladas mediante recorrido asíncrono.
- Cancelación de la estimación y caché de resultados en SQLite.
- Apertura de la ubicación de instalación.

### 4.5 Limpieza

- Oportunidades agrupadas por nivel de riesgo:
  - **BAJO / verde:** temporales, cachés y metadatos regenerables.
  - **REVISAR / amarillo:** instaladores, comprimidos, videos, juegos, máquinas virtuales, descargas antiguas y archivos personales de gran tamaño.
  - **PROTEGIDO / rojo:** componentes de Windows y rutas críticas.
- Explicación de motivo y consecuencia para cada elemento.
- Selección manual; los elementos personales no se seleccionan automáticamente.
- Deduplicación de totales para no contar una carpeta y su contenido dos veces.
- Confirmación obligatoria antes de borrar.
- Registro de la eliminación en el historial.

### 4.6 Duplicados

- Búsqueda desde el análisis actual o desde una carpeta elegida.
- Tamaño mínimo configurable.
- Fase de descubrimiento y fase de hash con progreso.
- Verificación en tres niveles:
  1. Tamaño.
  2. Hash parcial de inicio y final.
  3. SHA-256 completo.
- Exclusión de enlaces simbólicos, puntos de reanálisis, archivos en la nube y enlaces físicos duplicados.
- Agrupación por contenido real.
- Selección de copias adicionales conservando siempre al menos una.
- Borrado recuperable y refresco inmediato de resultados.

### 4.7 Historial

- Lista de análisis con fecha, ubicación, tamaño, archivos, estado y duración.
- Comparativa entre análisis.
- Carga de un análisis anterior para volver a explorarlo.
- Registro de eliminaciones con éxito/error y tamaño.
- Eliminación de un análisis del historial.
- Borrado total del historial con protección contra análisis en curso.

### 4.8 Configuración

- Tema oscuro/claro aplicado al instante.
- Autoanálisis al iniciar.
- Tamaño mínimo para archivos grandes.
- Mostrar u ocultar archivos ocultos.
- Historial máximo de análisis.
- Lista de carpetas excluidas del análisis.
- Confirmación de borrado y protección de rutas críticas bloqueadas como obligatorias.
- Acceso a carpeta de datos, caché, logs, base de datos y papelera de reciclaje.
- Restablecimiento de preferencias conservando geometría de ventana e historial de primera ejecución.

---

## 5. Arquitectura

### 5.1 Estructura del repositorio

```text
Detectoom/
├── app/
│   ├── core/
│   │   ├── apps.py              Registro de Windows y estimación de tamaños
│   │   ├── classifier.py        Clasificación de archivos por extensión y ruta
│   │   ├── cleanup.py           Oportunidades de limpieza y riesgos
│   │   ├── duplicates.py        Detección de duplicados y worker Qt
│   │   ├── models.py            Dataclasses y constantes compartidas
│   │   ├── protection.py        Rutas críticas y validación de borrado
│   │   ├── scanner.py           Motor de análisis recursivo
│   │   └── treemap.py           Algoritmo squarified sin dependencia de Qt
│   ├── database/
│   │   └── db.py                Esquema SQLite, consultas y escritura por lotes
│   ├── services/
│   │   ├── deletion_service.py  Envío a papelera y actualización del índice
│   │   ├── disk_info.py         Información de unidades
│   │   ├── logging_service.py   Log rotativo local
│   │   ├── scan_manager.py      Coordinación de escaneo en segundo plano
│   │   └── settings.py          Configuración JSON persistente
│   ├── ui/
│   │   ├── delete_flow.py       Confirmación y borrado con UI
│   │   ├── dialogs.py           Diálogos de análisis y detalles
│   │   ├── icons.py             Carga de SVG/ICO desde recursos
│   │   ├── main_window.py       Ventana principal y navegación
│   │   ├── scan_banner.py       Aviso de progreso y cancelación
│   │   ├── sidebar.py           Navegación lateral
│   │   ├── theme.py             Tokens y estilos oscuro/claro
│   │   ├── toast.py             Notificaciones animadas
│   │   ├── widgets/             Tablas, tarjetas, gráficos y treemap
│   │   └── ...
│   ├── utils/
│   │   ├── formatting.py        Formato de bytes, fechas y rutas
│   │   ├── paths.py             Rutas de datos, recursos y normalización
│   │   └── winapi.py            APIs de Windows, papelera y atributos
│   ├── version.py               Identidad y versión de la aplicación
│   └── views/
│       ├── apps.py
│       ├── cleanup.py
│       ├── dashboard.py
│       ├── duplicates.py
│       ├── explorer.py
│       ├── history.py
│       ├── large_files.py
│       └── settings.py
├── assets/
│   └── icons/                   Iconos SVG, ICO y PNG
├── tests/
│   └── test_core.py             Pruebas del núcleo
├── tools/
│   └── make_assets.py           Generación de recursos
├── build.bat                    Compilación reproducible
├── Detectoom.spec               Configuración de PyInstaller
├── version_info.txt             Metadatos del EXE
├── requirements.txt             Dependencias fijadas
├── README.md                    Documentación de uso rápido
└── main.py                      Punto de entrada
```

### 5.2 Flujo de análisis

```text
MainWindow
  └── ScanManager.start_scan()
        ├── Database.create_scan()
        ├── SettingsService.excluded_paths
        └── ScanWorker (QThread)
              └── RecursiveScanner
                    ├── os.scandir / os.stat
                    ├── clasificación y protección
                    ├── ScanWriter
                    │     └── conexión SQLite propia en WAL
                    └── señales de progreso
                          └── ScanBanner / UI
```

Decisiones relevantes:

- El escaneo corre en un `QThread`; la interfaz permanece usable.
- El escáner escribe con una conexión SQLite independiente para no compartir conexión entre hilos.
- SQLite usa `WAL`, `busy_timeout`, caché acotada y `temp_store=FILE`.
- El progreso se emite como máximo cuatro veces por segundo para no saturar el hilo de UI.
- El análisis se puede cancelar; se conservan resultados parciales con estado `cancelado`.
- Los enlaces físicos se cuentan una sola vez mediante `(st_dev, st_ino)`.
- Los puntos de reanálisis y archivos en la nube se omiten o se contabilizan de forma segura.
- El tamaño asignado en disco se consulta para archivos grandes, comprimidos o dispersos; si falla, se usa el tamaño lógico.

### 5.3 Flujo de duplicados

```text
DuplicatesPage
  └── DuplicateWorker (QThread)
        └── DuplicateFinder
              ├── recorrido de raíces y exclusiones
              ├── staging SQLite temporal en cache/
              ├── agrupación por tamaño
              ├── hash parcial (primer y último bloque)
              └── SHA-256 completo
                    └── DuplicateGroup[]
```

El staging temporal evita mantener en memoria la lista completa de archivos y se elimina al terminar o cancelar.

### 5.4 Flujo de borrado

```text
UI (confirmación obligatoria)
  └── delete_items()
        ├── can_delete(): ruta, protección y existencia
        ├── os.stat(): tipo, tamaño, fecha y atributos actuales
        ├── rechazo de reanálisis y archivos en la nube
        ├── validación contra el snapshot del análisis
        ├── send2trash()
        ├── Database.apply_deletions()
        └── Database.record_deletions()
```

La validación reduce el riesgo de eliminar un elemento que cambió después del análisis. No elimina por completo una condición de carrera TOCTOU, pero impede los casos habituales: ruta sustituida, cambio de tipo, tamaño o fecha.

### 5.5 Base de datos

Tablas principales:

| Tabla | Contenido |
|---|---|
| `scans` | Metadatos y totales de cada análisis |
| `dirs` | Árbol de carpetas y tamaños acumulados |
| `files` | Archivos indexados con categoría, flags y tamaños |
| `candidates` | Oportunidades de limpieza con riesgo y explicación |
| `inaccessible` | Rutas no accesibles, limitadas a 5.000 filas por análisis |
| `deletions` | Registro de eliminaciones por lote |
| `app_estimates` | Caché de tamaños estimados de aplicaciones |

Índices relevantes:

- `dirs(scan_id, parent_id)`
- `dirs(scan_id, size DESC)`
- `dirs(scan_id, path)`
- `files(scan_id, dir_id)`
- `files(scan_id, size DESC)`
- `files(scan_id, category, size DESC)`
- `files(scan_id, name)`
- `candidates(scan_id, level, size DESC)`
- `deletions(scan_id, timestamp DESC)`

La aplicación conserva por defecto los últimos 10 análisis y los recorta al iniciar uno nuevo según la preferencia `max_history`.

### 5.6 Preferencias y datos locales

```text
%LOCALAPPDATA%\Detectoom\
├── detectoom.db
├── detectoom.db-wal
├── detectoom.db-shm
├── settings.json
├── cache\
└── logs\
    └── detectoom.log
```

- `settings.json` se escribe de forma atómica mediante archivo temporal y `os.replace`.
- Los ajustes se sanean al cargar y al guardar.
- `confirm_delete` y `protect_critical` siempre se fuerzan a `true`.
- El log rota a los 2 MB con tres copias.
- No hay telemetría, cuentas, servicios externos ni sincronización.

---

## 6. Seguridad implementada

### 6.1 Borrado recuperable

- Todo borrado utiliza `Send2Trash`.
- No existe una ruta alternativa de borrado permanente.
- Si `Send2Trash` falla, el elemento se reporta como fallido y no se intenta otro método.

### 6.2 Validación previa

Antes de enviar un elemento a la papelera se comprueba:

- Que la ruta siga existiendo.
- Que no sea una ruta protegida.
- Que el tipo actual coincida con el del análisis.
- Que el tamaño actual coincida, en archivos.
- Que la fecha de modificación no haya cambiado más allá de una tolerancia de 2 segundos.
- Que no sea un punto de reanálisis.
- Que no sea un archivo solo disponible en la nube.

### 6.3 Rutas protegidas

Se bloquean, entre otras:

- `C:\Windows`
- `C:\Program Files`
- `C:\Program Files (x86)`
- `C:\ProgramData`
- `C:\System Volume Information`
- `C:\$Recycle.Bin`
- `C:\Recovery`
- `C:\Boot`
- `C:\EFI`
- Raíces de unidades.
- Carpetas de credenciales y datos sensibles como `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube`.
- Archivos críticos como `pagefile.sys`, `hiberfil.sys`, `swapfile.sys`, `bootmgr`, `bcd`, `ntuser.dat`, colmenas del registro y datos sensibles de navegadores.
- La propia carpeta de datos de Detectoom.

Las carpetas personales principales pueden explorarse, pero no eliminarse completas; su contenido sí puede gestionarse.

### 6.4 Otras protecciones

- Enlaces simbólicos y puntos de reanálisis no se siguen en el análisis principal.
- Los enlaces físicos no se cuentan dos veces.
- Los archivos en la nube no se descargan ni se eliminan.
- La selección automática de limpieza solo alcanza niveles verdes; los amarillos requieren revisión.
- Las confirmaciones de borrado y la protección crítica están bloqueadas y no pueden desactivarse desde la interfaz ni editando `settings.json`.

### 6.5 Límites de seguridad

Detectoom es una herramienta de análisis y limpieza, no un antivirus ni un sistema de cumplimiento. Sus protecciones son heurísticas basadas en rutas, atributos y nombres conocidos. No sustituyen:

- Las políticas del sistema.
- Copias de seguridad.
- Herramientas oficiales de Windows para componentes del sistema.
- La revisión humana de archivos personales.

---

## 7. Tecnologías y dependencias

| Componente | Versión |
|---|---|
| Python | 3.14.6 en el entorno validado |
| PySide6-Essentials | 6.12.1 |
| psutil | 7.2.2 |
| Send2Trash | 2.2.0 |
| pillow | 13.0.0 |
| PyInstaller | 6.22.3 |

Dependencias de sistema:

- Windows 10/11 de 64 bits.
- Acceso de lectura a las carpetas analizadas.
- No requiere privilegios de administrador para su funcionamiento normal.

---

## 8. Comandos de desarrollo, prueba y compilación

### 8.1 Preparar entorno

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 8.2 Ejecutar desde código

```powershell
.venv\Scripts\python.exe main.py
.venv\Scripts\python.exe main.py --no-autoscan
.venv\Scripts\python.exe main.py --smoke-test
```

También se puede usar:

```powershell
$env:DETECTOOM_NO_AUTOSCAN = "1"
```

### 8.3 Pruebas

```powershell
.venv\Scripts\python.exe -m unittest tests.test_core -v
```

### 8.4 Compilar

```powershell
cmd /c build.bat
```

`build.bat`:

1. Verifica sintaxis con `compileall`.
2. Ejecuta PyInstaller con `--clean`.
3. Comprueba que `dist\Detectoom.exe` exista.
4. Devuelve código de error si algo falla.

### 8.5 Verificar el ejecutable

```powershell
dist\Detectoom.exe --smoke-test
```

Código de salida esperado: `0`.

---

## 9. Validación realizada

### 9.1 Pruebas automatizadas

- `compileall` sobre `app` y `main.py`: correcto.
- `unittest tests.test_core`: **10 pruebas aprobadas**.
- Cobertura funcional de las pruebas:
  - Totales exactos de archivos y carpetas.
  - Archivo y carpeta más pesados.
  - Categorías y resumen recuperable.
  - Clasificación por extensión y ruta.
  - Duplicados y enlaces físicos.
  - Rutas protegidas.
  - Historial y comparación.
  - Borrado seguro de archivo de prueba.
  - Rechazo de borrado en rutas protegidas.
  - Cancelación de análisis.

### 9.2 Smoke tests de interfaz

- Construcción correcta de las ocho vistas:
  - `home`
  - `explorer`
  - `large`
  - `apps`
  - `cleanup`
  - `duplicates`
  - `history`
  - `settings`
- Cambio a tema claro y reconstrucción correcta.
- Conservación de resultados de duplicados y posición del explorador al cambiar de tema.
- Prueba de escaneo asíncrono con progreso.
- Prueba de detección de duplicados desde la UI.
- Prueba de diálogos de confirmación.

### 9.3 Validación del ejecutable final

- `dist\Detectoom.exe --smoke-test`: código de salida `0`.
- Arranque real del EXE con `settings.json` temporal.
- Autoanálisis ejecutado desde el binario congelado:
  - Estado: `completado`.
  - Archivos: `2`.
  - Bytes: `2.297.152`.
- Cierre ordenado con código `0`.
- Metadatos comprobados:
  - `FileVersion=1.0.0`
  - `ProductName=Detectoom`
  - `FileDescription=Detectoom - Descubre qué ocupa tu espacio`

### 9.4 Limitaciones de la validación

- No se realizó una inspección visual manual de capturas por parte del asistente.
- La interfaz se validó mediante ejecución offscreen, arranque real del EXE y pruebas funcionales.
- Antes de una distribución amplia se recomienda una prueba manual en:
  - Windows 10 y Windows 11.
  - Pantallas de 100 %, 125 %, 150 % y 200 % de escala.
  - Equipos sin permisos sobre algunas carpetas.
  - Unidades extraíbles y bibliotecas en la nube.
  - Equipos con un volumen muy alto de archivos.

---

## 10. Correcciones y decisiones relevantes durante el desarrollo

- Se corrigió la animación de los avisos `Toast` para evitar advertencias al desconectar la señal `finished`.
- Se añadieron `Database.list_deletions()` y `Database.count_deletions()` para el historial.
- Se protegió el borrado total del historial mientras hay un análisis en curso.
- Se eliminaron imports no usados.
- Se corrigió el orden de inicialización de metadatos de `QApplication`.
- El cambio de tema reconstruye las páginas para actualizar iconos y estilos; se añadió conservación de estado para duplicados y explorador.
- Se verificó el binario congelado, no solo el código fuente.
- Se documentó la compilación y el uso en `README.md`.

---

## 11. Limitaciones conocidas y deuda técnica

### 11.1 Producto y distribución

- No hay instalador: se distribuye un único EXE.
- No hay firma de código; Windows SmartScreen puede mostrar advertencias.
- No hay actualizador automático.
- No hay licencia definida en el repositorio.
- No hay política de privacidad formal, aunque no se recopilan datos.
- No hay integración con GitHub Releases ni pipeline de CI/CD.
- No hay versión portable separada de la instalada.
- La versión está duplicada manualmente en `app/version.py` y `version_info.txt`.

### 11.2 Rendimiento y escala

- El análisis principal es secuencial por unidad.
- No hay indexación incremental: cada análisis recorre de nuevo la ubicación.
- La tabla de archivos puede volverse pesada en análisis con millones de registros si no se pagina o virtualiza en todos los casos.
- La detección de duplicados requiere leer archivos completos para el SHA-256 final; es intensiva en E/S.
- El tamaño estimado de aplicaciones recorre carpetas y puede ser lento en instalaciones grandes.
- El ejecutable `onefile` se extrae en un directorio temporal al iniciar; el arranque es más lento que un binario `onedir` y puede aumentar falsos positivos de antivirus.

### 11.3 Comportamiento y UX

- Al cambiar de tema se reconstruyen las páginas; solo duplicados y explorador conservan estado específico. Otros filtros pueden restablecerse.
- Al cerrar la aplicación se cancela el análisis en curso; no continúa en segundo plano.
- No hay instancia única; dos ejecuciones pueden competir por la misma base de datos.
- No hay localización a otros idiomas.
- No hay revisión de accesibilidad con lector de pantalla.
- Los errores se registran en local; no existe un paquete de diagnóstico para soporte.
- No hay acciones de desinstalación de aplicaciones desde Detectoom.

### 11.4 Seguridad y datos

- La base de datos local contiene rutas y metadatos sensibles; no está cifrada.
- Las protecciones se basan en rutas y atributos conocidos, no en una base de firmas ni en políticas del sistema.
- La validación previa al borrado reduce el riesgo, pero no elimina por completo las condiciones de carrera.
- No hay elevación de privilegios: algunas rutas quedan inaccesibles y solo se contabilizan.
- No hay verificación de integridad de actualizaciones porque todavía no existen actualizaciones.

### 11.5 Calidad

- Las pruebas automatizadas cubren el núcleo, pero no toda la UI.
- No hay pruebas E2E automatizadas del binario final dentro de CI.
- No hay medición de cobertura.
- No hay benchmarks reproducibles de velocidad de análisis, RAM o tamaño de base de datos.
- No hay telemetría opt-in ni métricas de fallos; la decisión de privacidad local es deliberada.

---

## 12. Recomendaciones

### 12.1 Prioridad alta: productización

1. **Crear un instalador** con Inno Setup, WiX o MSIX:
   - Acceso directo en inicio.
   - Entrada en “Aplicaciones instaladas”.
   - Desinstalador.
   - Actualización limpia sobre versiones anteriores.
2. **Firmar el ejecutable con Authenticode** para reducir advertencias de SmartScreen.
3. **Automatizar compilación y pruebas** en GitHub Actions con runner Windows:
   - Instalar dependencias.
   - Ejecutar `unittest`.
   - Ejecutar smoke tests de UI.
   - Compilar.
   - Ejecutar `Detectoom.exe --smoke-test`.
   - Publicar artefacto y hash.
4. **Unificar la versión** en una sola fuente y generar `version_info.txt` durante el build.
5. **Añadir instancia única** con `QLockFile` o `QLocalServer` para evitar bases de datos compartidas por error.
6. **Incluir un paquete de diagnóstico** que reúna versión, log reciente y estado del sistema, sin datos personales, para soporte.

### 12.2 Prioridad media: rendimiento y experiencia

7. **Análisis incremental:** reutilizar metadatos de análisis previos y recorrer solo cambios cuando sea posible.
8. **Explorar NTFS/MFT** para indexación rápida en unidades NTFS, manteniendo el recorrido actual como fallback.
9. **Paralelizar el análisis** por unidad o por subárbol con un pool acotado, midiendo impacto en discos mecánicos.
10. **Paginar o virtualizar tablas** con muchos resultados.
11. **Añadir benchmarks** de archivos/segundo, RAM, tiempo de arranque y tamaño de base de datos.
12. **Mejorar la estimación de aplicaciones** con caché, invalidación y reutilización entre análisis.
13. **Conservar más estado de UI** al cambiar de tema y al navegar.
14. **Añadir accesibilidad**: navegación por teclado, nombres accesibles, alto contraste y escalado.
15. **Internacionalizar textos** con Qt Linguist o un sistema de traducciones.
16. **Documentar un modelo de amenazas** y una política de privacidad, aunque no haya telemetría.

### 12.3 Prioridad baja: expansión de producto

17. **Modo portátil** que guarde datos junto al ejecutable.
18. **Programador de análisis** y bandeja del sistema.
19. **Informes exportables** en CSV/JSON/PDF.
20. **Comparación detallada entre análisis** con elementos nuevos, eliminados y modificados.
21. **Reglas de limpieza personalizables** con vista previa y simulación.
22. **Integración con el desinstalador de Windows** para aplicaciones.
23. **Soporte de macOS/Linux** solo si se abstraen las dependencias de Windows; hoy la app es específica de Windows.
24. **Plugins o perfiles de limpieza** para usuarios avanzados y soporte.

---

## 13. Siguiente paso recomendado

El siguiente paso no debería ser añadir más funciones, sino **convertir Detectoom en un producto instalable, firmado y verificable**.

### Objetivo del siguiente sprint

Conseguir que un usuario pueda instalar Detectoom, abrirlo sin advertencias innecesarias, actualizarlo y reportar un problema con información útil.

### Plan concreto propuesto

| Orden | Tarea | Resultado esperado |
|---|---|---|
| 1 | Pipeline de CI en GitHub Actions para Windows | Cada cambio compila y pasa pruebas automáticamente |
| 2 | Smoke test del EXE dentro de CI | Se detectan fallos de empaquetado antes de publicar |
| 3 | Instalador con Inno Setup | Instalación, acceso directo y desinstalación |
| 4 | Firma Authenticode | Menos advertencias de SmartScreen |
| 5 | Versión única generada en build | Sin deriva entre código, metadatos y releases |
| 6 | Instancia única | Evita corrupción por ejecuciones simultáneas |
| 7 | Paquete de diagnóstico local | Soporte más rápido sin telemetría |
| 8 | Checklist de release | Publicación repetible y comprobable |

### Criterios de aceptación del sprint

- `build.bat` o el pipeline genera un instalador y un portable.
- El EXE firmado se ejecuta en Windows 10 y 11.
- `--smoke-test` devuelve `0` en CI.
- El instalador crea y elimina accesos directos correctamente.
- La versión mostrada en el EXE coincide con la del instalador y la del repositorio.
- Un usuario puede instalar, abrir, analizar una carpeta pequeña, borrar un archivo de prueba y desinstalar sin errores.
- Se publica el hash SHA-256 de cada artefacto.

### Por qué este paso primero

- Reduce fricción y desconfianza del usuario final.
- Evita regresiones de empaquetado que hoy se detectan tarde.
- Prepara el terreno para actualizaciones y soporte.
- No requiere reescribir la arquitectura actual.
- Aporta más valor inmediato que añadir nuevas vistas o funciones.

---

## 14. Hoja de ruta de escalado

### Fase 1: estabilización y distribución (0 a 1 mes)

- CI/CD.
- Instalador.
- Firma de código.
- Instancia única.
- Versión única.
- Pruebas del EXE en CI.
- Checklist de release.
- Documento de privacidad y licencia.

**Métrica de salida:** instalación limpia y repetible en Windows 10/11, sin errores de empaquetado.

### Fase 2: rendimiento y calidad (1 a 3 meses)

- Benchmarks de análisis.
- Análisis incremental.
- Paginación/virtualización de tablas.
- Mejoras de cancelación y reanudación.
- Pruebas de UI/E2E.
- Cobertura de pruebas.
- Accesibilidad y escalado.
- Diagnóstico de errores.

**Métrica de salida:** análisis de 1 millón de archivos medido, con consumo de RAM acotado y UI fluida.

### Fase 3: producto y escala (3 a 6 meses)

- Indexación rápida NTFS/MFT.
- Análisis paralelo controlado.
- Informes y exportación.
- Comparativas avanzadas.
- Programación de análisis.
- Bandeja del sistema.
- Actualizaciones automáticas firmadas.
- Canales beta/estable.

**Métrica de salida:** usuarios pueden analizar discos completos con tiempos competitivos y actualizaciones seguras.

### Fase 4: expansión (6 a 12 meses)

- Modo portátil.
- Localización.
- Integración con desinstalación.
- Plugins o perfiles.
- Evaluación de macOS/Linux con una capa de plataforma.
- Posible edición profesional con informes y automatización.

**Métrica de salida:** base de código mantenible en más de un sistema operativo o con extensiones sin romper el núcleo.

---

## 15. Métricas recomendadas para medir el escalado

### Producto

- Instalaciones completadas correctamente.
- Porcentaje de usuarios que completan el primer análisis.
- Tiempo hasta el primer análisis completado.
- Uso de limpieza y duplicados.
- Elementos enviados a papelera frente a elementos restaurados.
- Satisfacción y tickets de soporte por instalación.

### Rendimiento

- Archivos analizados por segundo.
- Tiempo total de análisis por cada 100.000 archivos.
- Memoria máxima durante el análisis.
- Tamaño de la base de datos por millón de archivos.
- Tiempo de arranque en frío y en caliente.
- Tiempo de detección de duplicados por GB.

### Calidad

- Crashes por sesión.
- Errores de empaquetado detectados en CI.
- Cobertura de pruebas del núcleo.
- Tasa de fallos de borrado.
- Tasa de falsos positivos reportados en duplicados.
- Número de rutas inaccesibles por análisis.

### Distribución

- Porcentaje de ejecuciones sin advertencia de SmartScreen.
- Actualizaciones aplicadas correctamente.
- Tiempo medio de resolución de incidencias con el paquete de diagnóstico.
- Versiones activas por canal.

---

## 16. Checklist antes de publicar una versión

- [ ] Actualizar versión en `app/version.py` y `version_info.txt`.
- [ ] Ejecutar `compileall`.
- [ ] Ejecutar todas las pruebas.
- [ ] Probar todas las vistas en tema oscuro y claro.
- [ ] Probar análisis de carpeta pequeña, mediana y grande.
- [ ] Probar cancelación y cierre durante análisis.
- [ ] Probar borrado de archivo de prueba y verificar papelera.
- [ ] Verificar que rutas protegidas siguen bloqueadas.
- [ ] Compilar con `build.bat`.
- [ ] Ejecutar `dist\Detectoom.exe --smoke-test`.
- [ ] Ejecutar autoanálisis con `LOCALAPPDATA` temporal.
- [ ] Verificar metadatos del EXE.
- [ ] Calcular y publicar SHA-256.
- [ ] Firmar el ejecutable y el instalador.
- [ ] Probar instalación, actualización y desinstalación.
- [ ] Revisar logs en busca de errores inesperados.
- [ ] Publicar notas de versión.

---

## 17. Conclusión

Detectoom 1.0.0 ya es una aplicación completa y funcional: analiza, clasifica, explica, permite limpiar de forma recuperable y mantiene historial local. La arquitectura separa núcleo, base de datos, servicios, UI y vistas, lo que permite evolucionar el producto sin rehacerlo.

El mayor salto de valor no está en añadir otra vista, sino en **productizar la distribución y automatizar la calidad**. Un instalador firmado, CI/CD y pruebas del EXE convertirían el proyecto en una aplicación lista para usuarios reales y crearían una base sólida para escalar después en rendimiento, funciones y plataformas.

# Detectoom

**Descubre qué ocupa tu espacio.**

Detectoom es una aplicación de escritorio para Windows que analiza el almacenamiento local, muestra qué archivos y carpetas consumen más espacio y permite realizar limpiezas seguras mediante la papelera de reciclaje. Todo el procesamiento ocurre en el equipo y no se envía información a internet.

## Funciones

- Análisis recursivo de unidades y carpetas con progreso y cancelación.
- Índice local en SQLite para manejar grandes volúmenes sin cargar todo en memoria.
- Inicio con espacio indexado, categorías, disco principal y comparativa con el análisis anterior.
- Explorador jerárquico con búsqueda, ordenación, detalles y borrado recuperable.
- Archivos grandes con filtros por tamaño, categoría, fecha y ubicación.
- Aplicaciones instaladas con estimación del tamaño de sus carpetas.
- Limpieza por niveles de riesgo: seguro, revisar y protegido.
- Duplicados verificados por tamaño y SHA-256, conservando siempre una copia.
- Historial de análisis, comparativas y registro de eliminaciones.
- Temas oscuro y claro, preferencias persistentes y exclusiones de carpetas.
- Protección de rutas críticas y confirmación obligatoria antes de borrar.

## Seguridad

- Los elementos se envían a la papelera de reciclaje con Send2Trash; no se usa borrado permanente.
- Antes de eliminar se comprueba que la ruta, el tipo, el tamaño y la fecha sigan coincidiendo con el análisis.
- Windows, Program Files, ProgramData, raíces de unidades, archivos de sistema y carpetas sensibles están bloqueados.
- No se necesita ejecutar como administrador.
- La protección de rutas críticas y la confirmación de borrado no se pueden desactivar.

## Datos locales

Detectoom guarda su información en:

```text
%LOCALAPPDATA%\Detectoom\
├── detectoom.db
├── settings.json
├── cache\
└── logs\detectoom.log
```

No hay telemetría, cuentas ni conexiones a servicios externos.

## Requisitos de desarrollo

- Windows 10 u 11 de 64 bits.
- Python 3.14 o compatible con las dependencias incluidas.
- Las versiones fijadas están en `requirements.txt`.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Ejecutar desde el código

```powershell
.venv\Scripts\python.exe main.py
```

Opciones útiles:

```powershell
.venv\Scripts\python.exe main.py --no-autoscan
.venv\Scripts\python.exe main.py --smoke-test
```

También se puede definir `DETECTOOM_NO_AUTOSCAN=1` para impedir el análisis automático al iniciar.

## Pruebas

```powershell
.venv\Scripts\python.exe -m unittest tests.test_core -v
```

Las pruebas cubren escaneo, categorías, duplicados, enlaces físicos, protecciones, historial y borrado recuperable.

## Compilar el ejecutable

```powershell
.\build.bat
```

El resultado se genera en:

```text
dist\Detectoom.exe
```

El ejecutable es independiente y se abre con doble clic. Es una compilación de un solo archivo con icono, metadatos de versión y todos los recursos incluidos.

## Estructura

```text
app/
├── core/       Escáner, clasificación, duplicados, limpieza y protecciones
├── database/   Esquema SQLite, consultas y actualización tras borrados
├── services/   Escaneo en segundo plano, borrado, configuración y registro
├── ui/         Ventana principal, temas, diálogos y componentes visuales
├── utils/      Rutas, formato y APIs de Windows
└── views/      Inicio, explorador, archivos, apps, limpieza, duplicados, historial y ajustes
assets/         Iconos y recursos visuales
tests/          Pruebas automatizadas del núcleo
tools/          Generación de recursos
main.py         Punto de entrada
Detectoom.spec  Configuración de PyInstaller
build.bat       Script de compilación
```

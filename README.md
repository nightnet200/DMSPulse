# DMSPulse

Biblioteca local para recopilar, clasificar y encontrar prompts, respuestas y soluciones técnicas.

## Versión

La versión objetivo del producto es **v1.0**. El paquete se identifica actualmente como `1.0.0.dev0` (versión de desarrollo; todavía no es una publicación estable). v1.0 se considerará lista cuando se validen todos los criterios de aceptación, incluida la ejecución de la GUI en Windows 11.

## Requisitos

- Python 3.12 o superior.
- Windows 11 para el uso de escritorio previsto. La capa de datos también se puede probar en otros sistemas.
- SQLite con FTS5 (incluido en el SQLite de Python verificado para este entorno).

## Desarrollo

Instala el proyecto y sus herramientas de prueba con `pip install -e ".[dev]"`. Para preparar el empaquetado instala el extra `packaging` junto con `dev`. Para iniciar la interfaz desde el checkout, ejecuta `python main.py`; también está disponible `python -m dmspulse` o el comando `dmspulse` tras instalar el paquete.

En Windows, `build.ps1` utiliza `DMSPulse.spec` y genera `dist/DMSPulse.exe` como aplicación sin consola. La base de datos y los backups permanecen en la carpeta de datos del usuario, no junto al ejecutable.

Los campos de contenido incluyen corrección ortográfica local en español e inglés: los posibles errores se subrayan y el menú contextual permite aplicar una sugerencia o ignorar una palabra en ese campo. No se envía texto a servicios externos.

Los datos de usuario se guardan fuera del directorio de instalación, bajo `%LOCALAPPDATA%\DMSPulse` en Windows. Para pruebas o ejecución aislada se puede definir `DMSPULSE_DATA_DIR`.

## Estructura

- `src/dmspulse/core/`: persistencia y servicios de aplicación.
- `config/`: valores iniciales editables para preferencias, categorías y clasificación.
- `tests/`: pruebas automatizadas.

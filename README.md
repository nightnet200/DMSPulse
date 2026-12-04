# DMSPulse

Biblioteca local para recopilar, clasificar y encontrar prompts, respuestas y soluciones técnicas.

## Versión

La versión actual del producto es **v2.0**. El paquete se identifica como `2.0.0`.

## Requisitos

- Python 3.12 o superior.
- Windows 11 para el uso de escritorio previsto. La capa de datos también se puede probar en otros sistemas.
- SQLite con FTS5 (incluido en el SQLite de Python verificado para este entorno).

## Desarrollo

Instala el proyecto y sus herramientas de prueba con `pip install -e ".[dev]"`. Para preparar el empaquetado instala el extra `packaging` junto con `dev`. Para iniciar la interfaz desde el checkout sin mostrar una consola, ejecuta `pythonw main.py` (con `python main.py` se abriría una ventana de consola); también está disponible `python -m dmspulse` o el comando `dmspulse` tras instalar el paquete.

En Windows, `build.ps1` crea `output` si hace falta y genera `DMSPulse_v2.0.exe` y `DMSPulse-Setup_v2.0.exe` como artefactos sin consola, con el icono de la aplicación en varios tamaños. El instalador permite elegir la carpeta de destino y crear un acceso directo en el escritorio; también registra el icono para la lista de aplicaciones instaladas. Para actualizar una instalación anterior, ejecuta el nuevo instalador en la misma carpeta. Durante la desinstalación se pregunta por separado si se eliminan o conservan los datos y la configuración; también se quitan los accesos directos y se intenta desanclar DMSPulse de la barra de tareas. Solo se borran los archivos instalados de DMSPulse, no otros archivos que pudiera contener la carpeta de instalación.

El tema predeterminado es oscuro; las preferencias de tema ya guardadas se conservan. Los campos de contenido se revisan automáticamente mientras se escribe, utilizando un diccionario local de castellano: los posibles errores se subrayan y el menú contextual permite aplicar una sugerencia o ignorar una palabra en ese campo. No se envía texto a servicios externos.

Al seleccionar un documento se puede imprimir o exportar a PDF desde los botones de su vista previa.

En la administración de copias de seguridad se pueden seleccionar varias para compartirlas como adjuntos en un borrador del cliente de correo predeterminado de Windows.

Los datos de usuario (base de datos y copias de seguridad) se guardan fuera del directorio de instalación, bajo `%LOCALAPPDATA%\DMSPulse` en Windows. Los archivos editables de configuración se aíslan en `%APPDATA%\DMSPulse\config`. Si ya existía configuración en `%LOCALAPPDATA%\DMSPulse\config`, se copia a la nueva ubicación al iniciar la aplicación. Para pruebas o ejecución aislada se puede definir `DMSPULSE_DATA_DIR`.

## Estructura

- `src/dmspulse/core/`: persistencia y servicios de aplicación.
- `config/`: valores iniciales editables para preferencias, categorías y clasificación.
- `tests/`: pruebas automatizadas.

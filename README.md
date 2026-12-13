# Agrupador y Renombrador de Audios

Aplicación de escritorio en Python (Tkinter) con interfaz gráfica para buscar archivos de audio, copiarlos o moverlos a una carpeta destino, evitar duplicados exactos por contenido (SHA-256), renombrarlos de forma secuencial y generar un CSV de correspondencia con metadatos y duración.

## Características principales

- Copiar o Mover: elegí entre mantener los archivos originales intactos (copiar) o trasladarlos a la carpeta de destino (mover, con confirmación previa).
- Detección de duplicados exactos: calcula el hash SHA-256 por bloques para omitir archivos idénticos sin cargar archivos grandes enteros en memoria.
- Renombrado secuencial configurable: definí el prefijo (ej. audio, track, clase) y la cantidad de dígitos de relleno (001, 0001, etc.).
- Búsqueda recursiva y ordenamiento: incluí o no subcarpetas y ordená por carpeta_y_nombre, nombre_archivo o fecha_modificacion.
- Índice CSV en UTF-8 con BOM: registra orden, estado (copiado, movido, duplicado_omitido, error), nombre nuevo, nombre original, subcarpeta, formato, tamaño en bytes, duración en segundos y formato MM:SS / HH:MM:SS.
- No modifica originales y registra errores: cada archivo se procesa de forma aislada para que un error puntual no detenga el lote.

## Formatos soportados

.mp3, .wav, .ogg, .flac, .m4a, .aac, .wma, .opus, .aiff, .alac

(Para leer duraciones en formatos distintos a .wav, se utiliza mutagen; si no está disponible en ejecución desde fuente, .wav sigue funcionando mediante la librería estándar wave.)

## Uso desde código fuente

bash
pip install mutagen
python agrupar_audios.py

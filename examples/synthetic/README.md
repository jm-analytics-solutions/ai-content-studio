# Demo sintética / Synthetic example

```bat
Diagnosticar.cmd demo --output demo.mp4
Diagnosticar.cmd av validate demo.mp4 --strict
Diagnosticar.cmd av frames demo.mp4 --output demo-frames --fps 1
```

Cross-platform CLI equivalent: `python tools/acs.py demo --output demo.mp4` (tested locally on Windows).

El comando de demostración genera un patrón en movimiento, un panel gráfico de tres etapas y dos tonos con fundidos. Solo usa filtros procedurales de FFmpeg: sin fotos, logos, voces de terceros, fuentes, música de catálogo ni servicios. Produce MP4 vertical, 360×640, 90 fotogramas a 30 FPS, H.264/AAC y tres segundos. Comprueba dimensiones, duración, fotogramas, códecs, decodificación y pico de audio. Rechaza sobrescribir un MP4 existente.

The clip is generated on demand; the repository only carries the recipe, not generated media or third-party assets. The demo proves local encoding and validation, not commercial content quality or GPU qualification.

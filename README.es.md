# AI Content Studio

[English](README.md) · [Novedades de 0.4.0-alpha.2](CHANGELOG.md) · [Licencia](LICENSE)

Convierte tus fotos, vídeos o ideas en un guion, una vista previa y un vídeo final con el asistente de IA que ya usas. Tú decides qué conservar, qué cambiar y cuándo publicar.

## Cómo empezar

Copia este mensaje en tu asistente:

> Revisa e instala AI Content Studio desde https://github.com/jm-analytics-solutions/ai-content-studio. Aprovecha las herramientas que ya tengo. Pregúntame antes de instalar programas adicionales o descargar modelos.

Después, abre una conversación nueva y prueba con algo como esto:

> Tengo seis fotos de un producto. Prepara un vídeo de 15 segundos para Instagram. Enséñame primero el guion y no modifiques mis fotos originales.

Primero revisas el guion. Cuando lo apruebas, Studio puede crear una vista previa. La ves, pides cambios o apruebas la exportación final. **Nada se publica automáticamente.**

## ¿Cómo puedo mejorar el resultado?

No tienes que conocer los nombres de los programas. Cuéntale a tu asistente qué quieres mejorar:

| Si le dices… | Studio puede recomendarte… |
|---|---|
| «La música tapa la voz». | Ajustar el volumen con FFmpeg sin cambiar la voz. |
| «La narración suena monótona». | Probar una frase con la voz actual y, si no basta, evaluar Qwen3-TTS CustomVoice para variar la entonación. |
| «Quiero una voz original para mi nuevo personaje». | Comparar voces locales de Kokoro o evaluar Qwen3-TTS VoiceDesign para crear una voz a partir de una descripción. |
| «Necesito subtítulos». | Comprobar si tienes Whisper y sincronizar el texto con la grabación. |
| «Cambia únicamente el cierre». | Conservar las frases que no cambian y generar el cierre con la receta de voz aprobada. |

Studio revisa qué herramientas encuentra, te explica qué falta y propone una prueba corta antes de instalar nada. **Qwen3-TTS es opcional:** esta versión puede recomendarlo y detectarlo, pero todavía no genera voz con él.

## Si ya lo tienes, ¿cómo lo actualizas?

Puedes pedírselo al asistente:

> Actualiza AI Content Studio a v0.4.0-alpha.2. Revisa cómo está instalado, haz una copia de seguridad de mis datos privados, conserva mis proyectos y comprueba que funciona. No instales herramientas opcionales.

**Si usas Pi** y `pi list` muestra el paquete de GitHub fijado a una versión anterior, guarda una copia de tus datos y de los cambios locales antes de ejecutar:

```sh
pi install git:github.com/jm-analytics-solutions/ai-content-studio@v0.4.0-alpha.2
```

Vuelve a abrir Pi y comprueba la versión con `pi list`. Si lo instalaste desde una carpeta local o un ZIP, sigue la [guía de actualización](INSTALL.md#update-uninstall-and-recovery) para no tener dos copias activas.

## Antes de usarlo

- **Privacidad:** guardar preferencias en tu equipo y compartir información con tu modelo de IA son dos permisos distintos. Ambos están desactivados al empezar. Studio no exige cuentas adicionales.
- **Requisitos:** un asistente de IA y Python 3.13. Para preparar guiones no necesitas programas de vídeo. Para crear vídeos locales se usan FFmpeg, Node.js y HyperFrames. La voz y los subtítulos son opcionales.
- **Versión de prueba:** comprobada con Pi en Windows x64. Falta validar la instalación completa en macOS y Linux y el funcionamiento real en Codex y Claude Code.

[Instalación](INSTALL.md) · [Carpetas y proyectos](docs/workspaces.md) · [Voces y personajes](docs/continuity.md) · [Seguridad](SECURITY.md) · [Contribuir](CONTRIBUTING.md) · [Licencias de terceros](THIRD_PARTY_NOTICES.md)

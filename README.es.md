# AI Content Studio

[![CI](https://github.com/jm-analytics-solutions/ai-content-studio/actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[![Versión](https://img.shields.io/badge/versi%C3%B3n-0.2.0--alpha-orange)](CHANGELOG.md)
[![Licencia: Apache-2.0](https://img.shields.io/badge/licencia-Apache--2.0-blue)](LICENSE)

Plugin de IA adaptativo y open source para investigación comercial, estrategia de contenidos, gestión de marca y producción audiovisual. Local-first, multiagente y eficiente en recursos. [English version](README.md)

Conservas tu agente y tu modelo. El plugin añade un estudio de marketing y creación: investigación con fuentes, memoria de marca que sobrevive entre conversaciones y producción audiovisual local que espera tu aprobación.

## Qué resuelve

- **Repetirte en cada chat.** Memorias privadas por marca (tono, preferencias, correcciones) que se recuperan solo cuando importan, con tu consentimiento.
- **Recomendaciones sin evidencia.** Cada sugerencia llega con fuentes datadas y limitaciones explícitas; las hipótesis se etiquetan como tales.
- **Producción descontrolada.** Nada se renderiza sin aprobar la revisión exacta del guion; nada es final sin aprobar la previa que viste. Publicar sigue siendo decisión tuya.
- **Inflación de herramientas.** Una CLI (biblioteca estándar de Python) más tus runtimes existentes. Sin Docker, sin servicios web, sin bases vectoriales, sin cuentas obligatorias.

**Candidata local 0.3.0-alpha (sin publicar):** [guía de espacios de trabajo](docs/workspaces.md) e [informe de pruebas](docs/candidate-0.3.md). Puedes pedir: «Usa la carpeta que ya tengo y pásame solo la vista previa de cada pieza». No necesitas mover los originales.

## Qué puede hacer

- Investigar fechas comerciales, productos comparables y oportunidades de contenido por mercado, con caché por marca.
- Planificar campañas, guiones y composiciones; seleccionar las mejores fotos/clips automáticamente.
- Producir vídeo vertical local (HyperFrames → MP4 H.264/AAC), voz (Kokoro) y subtítulos (Whisper), además de collages y portadas.
- Aprender tus preferencias creativas por marca, con revisión, corrección y borrado en cualquier momento.
- Funcionar en Agent Pi (verificado), con adaptadores preparados para OpenAI Codex y Claude Code.

## Instalar

Dile a tu agente:

> Instala este plugin: https://github.com/jm-analytics-solutions/ai-content-studio

El agente descarga la copia revisada, detecta su propio cliente y tus herramientas, registra el plugin de forma nativa y ejecuta una prueba local. Se reutilizan tu agente, tu modelo y tus cuentas; solo se te piden autorizaciones reales. Detalles y modo experto: [INSTALL.md](INSTALL.md) (en inglés).

Después, abre un chat:

> Tengo un negocio de regalos personalizados y quiero que me ayudes a crear contenido.

A partir de esa conversación el framework construye el contexto progresivamente; no hace falta completar una configuración extensa antes de empezar.

## Cómo aprende y cómo te protege

Dos consentimientos separados, ambos desactivados por defecto: **aprendizaje local** (datos breves y acotados en un almacén SQLite privado; nunca conversaciones completas ni secretos) y **compartición de contexto** (extractos pertinentes pueden llegar al modelo de tu anfitrión cuando lo pides). Puedes pausar, corregir, exportar o borrar cualquier memoria; lo borrado no reaparece. Las memorias son datos: tu petición actual siempre tiene prioridad. Ver [SECURITY.md](SECURITY.md).

## Requisitos

| Recurso | Mínimo | Recomendado |
|---|---|---|
| RAM | 16 GB | 32 GB (64 GB para trabajo avanzado) |
| CPU | 4 núcleos / 8 hilos | 8 núcleos |
| Disco | SSD, 30 GB libres | 100 GB |
| GPU | Opcional | 6 GB de VRAM o más |
| Internet | Instalación y descargas | No necesaria para el trabajo local |

Windows x64 es la plataforma de piloto verificada. Agentes: **Pi 1.9.1 verificado**; **adaptadores de Codex y Claude Code preparados sin validar en sus clientes reales**; macOS/Linux preparados, no validados. Las pruebas con respuestas fijas validan la infraestructura, no el criterio de un modelo real.

Ningún servicio externo es obligatorio. Notion, Google Drive, vidIQ u otras plataformas son integraciones opcionales propiedad del anfitrión, usadas solo como evidencia de solo lectura cuando ya tienes una conexión autorizada y lo pides expresamente.

## Actualizar y desinstalar

Actualizar: indica a tu agente la nueva versión (o `Actualizar.cmd -Ref vX.Y.Z -Apply` en un checkout Git limpio). Desinstalar: desregístralo de tu agente; las memorias, marcas y proyectos privados se conservan por defecto y pueden borrarse aparte. Guía completa: [INSTALL.md](INSTALL.md#update-uninstall-and-recovery).

## Limitaciones (v0.2.0-alpha)

Pre-lanzamiento: Codex/Claude Code sin verificar en clientes reales; macOS/Linux sin validar; una corrección sobre un vídeo aprobado vuelve a renderizar el clip completo; el aprendizaje cubre un conjunto fijo de temas creativos; el instalador de transcripción de Windows es solo x64; sin codificación GPU por defecto. Detalles en [CHANGELOG.md](CHANGELOG.md).

## Documentación

[Guía de instalación](INSTALL.md) (EN) · [Arquitectura](docs/architecture.md) · [Seguridad](SECURITY.md) · [Contribuir](CONTRIBUTING.md) · [Avisos de terceros](THIRD_PARTY_NOTICES.md) · [Cambios](CHANGELOG.md) · [Licencia](LICENSE)

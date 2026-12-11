# vidIQ opcional (MCP)

Este adaptador describe cómo un agente puede usar vidIQ; AI Content Studio no implementa autenticación ni depende de vidIQ para operar. OAuth, tokens y conexiones permanecen en el agente anfitrión. No se replica `mcp.json` personal.

## Política de activación

- Deshabilitado por defecto; activar solo para un encargo concreto.
- Revisar saldo con `vidiq_balance` (0 créditos/call) antes de una acción de pago.
- Leer el esquema/coste actual de la herramienta justo antes de llamar: los precios y herramientas expuestas pueden cambiar.
- Investigar y generar son operaciones distintas. Toda llamada que gaste créditos requiere aprobación explícita para ese trabajo; no se ejecuta por defecto.
- No ejecutar publicación, programación, respuesta a comentarios, alta/baja/edición de cuentas, conexión OAuth, eliminación o carga. No exponer esas herramientas al adaptador.
- El saldo/analítica propia puede revelar información privada; consultar solo a petición y con la cuenta autorizada.

## Capacidades inspeccionadas

| Necesidad | Herramientas candidatas | Nota/coste visto en esquema |
|---|---|---|
| YouTube: términos, búsquedas, vídeos calientes | `vidiq_keyword_research`, `vidiq_youtube_search`, `vidiq_trending_videos`, `vidiq_outliers` | Keyword/search/outlier: típicamente 5 créditos por llamada; tendencia 5; comprobar esquema live. |
| Competidores YouTube | `vidiq_similar_channels`, `vidiq_list_competitors`, `vidiq_channel_search` | Lista de competidores ya guardados: 0; descubrimiento/búsqueda: 5. |
| TikTok: sonidos y perfil/vídeos públicos | `vidiq_tiktok_trending_sound_search`, `vidiq_tiktok_profile`, `vidiq_tiktok_profile_videos` | Sonidos y perfiles/vídeos: 5 por llamada; descubrimiento de cuenta: 10. |
| Instagram: perfiles y Reels | `vidiq_ig_profile`, `vidiq_ig_profile_reels`, `vidiq_instagram_account_discovery` | Perfil/Reels: 5 por llamada; descubrimiento de cuenta: 10. |
| Tendencias multiplataforma | `vidiq_instagram_tiktok_outlier_search`, `vidiq_trend_categories` | Consulta de outliers 5; explorar categorías 5. |
| Analizar vídeo | `vidiq_video_watch`, `vidiq_watch_shortform_content` | YouTube largo: 25 por vídeo; short-form: 10/call; archivos propios: 5, 10 o 25 según duración/tamaño. |
| Inspeccionar imagen existente | `vidiq_get_images` | 0 créditos; lee thumbnails/imágenes devueltas por herramientas, no crea assets. |
| Voces, modelos, foley | `vidiq_voiceover_list_voices`, `vidiq_generation_models_list`, `vidiq_sound_effect_search` | Catálogo de voces/modelos y búsqueda de efectos: 0. No sintetiza. |
| Crear imagen/thumbnail | `vidiq_image_generate`, `vidiq_generate_thumbnail` | 12 por imagen; 22 por thumbnail. No invocar sin autorización. |
| Voz, música, FX | `vidiq_voiceover_generate`, `vidiq_generate_music`, `vidiq_audio_generate`, `vidiq_sound_effect_generate` | Voz hasta 28/1.000 caracteres; música 25/track (otros modelos varían); FX 2 por cada 3 s iniciados. Clonación de voz: 50/call, requiere consentimiento/derechos. |
| Generar clips/vídeo/composición | `vidiq_generate_clips`, `vidiq_generate_video`, `vidiq_motion_graphics`, `vidiq_compose`, `vidiq_media_upscale` | Clips: 9/min iniciada; motion graphics: 50/call; compose: 1/4 s, mínimo 2; upscale de vídeo 5/s a 2K o 10/s a 4K. Generación de vídeo variable y puede cobrar el preview. |
| Clonar voz / mejorar medios | `vidiq_voiceover_clone`, `vidiq_media_upscale` | Coste alto/variable; consentimiento y derechos explícitos imprescindibles. Bloqueado por defecto. |

Los créditos son unidades de vidIQ, no una tarifa en moneda. Llamadas no facturables igualmente envían datos a un tercero y deben ser pertinentes.

## Diferencia de inventario

La disponibilidad y el coste de las herramientas pueden cambiar: consulta siempre el esquema en vivo antes de llamar. El proveedor usa una allowlist corta y nunca asume que todo el catálogo está habilitado.

## Sin publicación

`providers/vidiq/provider.json` contiene una allowlist de lectura y una lista de generación que necesita aprobación separada. Escritura y publicación están denegadas. Cualquier conector de agente debe aplicar la política en el runtime, no confiar solo en este documento.

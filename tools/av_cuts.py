"""Reviewable jump cuts on a common video-frame / audio-sample timeline."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata

FPS_CHOICES = (24, 25, 30, 50, 60)
SAMPLE_RATE = 48000
MAX_CUTS = 60
# Avoid ordinary words such as “este”, “o sea” or “bueno” by default.
FILLERS = re.compile(r"(?:e{1,5}h{1,4}m{0,4}|e{1,5}m{2,5}|m{2,5}|a{1,5}h{1,4}|u{1,5}h{1,4}m{0,4}|u{1,5}m{1,5})")


def seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Los tiempos deben ser números finitos en segundos, mayores o iguales a cero.")
    return value


def transcript_cuts(raw):
    words = raw.get("words") if isinstance(raw, dict) else raw
    if not isinstance(words, list):
        raise ValueError("Usa el transcript.json por palabra de HyperFrames (lista o campo words).")
    timed = []
    for entry in words:
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            raise ValueError("Cada palabra debe tener text, start y end.")
        start, end = seconds(entry.get("start")), seconds(entry.get("end"))
        if end > start and entry["text"].strip():
            timed.append((start, end, entry["text"].strip()))
    timed.sort()
    result = []
    previous_end = 0
    for i, (start, end, text) in enumerate(timed):
        token = "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))
        token = re.sub(r"^\W+|\W+$", "", token)
        next_start = timed[i + 1][0] if i + 1 < len(timed) else math.inf
        if 0.06 <= end - start <= 2 and FILLERS.fullmatch(token) and start >= previous_end and end <= next_start:
            result.append({"start": start, "end": end, "text": text, "reason": "posible muletilla"})
        previous_end = max(previous_end, end)
    return result


def word_events(raw, triggers, duration, fps):
    """Snap words to presentation frames; preserve gaps, not continuous mouth motion."""
    words = raw.get('words') if isinstance(raw,dict) else raw
    if not isinstance(words,list) or not words or not isinstance(triggers,dict) or not 0<fps<=240:
        raise ValueError('Use word timestamps, trigger map and actual video FPS.')
    duration = seconds(duration)
    frames = []
    previous = 0
    for word in words:
        if not isinstance(word,dict) or not isinstance(word.get('text'),str):
            raise ValueError('Expected timed words.')
        start,end = seconds(word['start']),seconds(word['end'])
        if start<previous or end<=start or end>duration+0.001:
            raise ValueError('Invalid or overlapping word alignment for this track.')
        previous=end
        token=word['text'].strip().casefold().strip('.,!?¿¡:;')
        first,stop=math.ceil(start*fps),math.ceil(end*fps)
        if token and first<stop:
            frames.append((token,first,stop))
    events=[]
    for phrase,effect in triggers.items():
        terms=phrase.casefold().split()
        if not terms or not isinstance(effect,str) or not effect.strip():
            raise ValueError('Specify a word or phrase and a named effect.')
        hits=[i for i in range(len(frames)) if [w[0] for w in frames[i:i+len(terms)]]==terms]
        if not hits:
            raise ValueError(f'Trigger absent from this track: {phrase}')
        events.extend({'effect':effect,'frame':frames[i][1],'end_exclusive':frames[i+len(terms)-1][2]} for i in hits)
    return {'events':sorted(events,key=lambda e:e['frame']), 'speech_frames':[[a,b] for _,a,b in frames],
            'sync':'word windows only; not phonetic lip sync'}


def file_identity(path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def fingerprint(path):
    before = file_identity(path)
    with path.open("rb") as src:
        digest = hashlib.file_digest(src, "sha256").hexdigest()
    if file_identity(path) != before:
        raise ValueError("El vídeo original cambió mientras se leía.")
    return digest, before


def media_timeline(info, fps):
    videos = [s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) != 1:
        raise ValueError("Se necesita un vídeo con una pista de imagen y una de audio. Selecciona las pistas antes de recortar.")
    video, audio = videos[0], audio[0]
    if video.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError("Este recortador no convierte HDR; prepara primero una copia SDR.")
    fmt = info["format"]
    origin = float(fmt.get("start_time", 0))
    if video.get("duration") not in (None, "N/A"):
        duration = float(video["duration"]) + float(video.get("start_time", origin)) - origin
    else:
        duration = float(fmt.get("duration", "nan"))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("FFprobe no pudo determinar la duración del vídeo.")
    return video["index"], audio["index"], duration, round(duration * fps)


def frames_to_cut(cuts, fps, duration, total):
    if not isinstance(cuts, list) or len(cuts) > MAX_CUTS:
        raise ValueError(f"El plan debe contener una lista de hasta {MAX_CUTS} cortes.")
    result = []
    for entry in cuts:
        if not isinstance(entry, dict):
            raise ValueError("Cada corte debe ser un objeto con start y end en segundos.")
        start, end = seconds(entry.get("start")), seconds(entry.get("end"))
        if not start < end <= duration + 0.000001:
            raise ValueError(f"Corte fuera del vídeo o invertido: {start}–{end} s.")
        first, last = round(start * fps), round(end * fps)
        if not first < last <= total:
            raise ValueError(f"El corte {start}–{end} s no contiene un fotograma a {fps} fps.")
        result.append((first, last))
    result.sort()
    if any(b > c for (_, b), (c, _) in zip(result, result[1:])):
        raise ValueError("Hay cortes solapados; combínalos en un solo intervalo.")
    return result


def retained_spans(cuts, total):
    spans = []
    cursor = 0
    for start, end in cuts:
        if start > cursor:
            spans.append((cursor, start))
        cursor = end
    if cursor < total:
        spans.append((cursor, total))
    if not spans:
        raise ValueError("Los cortes dejarían el vídeo vacío.")
    return spans


def filtergraph(video, audio, spans, fps, total):
    samples_per_frame = SAMPLE_RATE // fps
    n = len(spans)
    total_samples = total * samples_per_frame
    graph = [
        f"[0:{video}]fps={fps}:start_time=0,tpad=stop=1:stop_mode=clone,trim=end_frame={total},"
        "pad=ceil(iw/2)*2:ceil(ih/2)*2[vsrc]",
        f"[0:{audio}]aresample={SAMPLE_RATE}:async=1:first_pts=0,apad=whole_len={total_samples},"
        f"atrim=end_sample={total_samples}[asrc]",
    ]
    for kind, splitter in (("v", "split"), ("a", "asplit")):
        if n > 1:
            graph.append(f"[{kind}src]{splitter}={n}" + "".join(f"[{kind}in{i}]" for i in range(n)))
    for i, (start, end) in enumerate(spans):
        v, a = (f"vin{i}", f"ain{i}") if n > 1 else ("vsrc", "asrc")
        graph.extend([
            f"[{v}]trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[v{i}]",
            f"[{a}]atrim=start_sample={start * samples_per_frame}:end_sample={end * samples_per_frame},"
            f"asetpts=PTS-STARTPTS[a{i}]",
        ])
    # Rebuild both clocks from counts after concatenation; no per-segment clock rounding accumulates.
    if n > 1:
        graph.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    v, a = ("vc", "ac") if n > 1 else ("v0", "a0")
    graph.extend([f"[{v}]settb=1/{fps},setpts=N[v]", f"[{a}]asetpts=N/SR/TB[a]"])
    return ";\n".join(graph) + "\n"


def plan(args, probe):
    src = args.video.expanduser().resolve(strict=True)
    out = args.output.expanduser().absolute()
    if out.exists():
        raise FileExistsError(f"El plan ya existe: {out}")
    digest, identity = fingerprint(src)
    _, _, duration, total = media_timeline(probe(src), args.fps)
    cuts = []
    if args.transcript:
        cuts = transcript_cuts(json.loads(args.transcript.read_text(encoding="utf-8-sig")))
        # Do not suggest timings outside the video (a sound track can outlast the image).
        cuts = [c for c in cuts if c["end"] <= duration and round(c["start"] * args.fps) < round(c["end"] * args.fps)]
    for item in args.cut:
        try:
            start, end = map(float, item.split(":"))
        except ValueError as exc:
            raise ValueError("Usa --cut INICIO:FIN en segundos, por ejemplo --cut 1.25:1.55.") from exc
        cuts.append({"start": start, "end": end, "reason": "manual"})
    ranges = frames_to_cut(cuts, args.fps, duration, total)
    retained_spans(ranges, total)
    if file_identity(src) != identity:
        raise ValueError("El vídeo original cambió mientras se preparaba el plan.")
    data = {"version": 1, "source_sha256": digest, "fps": args.fps,
            "source_duration_s": duration, "cuts": sorted(cuts, key=lambda x: x["start"])}
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    return {"plan": str(out), "candidates": len(cuts), "review_required": True, "video_created": False}


def render(args, probe, run, ffmpeg):
    src = args.video.expanduser().resolve(strict=True)
    out = args.output.expanduser().absolute()
    if out.suffix.lower() != ".mp4":
        raise ValueError("La salida de prueba debe tener extensión .mp4.")
    if out.exists():
        raise FileExistsError(f"No se sobrescribe ningún archivo: {out}")
    data = json.loads(args.reviewed_plan.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("fps") not in FPS_CHOICES:
        raise ValueError("Formato del plan no compatible; genera uno con cut-plan.")
    fps = int(data["fps"])
    digest, identity = fingerprint(src)
    if digest != data.get("source_sha256"):
        raise ValueError("El plan se creó para otro vídeo o el original cambió.")
    video, audio, duration, total = media_timeline(probe(src), fps)
    cuts = frames_to_cut(data.get("cuts"), fps, duration, total)
    if not cuts:
        raise ValueError("El plan no contiene cortes. Escucha el original y añade intervalos manuales si corresponde.")
    spans = retained_spans(cuts, total)
    count = sum(end - start for start, end in spans)
    expected = count / fps
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="acs-cut-", dir=out.parent) as tmp:
        partial = Path(tmp) / "result.mp4"
        run([ffmpeg, "-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "1",
             "-copyts", "-start_at_zero", "-i", str(src),
             "-filter_complex", filtergraph(video, audio, spans, fps, total), "-map", "[v]", "-map", "[a]", "-map_metadata", "-1",
             "-map_chapters", "-1", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
             "-fps_mode", "passthrough", "-c:a", "aac", "-b:a", "128k",
             "-movie_timescale", str(SAMPLE_RATE), "-movflags", "+faststart", str(partial)], timeout=args.timeout)
        v, a = probe(partial)["streams"]
        if (v.get("codec_name") != "h264" or a.get("codec_name") != "aac" or int(v.get("nb_frames", 0)) != count
                or any(abs(float(s["duration"]) - expected) > 0.002 or abs(float(s["start_time"])) > 0.002 for s in (v, a))):
            raise RuntimeError("La salida no coincide con la duración y tiempos esperados de audio y vídeo.")
        run([ffmpeg, "-nostdin", "-v", "error", "-xerror", "-i", str(partial), "-f", "null", "-"], timeout=args.timeout)
        if file_identity(src) != identity:
            raise ValueError("El vídeo original cambió durante el recorte; no se entrega la copia.")
        # Exclusive creation also protects against a destination appearing during encode.
        with partial.open("rb") as inp, out.open("xb") as dest:
            try:
                shutil.copyfileobj(inp, dest)
                dest.flush()
            except BaseException:
                dest.close()
                out.unlink()
                raise
    return {"output": str(out), "original_modified": False, "decoded": True, "fps": fps,
            "duration_s": round(expected, 6), "applied_cuts": [{"start": a / fps, "end": b / fps} for a, b in cuts]}

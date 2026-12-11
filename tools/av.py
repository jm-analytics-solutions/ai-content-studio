#!/usr/bin/env python3
"""Local, non-destructive audiovisual utilities with optional HyperFrames integration."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as html_lib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get("AI_CONTENT_STUDIO_ROOT") or os.environ.get("AV_FRAMEWORK_ROOT") or Path(__file__).resolve().parents[1]).expanduser().resolve()
CONFIG_PATH = ROOT / "config.json"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".wma"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS | AUDIO_EXTS


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise RuntimeError(f"Falta la configuración portable: {CONFIG_PATH}")
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    for path in (ROOT / "config.local.json", ROOT / ".local" / "config.json"):
        if path.is_file():
            local = json.loads(path.read_text(encoding="utf-8"))
            for key, value in local.items():
                if key in ("paths", "providers") and isinstance(value, dict):
                    cfg.setdefault(key, {}).update(value)
                else:
                    cfg[key] = value
    return cfg


def configured(name: str, fallback: str | None = None) -> str:
    env_names = {
        "python": "HYPERFRAMES_PYTHON", "whisper_cli": "HYPERFRAMES_WHISPER_PATH",
        "hyperframes_cli": "HYPERFRAMES_CLI_ENTRY", "hyperframes_cache": "HYPERFRAMES_CACHE_DIR",
    }
    val = os.environ.get(env_names.get(name, ""), "") or load_config().get("paths", {}).get(name) or fallback
    if not val:
        candidates = {
            "python": [ROOT / "tools" / ".venv" / "Scripts" / "python.exe", ROOT / "tools" / ".venv" / "bin" / "python", sys.executable],
            "whisper_cli": [ROOT / "bin" / "whisper" / "Release" / "whisper-cli.exe", ROOT / "bin" / "whisper" / "whisper-cli"],
            "hyperframes_cli": [ROOT / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs", ROOT / ".runtime" / "hyperframes" / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"],
            "hyperframes_cache": [Path.home() / ".cache" / "hyperframes"],
            "kokoro_model": [ROOT / "models" / "kokoro" / "kokoro-v1.0.int8.onnx"],
            "kokoro_voices": [ROOT / "models" / "kokoro" / "voices-v1.0.bin"],
        }.get(name, [])
        val = next((str(p) for p in candidates if Path(p).exists()), None)
    if not val:
        raise RuntimeError(f"No está disponible la configuración opcional '{name}'. Define una ruta local o una variable de entorno.")
    path = Path(str(val)).expanduser()
    if not path.is_absolute() and ("/" in str(val) or "\\" in str(val)):
        return str((ROOT / path).resolve())
    return str(path)


def hyperframes_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.update({'HYPERFRAMES_NO_TELEMETRY':'1','DO_NOT_TRACK':'1'})
    for key, target in (("python", "HYPERFRAMES_PYTHON"), ("whisper_cli", "HYPERFRAMES_WHISPER_PATH"), ("hyperframes_cache", "HYPERFRAMES_CACHE_DIR"), ("ffmpeg", "HYPERFRAMES_FFMPEG_PATH"), ("ffprobe", "HYPERFRAMES_FFPROBE_PATH")):
        try:
            value = configured(key, key if key in ("ffmpeg", "ffprobe") else None)
        except RuntimeError:
            continue
        resolved = (shutil.which(value) or value) if key in ("ffmpeg", "ffprobe") else value
        if Path(resolved).is_absolute():
            env[target] = resolved
    return env


def make_output(path: Path, force: bool = False, directory: bool = False) -> Path:
    path = path.expanduser().resolve()
    if path.exists() and not force:
        raise FileExistsError(f"El destino ya existe; no se sobrescribe: {path} (usa --force solo para salidas generadas)")
    if directory:
        path.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def run(cmd: list[str], *, cwd: Path | None = None, timeout: int = 180, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, text=True, capture_output=True, timeout=timeout, errors="replace", check=False)  # returncode inspected below
    except FileNotFoundError as e:
        raise RuntimeError(f"No se encontró el ejecutable '{cmd[0]}'. Comprueba PATH y config.json") from e
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"Tiempo agotado ({timeout}s): {' '.join(cmd[:4])}") from e
    if p.returncode:
        detail = (p.stderr or p.stdout or "sin salida").strip()[-2500:]
        raise RuntimeError(f"El comando falló ({p.returncode}): {' '.join(cmd[:5])}\n{detail}")
    return p


def ffprobe(path: Path) -> dict[str, Any]:
    p = run([configured("ffprobe", "ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], timeout=60)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"FFprobe devolvió JSON inválido para {path}") from e


def emit(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=True, indent=2, default=str))


def cmd_doctor(args: argparse.Namespace) -> None:
    cfg = load_config(); checks = []
    def check(label: str, ok: bool, detail: str, required: bool = True) -> None: checks.append({"check": label, "ok": bool(ok), "required": required, "detail": detail})
    for exe, label in ((configured("ffmpeg", "ffmpeg"), "FFmpeg"), (configured("ffprobe", "ffprobe"), "FFprobe"), ("node", "Node.js")):
        path = shutil.which(exe) if not Path(exe).is_absolute() else (exe if Path(exe).exists() else None)
        check(label, bool(path), path or f"No se localiza {exe}", required=(label != "Node.js"))
    for key in ("python", "whisper_cli", "hyperframes_cli", "kokoro_model", "kokoro_voices"):
        try:
            path = Path(configured(key)); check(key, path.exists(), str(path), required=(key == "python"))
        except RuntimeError as e:
            check(key, False, str(e), required=(key == "python"))
    py = configured("python")
    if Path(py).exists():
        p = run([py, "-c", "import importlib.metadata as m,json; names=['Pillow','numpy','opencv-python-headless','soundfile','kokoro-onnx','yt-dlp','onnxruntime']; print(json.dumps({n:m.version(n) for n in names}))"], timeout=30)
        check("Python imports/dependencies", True, p.stdout.strip())
    w = Path(configured("whisper_cli"))
    if w.exists():
        p = run([str(w), "--help"], timeout=30)
        check("whisper-cli executable", "usage" in (p.stdout + p.stderr).lower() or "options" in (p.stdout + p.stderr).lower(), (p.stdout + p.stderr).splitlines()[0:2])
    hf = Path(configured("hyperframes_cli"))
    if hf.exists():
        env = hyperframes_environment()
        p = run(["node", str(hf), "doctor", "--json"], timeout=100, env=env)
        doc = json.loads(p.stdout)
        check("HyperFrames doctor", bool(doc.get("ok")), {"version": doc.get("_meta", {}).get("version"), "checks": [{"name": x.get("name"), "ok": x.get("ok"), "detail": x.get("detail")} for x in doc.get("checks", []) if x.get("name") in ("whisper-cpp", "TTS (Kokoro)", "FFmpeg", "FFprobe", "Chrome", "Node.js", "Memory", "Disk")]})
    if shutil.which("nvidia-smi"):
        p = run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader"], timeout=15)
        check("NVIDIA GPU", True, p.stdout.strip())
    else: check("NVIDIA GPU", False, "nvidia-smi no disponible; CPU sigue siendo compatible", required=False)
    emit({"framework": cfg.get("name"), "root": str(ROOT), "checks": checks, "ok": all(x["ok"] or not x.get("required", True) for x in checks)})
    if not all(x["ok"] or not x.get("required", True) for x in checks): raise SystemExit(2)


def cmd_campaign(args: argparse.Namespace) -> None:
    brand = re.sub(r"[^a-z0-9-]+", "-", args.brand.lower()).strip("-")
    if not brand: raise ValueError("Identificador de marca vacío")
    slug = re.sub(r"[^a-z0-9-]+", "-", args.name.lower()).strip("-")
    if not slug: raise ValueError("Nombre de campaña vacío")
    base = ROOT / "campaigns" / brand / slug
    if base.exists(): raise FileExistsError(f"La campaña ya existe: {base}")
    for name in ("01_Originales", "02_Guion-y-edicion", "03_Para-revisar", "04_Listo-para-publicar"):
        (base / name).mkdir(parents=True, exist_ok=False)
    payload = {"brand": brand, "campaign": args.name, "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "status": "brief_pending", "approval_required_before_final_render": True, "auto_publish": False}
    (base / "campaign.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (base / "README.md").write_text(f"# {args.name}\n\nMarca: **{brand}**. Estado inicial: brief pendiente.\n\n- 01_Originales: recibe copias de trabajo; conserva aparte los originales.\n- 02_Guion-y-edicion: guion, investigación, selección de tomas y proyecto editable.\n- 03_Para-revisar: previews y exportaciones versionadas.\n- 04_Listo-para-publicar: solo material aprobado; no se publica desde este framework.\n", encoding="utf-8")
    emit({"created": str(base), "files": ["campaign.json", "README.md"], "originals_modified": False})


def media_files(folder: Path) -> list[Path]:
    if not folder.exists() or not folder.is_dir(): raise FileNotFoundError(f"No es una carpeta: {folder}")
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA_EXTS and not any(part.startswith(".") for part in p.parts))


def cmd_inspect(args: argparse.Namespace) -> None:
    folder = Path(args.path).resolve(); results = []; hits = 0
    cache = args.cache
    if cache:
        from studio_memory import connect, now
    for p in media_files(folder):
        key = None
        if cache:
            with p.open('rb') as stream:
                key = 'inspect-v1:' + p.suffix.lower() + ':' + hashlib.file_digest(stream, 'sha256').hexdigest()
            with connect(write=True) as db:
                db.execute('CREATE TABLE IF NOT EXISTS media_cache (key TEXT PRIMARY KEY, payload TEXT NOT NULL, updated TEXT NOT NULL)')
                row = db.execute('SELECT payload FROM media_cache WHERE key=?',(key,)).fetchone()
            if row:
                results.append({'path':str(p)} | json.loads(row['payload'])); hits += 1
                continue
        item: dict[str, Any] = {"bytes": p.stat().st_size, "type": "image" if p.suffix.lower() in IMAGE_EXTS else "video" if p.suffix.lower() in VIDEO_EXTS else "audio"}
        if item["type"] != "image":
            info = ffprobe(p); fmt = info.get("format", {}); item["duration_s"] = float(fmt.get("duration", 0) or 0); item["streams"] = [{k: s.get(k) for k in ("codec_type", "codec_name", "width", "height", "r_frame_rate", "sample_rate", "channels")} for s in info.get("streams", [])]
        else:
            from PIL import Image
            with Image.open(p) as im: item["width"], item["height"], item["format"] = im.width, im.height, im.format
        if cache:
            with connect(write=True) as db:
                db.execute('INSERT OR REPLACE INTO media_cache VALUES (?,?,?)',(key,json.dumps(item),now()))
                db.execute('DELETE FROM media_cache WHERE key IN (SELECT key FROM media_cache ORDER BY updated DESC LIMIT -1 OFFSET 1000)')
        results.append({'path':str(p)} | item)
    emit({"folder": str(folder), "count": len(results), "cache_hits":hits,"files": results})


def cmd_collage(args: argparse.Namespace) -> None:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    folder = Path(args.path).resolve(); files = [p for p in media_files(folder) if p.suffix.lower() in IMAGE_EXTS]
    if not files: raise RuntimeError(f"No se encontraron imágenes en {folder}")
    out = make_output(Path(args.output), args.force); cols = max(1, args.columns); cellw, cellh, labelh, margin = args.cell_width, args.cell_height, 36, 16
    rows = math.ceil(len(files) / cols); canvas = Image.new("RGB", (margin + cols * (cellw + margin), margin + rows * (cellh + labelh + margin)), args.background)
    draw = ImageDraw.Draw(canvas)
    try: font = ImageFont.truetype("arial.ttf", 16)
    except OSError: font = ImageFont.load_default()
    for i, p in enumerate(files):
        with Image.open(p) as original:
            im = ImageOps.exif_transpose(original).convert("RGB"); im.thumbnail((cellw, cellh), Image.Resampling.LANCZOS)
        x = margin + (i % cols) * (cellw + margin); y = margin + (i // cols) * (cellh + labelh + margin)
        px, py = x + (cellw-im.width)//2, y + (cellh-im.height)//2
        canvas.paste(im, (px, py)); draw.text((x, y + cellh + 8), p.name[:52], fill="white", font=font)
    canvas.save(out, quality=92)
    emit({"output": str(out), "items": len(files), "grid": f"{cols}x{rows}", "originals_modified": False})


def cmd_frames(args: argparse.Namespace) -> None:
    src = Path(args.video).resolve()
    if not src.is_file(): raise FileNotFoundError(f"No existe el vídeo: {src}")
    outdir = Path(args.output).resolve()
    if outdir.exists() and any(outdir.iterdir()) and not args.force: raise FileExistsError(f"Carpeta destino no vacía: {outdir}")
    outdir.mkdir(parents=True, exist_ok=True)
    pattern = outdir / "frame_%04d.jpg"
    run([configured("ffmpeg", "ffmpeg"), "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", f"fps={args.fps},scale='min({args.width},iw)':-2", "-q:v", "2", str(pattern)], timeout=args.timeout)
    frames = sorted(outdir.glob("frame_*.jpg"))
    if not frames: raise RuntimeError("FFmpeg terminó sin extraer fotogramas")
    emit({"video": str(src), "output": str(outdir), "frames": len(frames), "fps_sampled": args.fps, "originals_modified": False})


def image_measure(frame):
    import cv2
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    lum = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)[:, :, 2]
    return {"laplacian_variance": round(lap, 2), "mean_luminance": round(float(lum.mean()), 2), "underexposed_pct": round(float((lum < 25).mean()*100), 2), "overexposed_pct": round(float((lum > 245).mean()*100), 2)}


def cmd_quality(args: argparse.Namespace) -> None:
    import cv2
    p = Path(args.path).resolve()
    if not p.is_file(): raise FileNotFoundError(f"No existe el archivo: {p}")
    if p.suffix.lower() in IMAGE_EXTS:
        frame = cv2.imread(str(p))
        if frame is None: raise RuntimeError(f"OpenCV no pudo leer {p}")
        result = image_measure(frame)
    elif p.suffix.lower() in VIDEO_EXTS:
        cap = cv2.VideoCapture(str(p)); fps = cap.get(cv2.CAP_PROP_FPS) or 30; total = cap.get(cv2.CAP_PROP_FRAME_COUNT); duration = total / fps if fps else 0
        results = []
        for sec in [i*args.interval for i in range(max(1, math.ceil(duration/max(args.interval, 0.01))))]:
            cap.set(cv2.CAP_PROP_POS_MSEC, sec*1000); ok, frame = cap.read()
            if ok: results.append({"time_s": round(sec, 3), **image_measure(frame)})
        cap.release()
        if not results: raise RuntimeError("No se pudieron leer fotogramas del vídeo")
        result = {"duration_s": round(duration, 3), "samples": results, "average_laplacian_variance": round(sum(x["laplacian_variance"] for x in results)/len(results), 2), "average_luminance": round(sum(x["mean_luminance"] for x in results)/len(results), 2)}
    else: raise ValueError("El análisis de calidad acepta imagen o vídeo")
    emit({"path": str(p), "metrics": result, "note": "Laplacian variance is a relative blur indicator, not a universal quality score."})


def cmd_duplicates(args: argparse.Namespace) -> None:
    folder = Path(args.path).resolve(); by_hash: dict[str, list[str]] = {}
    for p in folder.rglob("*"):
        if not p.is_file() or any(part.startswith(".") for part in p.parts): continue
        h = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1024*1024), b""): h.update(block)
        by_hash.setdefault(h.hexdigest(), []).append(str(p))
    groups = [{"sha256": h, "files": ps} for h, ps in by_hash.items() if len(ps) > 1]
    emit({"folder": str(folder), "scanned": sum(len(v) for v in by_hash.values()), "duplicate_groups": groups, "deleted": False})


def cmd_select(args: argparse.Namespace) -> None:
    folder = Path(args.path).resolve(); candidates = []
    import cv2
    for p in media_files(folder):
        score = None; detail = {}
        if p.suffix.lower() in IMAGE_EXTS:
            frame = cv2.imread(str(p))
            if frame is not None: detail = image_measure(frame); score = detail["laplacian_variance"] - abs(detail["mean_luminance"]-128)*0.4 - detail["underexposed_pct"]*0.7 - detail["overexposed_pct"]*0.7
        elif p.suffix.lower() in VIDEO_EXTS:
            cap = cv2.VideoCapture(str(p)); fps = cap.get(cv2.CAP_PROP_FPS) or 30; count = cap.get(cv2.CAP_PROP_FRAME_COUNT); duration = count/fps if fps else 0; samples=[]
            for sec in (0.25, duration/2, max(0, duration-0.25)):
                cap.set(cv2.CAP_PROP_POS_MSEC, sec*1000); ok, frame=cap.read()
                if ok: samples.append(image_measure(frame))
            cap.release()
            if samples:
                sharp=sum(x["laplacian_variance"] for x in samples)/len(samples); lum=sum(x["mean_luminance"] for x in samples)/len(samples)
                score=sharp-abs(lum-128)*0.4-sum(x["underexposed_pct"]+x["overexposed_pct"] for x in samples)/len(samples)*0.7
                detail={"duration_s":round(duration,3),"sample_count":len(samples),"average_sharpness":round(sharp,2),"average_luminance":round(lum,2)}
        if score is not None:
            candidates.append({"path":str(p),"score":round(float(score),2),"metrics":detail,"reason":"Automatic shortlist only; confirm content, product fidelity, framing, rights and brand fit manually."})
    candidates.sort(key=lambda x:x["score"],reverse=True)
    out=Path(args.output).resolve(); make_output(out,args.force); out.write_text(json.dumps({"folder":str(folder),"ranking":candidates,"automatic_editing":False},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    emit({"output":str(out),"ranked":len(candidates),"top":candidates[:min(5,len(candidates))]})


def audio_stats(path: Path) -> dict[str, Any]:
    import numpy as np
    import soundfile as sf
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0; rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
    return {"path":str(path),"sample_rate_hz":int(rate),"channels":int(audio.shape[1]),"duration_s":round(len(audio)/rate,3),"peak_dbfs":round(20*math.log10(max(peak,1e-12)),2),"rms_dbfs":round(20*math.log10(max(rms,1e-12)),2),"clipped_samples_pct":round(float(np.mean(np.abs(audio)>=0.999))*100,5)}


def synthesize_one(text: str, voice: str, out: Path, speed: float = 1.0, force: bool = False) -> dict[str, Any]:
    import onnxruntime as ort
    import soundfile as sf
    from kokoro_onnx import Kokoro
    out = make_output(out, force)
    model_path = Path(configured("kokoro_model")); voices_path = Path(configured("kokoro_voices"))
    if not model_path.is_file() or not voices_path.is_file(): raise FileNotFoundError("Kokoro ONNX/voices no disponibles; descarga los recursos oficiales indicados en README.md")
    # Bound CPU concurrency for predictable inference; avoid implicitly selecting a GPU runtime.
    cap = {"low_resource": 2, "advanced": 8}.get(load_config().get("performance_profile"), 4)
    opts = ort.SessionOptions(); opts.intra_op_num_threads = min(cap, os.cpu_count() or 2); opts.inter_op_num_threads = 1; opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
    t0=time.perf_counter(); model=Kokoro.from_session(session,str(voices_path)); samples,rate=model.create(text,voice=voice,speed=speed,lang="es")
    sf.write(out,samples,rate,subtype="PCM_16")
    result=audio_stats(out); result.update({"voice":voice,"language":"es","elapsed_s":round(time.perf_counter()-t0,2),"model":"kokoro-v1.0.int8 (CPU ONNX Runtime)","commercial_license_note":"Kokoro model Apache-2.0; the local phonemizer package is GPLv3 and is not embedded in exported media."})
    return result


def cmd_voice(args: argparse.Namespace) -> None:
    text = args.text if args.text else Path(args.text_file).read_text(encoding="utf-8").strip()
    result=synthesize_one(text,args.voice,Path(args.output),args.speed,args.force)
    emit(result)


def cmd_transcribe(args: argparse.Namespace) -> None:
    src=Path(args.input).resolve()
    if not src.is_file(): raise FileNotFoundError(f"No existe el medio: {src}")
    outdir=Path(args.output_dir).resolve(); outdir.mkdir(parents=True,exist_ok=True)
    expected=[outdir/"transcript.json",outdir/f"{src.stem}.srt",outdir/f"{src.stem}.vtt"]
    existing=[str(p) for p in expected if p.exists()]
    if existing and not args.force: raise FileExistsError("Ya existen artefactos de transcripción: "+", ".join(existing))
    cli=Path(configured("hyperframes_cli")); env=hyperframes_environment()
    cmd=["node",str(cli),"transcribe",str(src),"--dir",str(outdir),"--engine","whisper","--model",args.model]
    if args.language.lower() not in ("auto","detect"): cmd += ["--language",args.language]
    cmd += ["--json"]
    p=run(cmd,timeout=args.timeout,env=env)
    json_candidates=[outdir/"transcript.json",outdir/"transcript"/"transcript.json"]
    transcript=next((x for x in json_candidates if x.exists()),None)
    if not transcript:
        # If CLI JSON emitted structured output, retain it as an artifact without overwriting.
        transcript=outdir/"transcribe-result.json"
        if transcript.exists() and not args.force: raise FileExistsError(f"No se encontró transcript.json y ya existe {transcript}")
        transcript.write_text(p.stdout or "{}",encoding="utf-8")
    sidecars=[]
    for ext in ("srt","vtt"):
        target=outdir/f"{src.stem}.{ext}"
        if target.exists() and not args.force: raise FileExistsError(f"El sidecar ya existe: {target}")
        run(["node",str(cli),"transcribe",str(transcript),"--to",ext,"-o",str(target)],timeout=120,env=env)
        sidecars.append(str(target))
    emit({"input":str(src),"language":args.language,"engine":"whisper.cpp","model":args.model,"transcript_json":str(transcript),"captions":sidecars,"stdout_tail":(p.stdout or "")[-1200:]})


def cmd_subtitles(args: argparse.Namespace) -> None:
    transcript=Path(args.transcript).resolve()
    if not transcript.is_file(): raise FileNotFoundError(f"No existe transcripción: {transcript}")
    outdir=Path(args.output_dir).resolve(); outdir.mkdir(parents=True,exist_ok=True)
    cli=Path(configured("hyperframes_cli")); env=hyperframes_environment()
    outputs=[]
    for requested in args.formats.split(","):
        ext=requested.strip().lower()
        if ext not in ("srt","vtt"): raise ValueError("formatos admitidos: srt,vtt")
        out=outdir/f"{transcript.stem}.{ext}"
        if out.exists() and not args.force: raise FileExistsError(f"Ya existe: {out}")
        run(["node",str(cli),"transcribe",str(transcript),"--to",ext,"-o",str(out)],timeout=120,env=env); outputs.append(str(out))
    emit({"transcript":str(transcript),"outputs":outputs})


def cmd_caption_scene(args: argparse.Namespace) -> None:
    src = Path(args.transcript).resolve(); project = Path(args.project).resolve()
    if not src.is_file(): raise FileNotFoundError(f"No existe el JSON de transcripción: {src}")
    if not (project / "index.html").is_file(): raise FileNotFoundError(f"No es un proyecto HyperFrames: {project}")
    filename = Path(args.filename)
    if filename.is_absolute() or ".." in filename.parts or filename.suffix.lower() != ".html":
        raise ValueError("--filename debe ser un nombre .html simple dentro de compositions/")
    composition_id = re.sub(r"[^a-z0-9_-]+", "-", filename.stem.lower()).strip("-")
    if not composition_id: raise ValueError("El nombre de composición no produce un ID HTML válido")
    if composition_id[0].isdigit(): composition_id = "cap-" + composition_id
    raw = json.loads(src.read_text(encoding="utf-8"))
    if isinstance(raw, dict): raw = raw.get("words") or raw.get("transcription") or []
    if not isinstance(raw, list): raise ValueError("El JSON debe ser la lista word-level de HyperFrames")
    words=[]
    for item in raw:
        if not isinstance(item, dict): continue
        text=str(item.get("text", "")).strip(); start=float(item.get("start", 0)); end=float(item.get("end", 0))
        if text and end > start and not any(mark in text for mark in ("�", "♪")):
            words.append({"text": text, "start": start, "end": end})
    if not words: raise RuntimeError(f"No hay palabras utilizables en {src}")
    groups=[]; current=[]
    for word in words:
        pause = current and word["start"] - current[-1]["end"] > args.pause_threshold
        sentence_end = current and re.search(r"[.!?…][\"'»)]*$", current[-1]["text"])
        if current and (len(current) >= args.max_words or pause or sentence_end):
            groups.append(current); current=[]
        current.append(word)
    if current: groups.append(current)
    out = make_output(project / "compositions" / filename, args.force)
    cue_times=[[max(0.0, group[0]["start"]-0.05), group[-1]["end"]+0.12] for group in groups]
    for i in range(len(groups)-1):
        # Keep cues mutually exclusive while preserving each word's spoken window.
        boundary=max(cue_times[i+1][0], groups[i][-1]["end"])
        cue_times[i][1]=min(cue_times[i][1], boundary)
        cue_times[i+1][0]=max(cue_times[i+1][0], cue_times[i][1])
    if any(end <= start for start,end in cue_times): raise RuntimeError("Los tiempos de cues se solapan o duran cero")
    cue_markup=[]
    for i, (group, (start,end)) in enumerate(zip(groups,cue_times,strict=True), 1):
        text=" ".join(w["text"] for w in group)
        cue_markup.append(f'    <div id="caption-{composition_id}-{i:03d}" class="clip cue" data-start="{start:.3f}" data-duration="{end-start:.3f}" data-track-index="0"><p id="caption-text-{composition_id}-{i:03d}" class="cue-text">{html_lib.escape(text)}</p></div>')
    duration=max(end for _,end in cue_times)
    content = f'''<template>\n  <style>\n    #root {{ position: absolute; inset: 0; width: {args.width}px; height: {args.height}px; overflow: hidden; }}\n    .cue {{ position: absolute; left: 180px; right: 360px; top: {args.top}px; text-align: center; }}\n    .cue-text {{ margin: 0; display: inline-block; max-width: 100%; padding: 18px 24px; border-radius: 20px; color: #fff; background: rgba(8,13,22,.88); font-family: Inter, Arial, sans-serif; font-size: 34px; line-height: 1.16; font-weight: 750; text-shadow: 0 2px 6px rgba(0,0,0,.8); }}\n  </style>\n  <div id="root" data-composition-id="{composition_id}" data-width="{args.width}" data-height="{args.height}" data-duration="{duration:.3f}">\n{chr(10).join(cue_markup)}\n  </div>\n  <script>\n    window.__timelines = window.__timelines || {{}};\n    window.__timelines["{composition_id}"] = gsap.timeline({{ paused: true }});\n  </script>\n</template>\n'''
    out.write_text(content, encoding="utf-8")
    mount = f'<div id="{composition_id}" data-composition-id="{composition_id}" data-composition-src="compositions/{filename.as_posix()}" data-start="0" data-duration="{duration:.3f}" data-track-index="1" data-track-kind="captions" data-width="{args.width}" data-height="{args.height}"></div>'
    emit({"output": str(out), "cues": len(groups), "duration_s": round(duration, 3), "max_words": args.max_words, "mount_snippet": mount, "source_json_modified": False})


def cmd_scriptcheck(args: argparse.Namespace) -> None:
    transcript=json.loads(Path(args.transcript).read_text(encoding="utf-8")); expected=Path(args.expected).read_text(encoding="utf-8")
    def words(s): return re.findall(r"[\wáéíóúüñ]+",s.lower(),flags=re.UNICODE)
    actual=[]
    if isinstance(transcript,list): actual=[str(w.get("text", "")) if isinstance(w,dict) else str(w) for w in transcript]
    elif isinstance(transcript,dict):
        if isinstance(transcript.get("words"),list): actual=[str(w.get("text", "")) if isinstance(w,dict) else str(w) for w in transcript["words"]]
        elif isinstance(transcript.get("segments"),list): actual=[str(w.get("text","")) for w in transcript["segments"]]
        elif isinstance(transcript.get("transcription"),list): actual=[str(w.get("text","")) for w in transcript["transcription"]]
    actual_words=words(" ".join(actual)); exp_words=words(expected)
    # Levenshtein word error rate, explicit that this is ASR screening rather than editorial approval.
    prev=list(range(len(actual_words)+1))
    for i,token in enumerate(exp_words,1):
        cur=[i]
        for j,got in enumerate(actual_words,1): cur.append(min(cur[-1]+1,prev[j]+1,prev[j-1]+(token!=got)))
        prev=cur
    dist=prev[-1] if prev else len(exp_words); wer=dist/max(1,len(exp_words))
    emit({"expected_word_count":len(exp_words),"recognized_word_count":len(actual_words),"word_error_rate":round(wer,4),"recognized_text":" ".join(actual_words),"review_required":True,"note":"Whisper is a screening aid; human listening is required before approving pronunciation or captions."})


def cmd_mix(args: argparse.Namespace) -> None:
    voice=Path(args.voice).resolve(); bgm=Path(args.bgm).resolve(); out=make_output(Path(args.output),args.force)
    filt=f"[0:a]volume={args.voice_gain}[v];[1:a]volume={args.bgm_gain}[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[a]"
    run([configured("ffmpeg","ffmpeg"),"-hide_banner","-loglevel","error","-i",str(voice),"-i",str(bgm),"-filter_complex",filt,"-map","[a]","-c:a","aac","-b:a",args.bitrate,"-ar","48000",str(out)],timeout=args.timeout)
    emit({"output":str(out),"voice":audio_stats(voice),"background":audio_stats(bgm),"mix":ffprobe(out).get("format",{}),"originals_modified":False})


def cmd_cover(args: argparse.Namespace) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
    src=Path(args.image).resolve()
    if not src.is_file(): raise FileNotFoundError(f"No existe imagen: {src}")
    out=make_output(Path(args.output),args.force); w,h=args.width,args.height
    with Image.open(src) as raw:
        bg=ImageOps.fit(raw.convert("RGB"),(w,h),method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(12))
        fg=ImageOps.contain(raw.convert("RGB"),(int(w*.86),int(h*.61)),method=Image.Resampling.LANCZOS)
    bg=Image.blend(bg,Image.new("RGB",(w,h),(12,17,28)),0.34); bg.paste(fg,((w-fg.width)//2,int(h*.09)))
    draw=ImageDraw.Draw(bg); fontpath=Path(args.font) if args.font else None
    try: font=ImageFont.truetype(str(fontpath or "arial.ttf"),args.font_size)
    except OSError: font=ImageFont.load_default()
    lines=args.title.split("\\n"); y=int(h*.75)
    for line in lines:
        box=draw.textbbox((0,0),line,font=font,stroke_width=1); x=(w-(box[2]-box[0]))//2
        draw.text((x,y),line,font=font,fill=args.color,stroke_width=2,stroke_fill=(0,0,0)); y+=args.font_size+12
    bg.save(out,quality=94)
    emit({"output":str(out),"dimensions":[w,h],"source":str(src),"originals_modified":False})


def cmd_render(args: argparse.Namespace) -> None:
    project=Path(args.project).resolve()
    if not (project/"index.html").is_file(): raise FileNotFoundError(f"No index.html en {project}")
    out=make_output(Path(args.output),args.force); cli=Path(configured("hyperframes_cli")); env=hyperframes_environment()
    workers = args.workers if args.workers is not None else (2 if load_config().get("performance_profile") == "advanced" else 1)
    gpu = (["--browser-gpu"] if args.browser_gpu else []) + (["--gpu"] if args.gpu_encode else [])
    fallback = False
    with tempfile.TemporaryDirectory(prefix="acs-render-", dir=out.parent) as tmp:
        partial = Path(tmp) / "render.mp4"
        cmd=["node",str(cli),"render",str(project),"--workers",str(workers),"--fps",str(args.fps),"--quality",args.quality,"--output",str(partial)]
        if args.resolution != 'native':
            cmd += ['--resolution',args.resolution]
        def attempt(flags):
            run(cmd+flags,cwd=project,timeout=args.timeout,env=env)
            if not partial.is_file() or partial.stat().st_size<2048:
                raise RuntimeError("Render no generó un MP4 válido")
            return probe_summary(partial)
        try:
            summary = attempt(gpu)
        except RuntimeError as err:
            if not gpu: raise
            print(f"Render GPU falló; reintentando sin flags GPU: {err}", file=sys.stderr)
            partial.unlink(missing_ok=True)
            fallback = True
            summary = attempt([])
        if out.exists() and not args.force: raise FileExistsError(f"El destino ya existe: {out}")
        partial.replace(out)
    emit({"project":str(project),"output":str(out),"bytes":out.stat().st_size,"cpu_fallback":fallback,"validation":summary})


def probe_summary(path: Path) -> dict[str, Any]:
    info=ffprobe(path); fmt=info.get("format",{}); streams=info.get("streams",[])
    return {"duration_s":float(fmt.get("duration",0) or 0),"size_bytes":int(fmt.get("size",path.stat().st_size) or path.stat().st_size),"streams":[{k:s.get(k) for k in ("codec_type","codec_name","width","height","r_frame_rate","sample_rate","channels")} for s in streams]}


def cmd_validate(args: argparse.Namespace) -> None:
    path=Path(args.video).resolve()
    if not path.is_file(): raise FileNotFoundError(f"No existe el MP4: {path}")
    summary=probe_summary(path)
    run([configured("ffmpeg","ffmpeg"),"-hide_banner","-v","error","-xerror","-i",str(path),"-f","null","-"],timeout=args.timeout)
    streams=summary["streams"]; v=next((s for s in streams if s.get("codec_type")=="video"),{}); a=next((s for s in streams if s.get("codec_type")=="audio"),{})
    checks={"mp4_nonempty":path.stat().st_size>0,"h264":v.get("codec_name")=="h264","aac":a.get("codec_name")=="aac","vertical":v.get("height",0)>v.get("width",0),"decoded_by_ffmpeg":True}
    if args.strict and not all(checks.values()): raise RuntimeError(f"Validación incompleta: {checks}; {summary}")
    emit({"video":str(path),"checks":checks,"probe":summary})


def build_parser() -> argparse.ArgumentParser:
    p=argparse.ArgumentParser(prog="av.py",description="Herramientas audiovisuales locales y no destructivas")
    sub=p.add_subparsers(dest="command",required=True)
    x=sub.add_parser("doctor",help="diagnóstico de rutas, versiones, modelos y HyperFrames"); x.set_defaults(func=cmd_doctor)
    x=sub.add_parser("campaign",help="crear una campaña de marca aislada"); x.add_argument("--brand",required=True); x.add_argument("--name",required=True); x.set_defaults(func=cmd_campaign)
    x=sub.add_parser("inspect",help="inventario de imágenes, vídeos y audio"); x.add_argument("path"); x.add_argument('--cache',action='store_true',help='guardar metadatos por hash sin rutas en SQLite local'); x.set_defaults(func=cmd_inspect)
    x=sub.add_parser("collage",help="contact sheet de imágenes"); x.add_argument("path"); x.add_argument("--output",required=True); x.add_argument("--columns",type=int,default=4); x.add_argument("--cell-width",type=int,default=360); x.add_argument("--cell-height",type=int,default=240); x.add_argument("--background",default="#20242b"); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_collage)
    x=sub.add_parser("frames",help="extraer fotogramas con FFmpeg"); x.add_argument("video"); x.add_argument("--output",required=True); x.add_argument("--fps",type=float,default=1); x.add_argument("--width",type=int,default=720); x.add_argument("--timeout",type=int,default=180); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_frames)
    x=sub.add_parser("quality",help="medir desenfoque y exposición"); x.add_argument("path"); x.add_argument("--interval",type=float,default=1.0); x.set_defaults(func=cmd_quality)
    x=sub.add_parser("duplicates",help="encontrar duplicados SHA-256 sin borrar"); x.add_argument("path"); x.set_defaults(func=cmd_duplicates)
    x=sub.add_parser("select",help="clasificar medios para revisión manual"); x.add_argument("path"); x.add_argument("--output",required=True); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_select)
    x=sub.add_parser("voice",help="generar voz española local con Kokoro ONNX"); x.add_argument("--text"); x.add_argument("--text-file"); x.add_argument("--voice",required=True,choices=["ef_dora","em_alex","em_santa"]); x.add_argument("--output",required=True); x.add_argument("--speed",type=float,default=1.0); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_voice)
    x=sub.add_parser("transcribe",help="transcribir a JSON, SRT y VTT con HyperFrames/whisper.cpp"); x.add_argument("input"); x.add_argument("--output-dir",required=True); x.add_argument("--model",default="small"); x.add_argument("--language",default="es",help="es o auto para detección Whisper"); x.add_argument("--timeout",type=int,default=1800); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_transcribe)
    x=sub.add_parser("subtitles",help="exportar SRT/VTT desde JSON de HyperFrames"); x.add_argument("transcript"); x.add_argument("--output-dir",required=True); x.add_argument("--formats",default="srt,vtt"); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_subtitles)
    x=sub.add_parser("caption-scene",help="crear subcomposición de cues temporizados desde JSON word-level"); x.add_argument("transcript"); x.add_argument("--project",required=True); x.add_argument("--filename",default="captions.html"); x.add_argument("--width",type=int,default=1080); x.add_argument("--height",type=int,default=1920); x.add_argument("--top",type=int,default=1040); x.add_argument("--max-words",type=int,default=5); x.add_argument("--pause-threshold",type=float,default=0.15); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_caption_scene)
    x=sub.add_parser("script-check",help="comparar guion esperado con transcripción ASR"); x.add_argument("expected"); x.add_argument("transcript"); x.set_defaults(func=cmd_scriptcheck)
    x=sub.add_parser("mix",help="mezcla de voz y pista secundaria a AAC"); x.add_argument("--voice",required=True); x.add_argument("--bgm",required=True); x.add_argument("--output",required=True); x.add_argument("--voice-gain",type=float,default=1); x.add_argument("--bgm-gain",type=float,default=0.12); x.add_argument("--bitrate",default="192k"); x.add_argument("--timeout",type=int,default=180); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_mix)
    x=sub.add_parser("cover",help="crear portada de prueba sin modificar fuente"); x.add_argument("image"); x.add_argument("--title",required=True); x.add_argument("--output",required=True); x.add_argument("--width",type=int,default=1080); x.add_argument("--height",type=int,default=1920); x.add_argument("--font-size",type=int,default=72); x.add_argument("--font"); x.add_argument("--color",default="white"); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_cover)
    x=sub.add_parser("render",help="renderizar HyperFrames con el perfil local"); x.add_argument("project"); x.add_argument("--output",required=True); x.add_argument("--workers",type=int); x.add_argument("--fps",type=int,default=30); x.add_argument("--resolution",default="portrait"); x.add_argument("--quality",default="looks"); x.add_argument("--browser-gpu",action="store_true"); x.add_argument("--gpu-encode",action="store_true"); x.add_argument("--timeout",type=int,default=1200); x.add_argument("--force",action="store_true"); x.set_defaults(func=cmd_render)
    x=sub.add_parser("validate",help="verificar H.264/AAC y decodificar con FFmpeg"); x.add_argument("video"); x.add_argument("--strict",action="store_true"); x.add_argument("--timeout",type=int,default=300); x.set_defaults(func=cmd_validate)
    return p


def main() -> int:
    if hasattr(sys.stdout,"reconfigure"): sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    try:
        args=build_parser().parse_args()
        if getattr(args,"text",None) is None and getattr(args,"text_file",None) is None and args.command=="voice": raise ValueError("Indica --text o --text-file")
        args.func(args); return 0
    except (OSError,ValueError,RuntimeError,FileNotFoundError) as e:
        print(f"ERROR: {e}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())

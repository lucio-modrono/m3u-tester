import os
import signal
import subprocess
import time
import urllib.request

m3u_urls = [
    url.strip()
    for url in os.environ["M3U_URLS"].split(",")
    if url.strip()
]
channel_seconds = int(os.getenv("CHANNEL_DURATION_SECONDS", "300"))
interval_seconds = int(os.getenv("SCAN_INTERVAL_SECONDS", "3600"))

if not m3u_urls:
    raise ValueError("M3U_URLS debe contener al menos una URL")
if channel_seconds <= 0 or interval_seconds < 0:
    raise ValueError(
        "CHANNEL_DURATION_SECONDS debe ser > 0 y "
        "SCAN_INTERVAL_SECONDS debe ser >= 0"
    )

stopping = False
active_process = None


def log(message):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}", flush=True)


def stop_handler(signum, frame):
    global stopping
    stopping = True
    if active_process and active_process.poll() is None:
        active_process.terminate()


signal.signal(signal.SIGTERM, stop_handler)
signal.signal(signal.SIGINT, stop_handler)


def load_channels(m3u_url):
    request = urllib.request.Request(
        m3u_url,
        headers={"User-Agent": "M3U-channel-scanner/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8-sig", errors="replace")

    channels = []
    channel_name = None

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        if line.startswith("#EXTINF:"):
            # El nombre habitual está después de la última coma.
            channel_name = line.rsplit(",", 1)[-1].strip()
            if not channel_name:
                channel_name = "Sin nombre"
        elif not line.startswith("#"):
            channels.append({
                "name": channel_name or "Sin nombre",
                "url": line,
            })
            channel_name = None

    return channels

while not stopping:
    playlists = []

    # Descargar todas las listas al inicio de cada ciclo.
    for m3u_url in m3u_urls:
        if stopping:
            break

        log(f"Cargando lista: {m3u_url}")

        try:
            channels = load_channels(m3u_url)
            log(f"Lista cargada: {len(channels)} canales")
        except Exception as exc:
            log(f"Error cargando lista {m3u_url}: {exc}")
            channels = []

        playlists.append((m3u_url, channels))

    # Recorrerlas por rondas: primero el canal 1 de cada lista,
    # después el canal 2 de cada lista, y así sucesivamente.
    max_channels = max(
        (len(channels) for _, channels in playlists),
        default=0,
    )

    for channel_index in range(max_channels):
        for m3u_url, channels in playlists:
            if stopping:
                break

            if channel_index >= len(channels):
                continue

            channel = channels[channel_index]
            log(
                f"Probando canal {channel_index + 1}/{len(channels)} — "
                f"lista: {m3u_url} — canal: {channel['name']} — "
                f"flujo: {channel['url']}"
            )

            command = [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-loglevel", "warning",
                # Opciones del protocolo HTTP: reconectar tras cortes
                # y limitar cuánto puede quedar esperando una lectura.
                # "-xerror", 
                "-fflags", "+genpts+discardcorrupt", 
                "-avoid_negative_ts", "auto",
                "-reconnect", "1",
                "-reconnect_at_eof", "1",
                "-reconnect_streamed", "1",
                "-reconnect_delay_max", "10",
                "-rw_timeout", "15000000",
                "-i", channel["url"],
                "-t", str(channel_seconds),
                "-map", "0",
                "-f", "null",
                "-",
            ]

            try:
                started_at = time.monotonic()
                active_process = subprocess.Popen(command)
                
                try:
                    active_process.wait(timeout=channel_seconds)
                    log(
                        f"FFmpeg terminó antes del límite — canal: {channel['name']} — "
                        f"código: {active_process.returncode}"
                    )
                except subprocess.TimeoutExpired:
                    log(f"Tiempo de prueba agotado; deteniendo FFmpeg — canal: {channel['name']}")
                    active_process.terminate()
                    try:
                        active_process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        active_process.kill()
                        active_process.wait()
                finally:
                    elapsed = int(time.monotonic() - started_at)
                    minutes, seconds = divmod(elapsed, 60)
                    log(
                        f"Fin de prueba — canal: {channel['name']} — "
                        f"duración: {minutes}:{seconds:02d}"
                    )
                    active_process = None
            except Exception as exc:
                active_process = None
                log(f"Error probando {channel['name']}: {exc}")

    if stopping:
        break

    log(f"Ciclo completo. Esperando {interval_seconds} segundos.")
    for _ in range(interval_seconds):
        if stopping:
            break
        time.sleep(1)

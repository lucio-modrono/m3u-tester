import os
import signal
import subprocess
import time
import urllib.request

m3u_url = os.environ["M3U_URL"]
channel_seconds = int(os.getenv("CHANNEL_DURATION_SECONDS", "300"))
interval_seconds = int(os.getenv("SCAN_INTERVAL_SECONDS", "3600"))

if channel_seconds <= 0 or interval_seconds < 0:
    raise ValueError("CHANNEL_DURATION_SECONDS debe ser > 0 e "
                     "SCAN_INTERVAL_SECONDS debe ser >= 0")

stopping = False
active_process = None


def stop_handler(signum, frame):
    global stopping
    stopping = True
    if active_process and active_process.poll() is None:
        active_process.terminate()


signal.signal(signal.SIGTERM, stop_handler)
signal.signal(signal.SIGINT, stop_handler)


def load_channels():
    request = urllib.request.Request(
        m3u_url, headers={"User-Agent": "M3U-channel-scanner/1.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8-sig", errors="replace")

    # Las líneas que no son comentarios contienen las URLs de los canales.
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


while not stopping:
    try:
        channels = load_channels()
        print(f"Encontrados {len(channels)} canales", flush=True)

        for index, url in enumerate(channels, start=1):
            if stopping:
                break

            print(f"[{index}/{len(channels)}] Probando canal", flush=True)
            command = [
                "ffmpeg", "-hide_banner", "-nostdin",
                "-loglevel", "warning",
                "-i", url,
                "-t", str(channel_seconds),
                "-map", "0",
                "-f", "null", "-"
            ]

            try:
                active_process = subprocess.Popen(command)
                return_code = active_process.wait()
                active_process = None
                print(f"FFmpeg terminó con código {return_code}", flush=True)
            except Exception as exc:
                active_process = None
                print(f"Error al probar el canal: {exc}", flush=True)

    except Exception as exc:
        print(f"No se pudo cargar la M3U: {exc}", flush=True)

    if stopping:
        break

    print(f"Esperando {interval_seconds} segundos para el siguiente ciclo",
          flush=True)
    # Espera interrumpible para que Docker pueda detener el contenedor pronto.
    for _ in range(interval_seconds):
        if stopping:
            break
        time.sleep(1)
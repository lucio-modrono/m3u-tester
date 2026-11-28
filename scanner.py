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
                "-i", channel["url"],
                "-t", str(channel_seconds),
                "-map", "0",
                "-f", "null",
                "-",
            ]

            try:
                active_process = subprocess.Popen(command)
                return_code = active_process.wait()
                active_process = None
                log(
                    f"Fin de prueba — canal: {channel['name']} — "
                    f"código FFmpeg: {return_code}"
                )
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

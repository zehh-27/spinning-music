"""
Ponte entre o Lyra (Windows) e o site a-ouvir.html.

Lê o que está a tocar nos controlos de multimédia do Windows (os mesmos do
volume na barra de tarefas) e serve em http://localhost:8765/now.
Não precisa de chave de API nem de conta.

Instalar (uma vez):
  pip install winrt-runtime winrt-Windows.Media.Control winrt-Windows.Storage.Streams winrt-Windows.Foundation winrt-Windows.Foundation.Collections

Correr:
  python lyra_bridge.py

Ao arrancar, mostra as apps que publicam controlos de multimédia do Windows.
Spotify e separadores do Chrome/Firefox funcionam quando publicam esses controlos.
APP_FILTER vazio aceita qualquer app; também podes filtrar por parte do nome.
"""
import asyncio
import base64
import json
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlayStatus,
    )
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions
except ImportError:
    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlayStatus,
    )
    from winsdk.windows.storage.streams import Buffer, DataReader, InputStreamOptions

APP_FILTER = ""       # vazio = aceita Spotify, YT Music no browser e outras apps
PORT = 8765
REFRESH_SECONDS = 1

# Pesquisa gratuita no Deezer, sem chave, para obter capas de alta resolução.
ONLINE_ART = True
# Prioriza a pesquisa online; a capa do Windows fica como alternativa se falhar.
PREFER_ONLINE_ART = True
ART_CACHE = {}

STATE = {"playing": False, "title": "", "artist": "", "album": "", "art": "", "app": "", "updated": 0}


async def read_art(props):
    """Devolve a capa como data URL, ou texto vazio se não houver."""
    ref = props.thumbnail
    if not ref:
        return ""
    try:
        stream = await ref.open_read_async()
        buf = Buffer(5_000_000)
        await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
        reader = DataReader.from_buffer(buf)
        data = bytearray(reader.unconsumed_buffer_length)
        reader.read_bytes(data)
        if not data:
            return ""
        mime = "image/png" if bytes(data[:4]) == b"\x89PNG" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(bytes(data)).decode()
    except Exception as e:
        print("Não consegui ler a capa:", e)
        return ""


def _norm(value):
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def find_online_art(title, artist):
    """Pesquisa a capa no Deezer; tem cache e limites de espera curtos."""
    cache_key = (_norm(title), _norm(artist))
    if cache_key in ART_CACHE:
        return ART_CACHE[cache_key]
    if not title:
        return ""
    try:
        query = urllib.parse.urlencode({"q": f'artist:"{artist}" track:"{title}"', "limit": 6})
        request = urllib.request.Request(
            f"https://api.deezer.com/search?{query}",
            headers={"User-Agent": "LyraBridge/1.0"},
        )
        with urllib.request.urlopen(request, timeout=1.8) as response:
            tracks = json.load(response).get("data", [])
        wanted_title, wanted_artist = cache_key
        best, best_score = None, 0
        for track in tracks:
            got_title = _norm(track.get("title"))
            got_artist = _norm((track.get("artist") or {}).get("name"))
            if not got_title or not (got_title == wanted_title or got_title in wanted_title or wanted_title in got_title):
                continue
            if wanted_artist and got_artist and not (got_artist in wanted_artist or wanted_artist in got_artist):
                continue
            score = (2 if got_title == wanted_title else 1) + (2 if got_artist == wanted_artist and wanted_artist else 0)
            if score > best_score:
                best, best_score = track, score
        if best:
            album = best.get("album") or {}
            url = album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium") or ""
            if url:
                # Devolve o URL da capa XL: o browser carrega a imagem do CDN
                # diretamente, sem atrasar o bridge a descarregar e codificar bytes.
                ART_CACHE[cache_key] = url
                return url
    except Exception as e:
        print("A pesquisa rápida de capa falhou:", e)
    ART_CACHE[cache_key] = ""
    return ""


async def watch():
    global STATE
    manager = await Manager.request_async()
    seen = set()
    last_key = None
    art = ""
    art_tries = 0
    online_tried = False
    last_playing_ts = 0

    while True:
        try:
            best = None
            for session in manager.get_sessions():
                app = session.source_app_user_model_id or ""
                if app not in seen:
                    seen.add(app)
                    print("App nos controlos de multimédia:", app)
                if APP_FILTER and APP_FILTER.lower() not in app.lower():
                    continue
                status = session.get_playback_info().playback_status
                if best is None or (status == PlayStatus.PLAYING and best[1] != PlayStatus.PLAYING):
                    best = (session, status, app)

            if best:
                session, status, app = best
                props = await session.try_get_media_properties_async()
                key = (props.title, props.artist)
                if key != last_key:
                    last_key = key
                    art = ""
                    art_tries = 0
                    online_tried = False
                if ONLINE_ART and PREFER_ONLINE_ART and not online_tried:
                    online_tried = True
                    art = await asyncio.to_thread(find_online_art, props.title, props.artist)
                # a capa do Windows às vezes chega um pouco depois do título: volta a tentar
                if not art and art_tries < 20:
                    art_tries += 1
                    art = await read_art(props)
                # se passados uns segundos continua sem capa, procura online (uma vez por música)
                if not art and ONLINE_ART and not online_tried and art_tries >= 3:
                    online_tried = True
                    art = await asyncio.to_thread(find_online_art, props.title, props.artist)
                playing = status == PlayStatus.PLAYING
                if playing:
                    last_playing_ts = int(time.time())
                STATE = {
                    "playing": playing,
                    "title": props.title or "",
                    "artist": props.artist or "",
                    "album": props.album_title or "",
                    "art": art,
                    "app": app,
                    "updated": last_playing_ts or int(time.time()),
                }
            else:
                STATE = {**STATE, "playing": False}
        except Exception as e:
            print("Erro:", e)
        await asyncio.sleep(REFRESH_SECONDS)


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        body = json.dumps(STATE).encode("utf-8")
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve():
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    print(f"A servir em http://localhost:{PORT}/now  (Ctrl+C para parar)")
    try:
        asyncio.run(watch())
    except KeyboardInterrupt:
        pass





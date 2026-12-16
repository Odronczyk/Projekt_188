"""Start ClarifyRoom once, or reuse its existing local server."""

import argparse
import errno
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = '127.0.0.1'
PORT = 8188
URL = f'http://{HOST}:{PORT}'
if (ROOT / '.deps').exists():
    sys.path.insert(0, str(ROOT / '.deps'))


def is_clarifyroom_running():
    """Check both the API and page identity; never reuse an unrelated service."""
    connection = http.client.HTTPConnection(HOST, PORT, timeout=0.6)
    try:
        connection.request('GET', '/api/health')
        response = connection.getresponse()
        payload = response.read(4096)
        if response.status != 200 or json.loads(payload).get('status') != 'ok':
            return False
        connection.request('GET', '/')
        response = connection.getresponse()
        page = response.read(32768).decode('utf-8', errors='replace')
        return response.status == 200 and '<title>ClarifyRoom' in page
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def chrome_for_voice():
    """Prefer Chrome for this page when Opera is the Windows HTTP handler."""
    if sys.platform != 'win32':
        return None
    import winreg

    choice = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice) as key:
            handler = winreg.QueryValueEx(key, 'ProgId')[0]
    except OSError:
        return None
    if not handler.casefold().startswith('opera'):
        return None

    for location in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        directory = os.environ.get(location)
        if directory:
            chrome = Path(directory) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe'
            if chrome.is_file():
                return chrome
    return None


def open_page():
    chrome = chrome_for_voice()
    if chrome:
        try:
            subprocess.Popen([str(chrome), URL])
            print('Otwieram ClarifyRoom w Google Chrome do obsługi mikrofonu.', flush=True)
            return
        except OSError:
            pass
    try:
        if webbrowser.open(URL, new=2):
            return
    except OSError:
        pass
    print(f'Otwórz w przeglądarce: {URL}', flush=True)


def open_when_ready(server, stopped):
    for _ in range(300):
        if stopped.wait(0.1):
            return
        if server.started:
            open_page()
            return


def main(open_browser=False):
    # Reserve the port before loading the application. This also handles two
    # launchers clicked at the same time without starting a second database.
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == 'win32':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            listener.bind((HOST, PORT))
        except OSError as exc:
            listener.close()
            if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                print(f'Nie można uruchomić aplikacji: {exc}', flush=True)
                return 1
            for attempt in range(5):
                if is_clarifyroom_running():
                    print(f'ClarifyRoom już działa: {URL}', flush=True)
                    print('Korzystam z uruchomionej aplikacji. Nie uruchamiam drugiej kopii.', flush=True)
                    if open_browser:
                        open_page()
                    return 0
                if attempt < 4:
                    time.sleep(0.15)
            print(f'Port {PORT} jest zajęty, ale nie odpowiada na nim gotowa aplikacja ClarifyRoom.', flush=True)
            print('Jeżeli aplikacja właśnie się uruchamia, spróbuj ponownie za chwilę.', flush=True)
            print('W innym przypadku zamknij program korzystający z tego portu i uruchom aplikację ponownie.', flush=True)
            return 1

        import uvicorn

        listener.listen(2048)
        config = uvicorn.Config('app.main:app', host=HOST, port=PORT, access_log=False)
        server = uvicorn.Server(config)
        stopped = threading.Event()
        print(f'Uruchamianie ClarifyRoom: {URL}', flush=True)
        print('Zatrzymanie: Ctrl+C. Nie zamykaj okna podczas korzystania z aplikacji.', flush=True)
        if open_browser:
            threading.Thread(target=open_when_ready, args=(server, stopped), daemon=True).start()
        try:
            server.run(sockets=[listener])
        except KeyboardInterrupt:
            pass
        finally:
            stopped.set()
        return 0 if server.started else 1
    finally:
        listener.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Uruchom aplikację ClarifyRoom.')
    parser.add_argument('--open-browser', action='store_true', help='Otwórz stronę po uruchomieniu lub wykryciu aplikacji.')
    raise SystemExit(main(open_browser=parser.parse_args().open_browser))

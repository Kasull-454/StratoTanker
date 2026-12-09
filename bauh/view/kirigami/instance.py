"""
A single StratoTanker window and a single tray icon: the first process of each listens to a socket in XDG_RUNTIME_DIR;
the next ones (and the tray icon / the window, to each other) only send it a command.

A thread answers, not the Qt event loop: a window that is still loading answers too. A lock file, which the kernel
releases when its process ends, tells who the first one is: a socket left by a crash does not matter.
"""
import fcntl
import json
import os
import socket
import tempfile
import time
import traceback
from threading import Thread
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal

WINDOW = 'stratotanker'
TRAY = 'stratotanker-tray'
ANSWER = b'ok'


def _path(name: str, ext: str) -> str:
    folder = os.getenv('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
    return os.path.join(folder if os.path.isdir(folder) else tempfile.gettempdir(), f'{name}-{os.getuid()}.{ext}')


def send(name: str, command: str, token: Optional[str] = None) -> bool:
    """ a command to a running process (WINDOW | TRAY); False if it is not running
    :param token: the XDG activation token that allows its window to come to the front (Wayland) """
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(_path(name, 'sock'))
            client.sendall(json.dumps({'command': command, 'token': token or ''}).encode() + b'\n')
            return client.recv(len(ANSWER)) == ANSWER
    except OSError:
        return False


class Instance(QObject):
    """ the first process of 'name': it receives the commands of the others """
    received = pyqtSignal(str, str)  # command, activation token

    def __init__(self, name: str, parent: Optional[QObject] = None):
        super(Instance, self).__init__(parent)
        self.name = name
        self._lock, self._server = None, None

    def claim(self) -> bool:
        """ False if there is already one. True also if this cannot be known (no lock or socket): it must start anyway """
        try:
            lock = os.open(_path(self.name, 'lock'), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        except OSError:
            traceback.print_exc()
            return True

        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(lock)
            return False

        self._lock = lock

        try:
            self._start_server()
        except OSError:
            traceback.print_exc()
            self.close()

        return True

    def _start_server(self):
        path = _path(self.name, 'sock')

        if os.path.exists(path):
            os.remove(path)  # left by a process that did not end well

        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server.bind(path)
        os.chmod(path, 0o600)
        self._server.listen()
        Thread(target=self._listen, args=(self._server,), daemon=True).start()

    def claim_or_send(self, command: str, token: Optional[str] = None) -> bool:
        """ True: this is the first process. False: the command was sent to the one already running """
        for _ in range(20):
            if self.claim():
                return True

            if send(self.name, command, token):
                return False

            time.sleep(0.1)  # it is starting or closing

        return False

    def _listen(self, server: socket.socket):
        while True:
            try:
                client, _ = server.accept()
            except OSError:
                return  # closed

            try:
                with client:
                    client.settimeout(2)

                    with client.makefile('rb') as stream:
                        data = json.loads(stream.readline(8192))

                    command, token = str(data['command']), str(data.get('token') or '')
                    client.sendall(ANSWER)

                self.received.emit(command, token)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            except RuntimeError:
                return  # the Qt object is gone

    def close(self):
        """ another process can take its place, even if this one takes a while to end """
        if self._server:
            try:
                os.remove(_path(self.name, 'sock'))
            except OSError:
                pass

            try:
                self._server.shutdown(socket.SHUT_RDWR)  # wakes the thread up
            except OSError:
                pass

            self._server.close()
            self._server = None

        if self._lock is not None:
            os.close(self._lock)
            self._lock = None

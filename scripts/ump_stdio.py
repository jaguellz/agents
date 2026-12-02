#!/usr/bin/env python3
"""Connect a stdio MCP client to the local UMP server."""

import errno
import fcntl
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path
from threading import Thread


def connect(path):
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        client.connect(str(path))
    except OSError as error:
        client.close()
        if error.errno not in (errno.ENOENT, errno.ECONNREFUSED):
            raise
        return None
    return client


def open_lock(path):
    return os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "rb+")


def connect_or_start(directory, node, module):
    path = directory / "mcp.sock"
    with open_lock(directory / ".startup.lock") as startup:
        fcntl.flock(startup, fcntl.LOCK_EX)
        if client := connect(path):
            return client

        with open_lock(directory / ".server.lock") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit(f"The UMP store is already open without an available socket: {directory}") from None
            if path.is_socket():
                path.unlink()

            script = Path(__file__).resolve().with_name("ump_server.mjs")
            process = subprocess.Popen(
                [node, str(script), module, str(directory)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                pass_fds=(lock.fileno(),),
            )
            with process.stdout:
                ready = process.stdout.readline()
            if ready != b"ready\n":
                raise SystemExit("The local UMP server failed to start")
            if client := connect(path):
                return client
            raise SystemExit("The local UMP server did not accept a connection")


def forward_input(client):
    try:
        while data := os.read(sys.stdin.fileno(), 65536):
            client.sendall(data)
        client.shutdown(socket.SHUT_WR)
    except OSError:
        pass


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: ump_stdio.py NODE UMP_MODULE")
    directory = Path(os.environ.get("UMP_DIR") or Path.home() / ".ump").expanduser().resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = directory.stat()
    if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
        raise SystemExit(f"The local UMP directory must be owned by this user and private: {directory}")

    with connect_or_start(directory, *sys.argv[1:]) as client:
        Thread(target=forward_input, args=(client,), daemon=True).start()
        while data := client.recv(65536):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()

"""Bind only loopback and, when explicitly requested, one LAN interface."""

import logging
import os
import socket

import uvicorn

from .main import app


def serve():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    config = uvicorn.Config(
        app,
        proxy_headers=False,
        access_log=False,
        server_header=False,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=5,
        limit_concurrency=64,
    )
    sockets = []
    try:
        for host in ["127.0.0.1", os.getenv("RB_LAN_HOST")]:
            if host:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sockets.append(s)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((host, 8765))
                s.setblocking(False)
        uvicorn.Server(config).run(sockets=sockets)
    finally:
        for s in sockets:
            s.close()


if __name__ == "__main__":
    serve()

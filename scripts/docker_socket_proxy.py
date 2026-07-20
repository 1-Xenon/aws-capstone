#!/usr/bin/env python3
"""Expose the mounted Docker socket to ephemeral Floci CodeBuild containers.

The proxy has no published host port. It is reachable only from the private
Compose network, where Floci launches local CodeBuild containers.
"""

from __future__ import annotations

import os
import select
import socket
import socketserver


BUFFER_SIZE = 64 * 1024
DOCKER_SOCKET = os.getenv("DOCKER_SOCKET", "/var/run/docker.sock")
LISTEN_HOST = os.getenv("DOCKER_PROXY_HOST", "0.0.0.0")  # nosec B104
LISTEN_PORT = int(os.getenv("DOCKER_PROXY_PORT", "2375"))


class DockerSocketHandler(socketserver.BaseRequestHandler):
    """Forward one Docker Engine HTTP connection to the Unix socket."""

    def handle(self) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as upstream:
            upstream.connect(DOCKER_SOCKET)
            peers = {self.request: upstream, upstream: self.request}
            while peers:
                readable, _, exceptional = select.select(
                    list(peers), [], list(peers), 30
                )
                if exceptional:
                    return
                for source in readable:
                    data = source.recv(BUFFER_SIZE)
                    if not data:
                        return
                    peers[source].sendall(data)


class ThreadedDockerSocketProxy(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    if not os.path.exists(DOCKER_SOCKET):
        raise RuntimeError(f"Docker socket does not exist: {DOCKER_SOCKET}")
    with ThreadedDockerSocketProxy(
        (LISTEN_HOST, LISTEN_PORT), DockerSocketHandler
    ) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()

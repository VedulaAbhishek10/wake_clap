#!/usr/bin/env python3
"""Run a program (Claude Code) in a pseudo-terminal and pass everything
through untouched, so it looks and behaves exactly as if it ran directly in
the terminal window.

It also listens on a Unix socket: bytes written there are typed into the
program as if you pressed those keys. That's how the clap listener starts and
sends voice dictation, whichever window has focus.

Usage: claude_relay.py SOCKET_PATH PROGRAM [ARGS...]
"""

import errno
import fcntl
import os
import pty
import select
import signal
import socket
import struct
import sys
import termios
import tty


def copy_winsize(src_fd, dst_fd):
    try:
        size = fcntl.ioctl(src_fd, termios.TIOCGWINSZ, b"\0" * 8)
        fcntl.ioctl(dst_fd, termios.TIOCSWINSZ, size)
    except OSError:
        pass


def write_all(fd, data):
    while data:
        try:
            n = os.write(fd, data)
            data = data[n:]
        except InterruptedError:
            continue


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sock_path, argv = sys.argv[1], sys.argv[2:]

    pid, master = pty.fork()
    if pid == 0:
        try:
            os.execvp(argv[0], argv)
        except OSError as e:
            print(f"claude_relay: can't run {argv[0]}: {e}", file=sys.stderr)
            os._exit(127)

    stdin = sys.stdin.fileno()
    is_tty = os.isatty(stdin)
    old_attrs = termios.tcgetattr(stdin) if is_tty else None
    if is_tty:
        copy_winsize(stdin, master)
        tty.setraw(stdin)

    # Wake the select loop on signals: window resize, or being asked to quit.
    wake_r, wake_w = os.pipe()
    os.set_blocking(wake_w, False)
    pending = []

    def on_signal(signum, _frame):
        pending.append(signum)
        try:
            os.write(wake_w, b"x")
        except BlockingIOError:
            pass

    signal.signal(signal.SIGWINCH, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGHUP, on_signal)

    try:
        os.unlink(sock_path)
    except FileNotFoundError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(sock_path)
    os.chmod(sock_path, 0o600)
    server.listen(4)
    clients = []

    status = 0
    try:
        while True:
            fds = [master, server, wake_r] + clients
            if is_tty:
                fds.append(stdin)
            try:
                ready, _, _ = select.select(fds, [], [])
            except InterruptedError:
                continue

            if wake_r in ready:
                os.read(wake_r, 64)
                while pending:
                    sig = pending.pop()
                    if sig == signal.SIGWINCH and is_tty:
                        copy_winsize(stdin, master)
                        os.kill(pid, signal.SIGWINCH)
                    elif sig in (signal.SIGTERM, signal.SIGHUP):
                        os.kill(pid, sig)

            if master in ready:
                try:
                    data = os.read(master, 65536)
                except OSError as e:
                    if e.errno != errno.EIO:
                        raise
                    data = b""
                if not data:
                    break           # program exited
                write_all(sys.stdout.fileno(), data)

            if is_tty and stdin in ready:
                data = os.read(stdin, 65536)
                if data:
                    write_all(master, data)

            if server in ready:
                conn, _ = server.accept()
                clients.append(conn)

            for c in [c for c in clients if c in ready]:
                data = c.recv(4096)
                if data:
                    write_all(master, data)
                else:
                    c.close()
                    clients.remove(c)
    finally:
        if is_tty:
            termios.tcsetattr(stdin, termios.TCSAFLUSH, old_attrs)
        server.close()
        try:
            os.unlink(sock_path)
        except FileNotFoundError:
            pass
        try:
            _, st = os.waitpid(pid, 0)
            status = os.waitstatus_to_exitcode(st)
        except ChildProcessError:
            pass
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == "__main__":
    main()

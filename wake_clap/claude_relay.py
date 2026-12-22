#!/usr/bin/env python3
"""Run a program (Claude Code) in a pseudo-terminal and pass everything
through untouched, so it looks and behaves exactly as if it ran directly in
the terminal window.

It also listens for keys to type: bytes sent there are typed into the
program as if you pressed those keys. That's how the clap listener starts and
sends voice dictation, whichever window has focus.

    Linux, macOS: a Unix socket at SOCKET_PATH.
    Windows:      localhost TCP; "port token" is written to SOCKET_PATH, and a
                  client must send the token and a newline first. Needs pywinpty.

Usage: claude_relay.py SOCKET_PATH PROGRAM [ARGS...]
"""

import errno
import os
import signal
import socket
import sys

if sys.platform != "win32":
    import fcntl
    import pty
    import select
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
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    if sys.platform == "win32":
        main_windows(sys.argv[1], sys.argv[2:])
    else:
        main_unix(sys.argv[1], sys.argv[2:])


def main_unix(sock_path, argv):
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
            try:
                termios.tcsetattr(stdin, termios.TCSAFLUSH, old_attrs)
            except termios.error:
                pass        # the window is already gone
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


# ─── Windows ─────────────────────────────────────────────────────────────────

def main_windows(port_file, argv):
    """Same idea with ConPTY (pywinpty). Untested on real Windows so far."""
    import ctypes
    import secrets
    import shutil
    import threading
    import time
    from ctypes import wintypes
    from winpty import PtyProcess

    k32 = ctypes.windll.kernel32
    h_in, h_out = k32.GetStdHandle(-10), k32.GetStdHandle(-11)
    in_mode, out_mode = wintypes.DWORD(), wintypes.DWORD()
    k32.GetConsoleMode(h_in, ctypes.byref(in_mode))
    k32.GetConsoleMode(h_out, ctypes.byref(out_mode))
    # Raw input as VT sequences (no line editing, echo or Ctrl+C handling):
    # keys go to Claude just as they would in a Unix terminal.
    k32.SetConsoleMode(h_in, (in_mode.value & ~0x7) | 0x200)
    # Let the console draw Claude's colours and cursor moves.
    k32.SetConsoleMode(h_out, out_mode.value | 0x4 | 0x1)

    # .cmd/.bat (npm installs) must run through cmd.
    if argv[0].lower().endswith((".cmd", ".bat")):
        argv = ["cmd.exe", "/c"] + argv
    cols, rows = shutil.get_terminal_size()
    proc = PtyProcess.spawn(argv, cwd=os.getcwd(), dimensions=(rows, cols))

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    token = secrets.token_hex(16)
    with open(port_file, "w") as f:
        f.write(f"{server.getsockname()[1]} {token}")
    done = threading.Event()

    def pump_output():
        out = sys.stdout
        while True:
            try:
                data = proc.read(65536)
            except EOFError:
                break
            if data:
                out.write(data)
                out.flush()
            elif not proc.isalive():
                break
        done.set()

    def pump_input():
        buf = ctypes.create_unicode_buffer(4096)
        n = wintypes.DWORD()
        while not done.is_set():
            if not k32.ReadConsoleW(h_in, buf, 4096, ctypes.byref(n), None):
                break
            if n.value:
                proc.write(buf[:n.value])

    def serve():
        while not done.is_set():
            try:
                conn, _ = server.accept()
            except OSError:
                break
            with conn:
                conn.settimeout(2)
                data = b""
                try:
                    while True:
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                except OSError:
                    pass
                head, _, keys = data.partition(b"\n")
                if secrets.compare_digest(head, token.encode()) and keys:
                    proc.write(keys.decode("utf-8", "replace"))

    def follow_resize():
        size = (cols, rows)
        while not done.wait(0.5):
            now = tuple(shutil.get_terminal_size())
            if now != size:
                size = now
                proc.setwinsize(now[1], now[0])

    for fn in (pump_output, pump_input, serve, follow_resize):
        threading.Thread(target=fn, daemon=True).start()
    try:
        done.wait()
    finally:
        server.close()
        try:
            os.remove(port_file)
        except OSError:
            pass
        k32.SetConsoleMode(h_in, in_mode.value)
        k32.SetConsoleMode(h_out, out_mode.value)
    status = proc.exitstatus or 0
    time.sleep(0.1)
    sys.exit(status)


if __name__ == "__main__":
    main()

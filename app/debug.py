"""Admin > Debug: diagnostics and an optional shell, so on-the-fly debugging
doesn't need SSH. See config.WEB_SHELL for why the shell is off by default."""
import hmac
import logging
import os
import re
import subprocess

import config

log = logging.getLogger("debug")
MAX_OUTPUT = 20000
REPO = config.BASE_DIR

# Fixed, read-only commands: always available.
DIAGNOSTICS = {
    "logs": ("App log (last 80 lines)", ["journalctl", "-u", "pill-dispenser", "-n", "80", "--no-pager"]),
    "status": ("App service", ["systemctl", "status", "pill-dispenser", "--no-pager", "-l"]),
    "power": ("Power / throttling", ["vcgencmd", "get_throttled"]),
    "temp": ("CPU temperature", ["vcgencmd", "measure_temp"]),
    "memory": ("Memory", ["free", "-h"]),
    "disk": ("Disk", ["df", "-h", "/"]),
    "uptime": ("Uptime / load", ["uptime"]),
    "i2c": ("I2C devices", ["i2cdetect", "-y", str(config.LCD_I2C_BUS)]),
    "network": ("Network", ["ip", "-brief", "address"]),
    "tailscale": ("Tailscale", ["tailscale", "status"]),
    "calibration": ("Calibration file", ["cat", os.path.join(config.DATA_DIR, "calibration.json")]),
    "settings": ("data/pill.env", ["cat", os.path.join(config.DATA_DIR, "pill.env")]),
    "version": ("Code version", ["git", "-C", REPO, "log", "--oneline", "-5"]),
    "time": ("Clock / time zone", ["timedatectl"]),
}


def _run(args, timeout, shell=False, env=None):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=REPO, shell=shell,
                           executable="/bin/bash" if shell else None, env=env)
        out, code = (p.stdout or "") + (p.stderr or ""), p.returncode
    except FileNotFoundError:
        cmd = args if isinstance(args, str) else args[0]
        out, code = f"{cmd}: not installed on this machine", 127
    except subprocess.TimeoutExpired as e:
        partial = e.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode(errors="replace")
        out, code = partial + f"\n[stopped after {timeout} s]", 124
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n[output cut]"
    return {"output": out or "(no output)", "code": code}


def diagnostic(name):
    if name not in DIAGNOSTICS:
        raise KeyError(name)
    title, args = DIAGNOSTICS[name]
    return {"title": title, **_run(args, 20)}


# ---- shell, unlocked with the app user's login password -------------------
_tokens = {}          # token -> expiry (monotonic)
_secrets = {}         # token -> the password it was unlocked with (memory only, for sudo)
_fails = []           # times of recent wrong passwords
LOCKOUT_TRIES, LOCKOUT_SECONDS = 5, 300


def check_password(account, password):
    """True if `password` is `account`'s Linux password. Uses `su` in a pseudo-terminal,
    so the system checks it (PAM); the app never sees /etc/shadow."""
    import pty
    import select
    import signal
    import time
    pid, fd = pty.fork()
    if pid == 0:                                       # child: ask su to run `true` as the account
        try:
            os.execvp("su", ["su", account, "-c", "true"])
        finally:
            os._exit(127)
    try:
        buf, end = b"", time.monotonic() + 5
        while b"assword" not in buf and time.monotonic() < end:
            if select.select([fd], [], [], 0.2)[0]:
                try:
                    buf += os.read(fd, 1024)
                except OSError:
                    break
        os.write(fd, password.encode() + b"\n")
        end = time.monotonic() + 15                    # su waits ~2 s after a wrong password
        while time.monotonic() < end:
            done, status = os.waitpid(pid, os.WNOHANG)
            if done:
                return os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    os.read(fd, 1024)
                except OSError:
                    pass
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        return False
    finally:
        os.close(fd)


def unlock(password):
    """Check the account's login password; return a token that unlocks the shell for a while."""
    import secrets
    import time
    if os.geteuid() == 0:
        # su doesn't ask root for a password, so any password would "work"
        raise PermissionError("The app is running as root, so the password can't be checked: "
                              "the shell is disabled. Run the app as a normal user (install.sh does).")
    now = time.monotonic()
    _fails[:] = [t for t in _fails if now - t < LOCKOUT_SECONDS]
    if len(_fails) >= LOCKOUT_TRIES:
        raise PermissionError("Too many wrong passwords. Try again in a few minutes.")
    if not password or not check_password(config.SHELL_ACCOUNT, password):
        _fails.append(now)
        log.warning("web shell: wrong password")
        raise PermissionError(f"Wrong password for {config.SHELL_ACCOUNT}.")
    token = secrets.token_urlsafe(24)
    _tokens[token] = now + config.SHELL_UNLOCK_MINUTES * 60
    _secrets[token] = password
    log.warning("web shell: unlocked")
    return token


def _valid(token):
    import time
    now = time.monotonic()
    for t in [t for t, exp in _tokens.items() if exp < now]:
        del _tokens[t]
        _secrets.pop(t, None)
    return bool(token) and any(hmac.compare_digest(token, t) for t in _tokens)


def shell(cmd, token):
    """Run one command line with bash, as the app's user. Needs a token from unlock()."""
    if not _valid(token):
        raise PermissionError("Locked: enter the password.")
    cmd = str(cmd or "").strip()
    if not cmd:
        raise ValueError("Type a command.")
    log.warning("web shell: %s", cmd)          # every command ends up in the app's log (never the password)
    if not re.search(r"\bsudo\b", cmd):
        return _run(cmd, config.SHELL_TIMEOUT, shell=True)
    return _with_sudo(cmd, _secret_for(token))


def _secret_for(token):
    return next((v for t, v in _secrets.items() if hmac.compare_digest(token, t)), "")


def _with_sudo(cmd, password):
    """`sudo` works without a terminal: it asks a tiny helper script for the
    password (sudo -A). The helper and the password file exist only while the
    command runs, readable only by the app's user."""
    import shutil
    import tempfile
    d = tempfile.mkdtemp(prefix="pillpal-sudo-")
    try:
        pw = os.path.join(d, "pw")
        helper = os.path.join(d, "askpass")
        fd = os.open(pw, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(password + "\n")
        with open(helper, "w") as f:
            f.write(f"#!/bin/sh\ncat '{pw}'\n")
        os.chmod(helper, 0o700)
        env = {**os.environ, "SUDO_ASKPASS": helper}
        script = 'sudo() { command sudo -A "$@"; }\n' + cmd
        return _run(script, config.SHELL_TIMEOUT, shell=True, env=env)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def lock(token):
    _tokens.pop(token, None)
    _secrets.pop(token, None)


# ---- update / restart without sudo ---------------------------------------
def restart_soon(delay=1.5):
    """Quit the app shortly; systemd (Restart=always) starts it again on the
    current code within a few seconds. No sudo needed."""
    import threading

    def bye():
        log.warning("restarting the app (from Admin > Debug)")
        os._exit(0)
    threading.Timer(delay, bye).start()


def update(token):
    """git pull + Python packages, then restart. Like ./install.sh without the
    sudo parts (system packages, service file), which rarely change."""
    if not _valid(token):
        raise PermissionError("Locked: enter the password.")
    log.warning("web shell: update")
    pull = _run(["git", "-C", REPO, "pull", "--ff-only"], 120)
    out = "$ git pull\n" + pull["output"]
    if pull["code"] != 0:
        return {"output": out + "\nUpdate stopped: git pull failed.", "code": pull["code"], "restarting": False}
    pip = os.path.join(REPO, "venv", "bin", "pip")
    if os.path.exists(pip):
        req = _run([pip, "install", "-q", "-r", os.path.join(REPO, "requirements.txt")], 300)
        out += "\n$ pip install -r requirements.txt\n" + req["output"]
        if req["code"] != 0:
            return {"output": out + "\nUpdate stopped: pip failed.", "code": req["code"], "restarting": False}
    restart_soon()
    return {"output": out + "\nRestarting the app: reload the page in about 10 seconds.", "code": 0, "restarting": True}

"""Run commands and copy files on a configured host (local or over ssh). Stdlib only, Python 3.9+."""
import shlex
import subprocess

from .config import Host


def run(host, command, timeout=60, check=False):
    """Run a shell command string on the host. Returns CompletedProcess (text). Remote runs use a login-ish
    PATH so ~/.local/bin and /opt/homebrew/bin tools (uv, claude, gh) are found."""
    pre = 'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"; '
    if host.is_local:
        argv = ["bash", "-c", pre + command]
    else:
        argv = host.ssh_base() + [pre + command]
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=check)


def rsync_to(host, src, dest_dir, delete=False, excludes=()):
    """rsync a local dir/file to dest_dir on the host (a plain local rsync for local)."""
    argv = ["rsync", "-a"] + (["--delete"] if delete else [])
    for e in excludes:
        argv += ["--exclude", e]
    if not host.is_local:
        argv += ["-e", " ".join(shlex.quote(a) for a in host.ssh_base()[:-1])]
        dest = "%s:%s" % (host.target, dest_dir)
    else:
        dest = dest_dir
    subprocess.run(argv + [str(src), dest], check=True)


def rsync_from(host, remote_dir, local_dir):
    argv = ["rsync", "-a"]
    if host.is_local:
        src = remote_dir
    else:
        argv += ["-e", " ".join(shlex.quote(a) for a in host.ssh_base()[:-1])]
        src = "%s:%s" % (host.target, remote_dir)
    subprocess.run(argv + [src, str(local_dir)], check=True)

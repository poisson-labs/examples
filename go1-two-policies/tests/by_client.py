"""Runs one `go1` command with the launcher's own way to Modal and Modal's own client, kept from Modal's server.

    python by_client.py <folder for what was seen> <script as JSON> -- <the command's own arguments>

Nothing stands in for the launcher here: its `OnModal`, its app, its image and the client's settings, classes and errors
are the installed ones. Four calls would reach Modal's server, and those are replaced:

  the volume's list            is the script's `volume` (default: empty)
  `modal app list --json`      prints the script's `apps` (default: none), each as Modal's own list has it
  `App.run()`                  comes up without a server. As it does, the client's own objects are followed from each
                               function of the app: its image, the images under that one, and every set of local files
                               those ask for. A file is listed by the client's own `get_files_to_upload`, which raises
                               for a file that is not there, as it does when a real app starts. An image that builds on
                               top of files laid over another is refused in the client's own words, as the client does
                               when it resolves one. It ends as modal/runner.py does: on Ctrl-C inside it, it
                               disconnects and returns quietly, and when the script says `"closing": "fails"` that
                               disconnect raises instead.
  `Function.remote()`          does what the script's `remote` says: "finished" (default), "ctrl-c", or "lost" for the
                               client's own ConnectionError.

Each app that came up adds a line to `<folder>/up.jsonl`: its name, and for each of its functions the files its own image
asks for, how many layers of local files that image has and whether the image under them is the one `go1 image` builds.
Each call of a function adds a line to `<folder>/remote.jsonl`: what it was called with.
"""
from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from pathlib import Path


def main() -> int:
    seen, script = Path(sys.argv[1]), json.loads(sys.argv[2])
    argv = sys.argv[4:]
    seen.mkdir(parents=True, exist_ok=True)

    import subprocess

    import modal
    from modal._image import _Image
    from modal._utils.async_utils import synchronizer
    from modal.mount import _Mount

    from go1_two_policies import cli
    from go1_two_policies.simulator import app, image

    installed = synchronizer._translate_in(image.installed)

    def enclosed(loader, name: str):
        """What a loader of the client holds under one of its own names: an image's files to copy, or the images under it."""
        held = dict(zip(loader.__code__.co_freevars, loader.__closure__ or ()))
        return held[name].cell_contents if name in held else None

    def image_of(function) -> dict:
        """The image one function runs in, and every local file that this function, that image and the images under it ask for."""
        function = synchronizer._translate_in(function)
        found = [d for d in function.deps() if isinstance(d, _Image)]
        layers, at = 0, found[0]
        while repr(at).startswith("Image(local files)"):
            at = at.deps()[0]
            layers += 1
        seen, mounts, todo = set(), [], [function]
        while todo:
            one = todo.pop()
            if id(one) in seen:
                continue
            seen.add(id(one))
            if isinstance(one, _Mount):
                mounts.append(one)
            if isinstance(one, _Image):
                under = enclosed(one._load, "base_images") or {}
                if enclosed(one._load, "_do_assert_no_mount_layers") and any(repr(b).startswith("Image(local files)") for b in under.values()):
                    raise modal.exception.InvalidError("An image tried to run a build step after using `image.add_local_*` to include local files.")
                copied = enclosed(one._load, "context_mount_function")
                copied = copied() if copied else None
                if copied is not None:
                    todo.append(copied)
            todo.extend(one.deps())
        files = sorted(str(remote) for mount in mounts for entry in mount._entries or [] for _, remote in entry.get_files_to_upload())
        return {"layers": layers, "installed": at is installed, "files": files}

    @contextmanager
    def run(self, *a, **k):
        functions = {name: image_of(f) for name, f in self.registered_functions.items()}
        with open(seen / "up.jsonl", "a") as out:
            out.write(json.dumps({"app": self.name, "functions": functions}) + "\n")
        try:
            yield self
        except KeyboardInterrupt:
            if script.get("closing") == "fails":
                raise RuntimeError("disconnect failed")
            return

    def remote(self, *a, **k):
        with open(seen / "remote.jsonl", "a") as out:
            out.write(json.dumps({"args": list(a)}) + "\n")
        how = script.get("remote", "finished")
        if how == "ctrl-c":
            raise KeyboardInterrupt
        if how == "lost":
            raise modal.exception.ConnectionError("Deadline exceeded")
        return how

    real_run = subprocess.run

    def run_program(cmd, *a, **k):
        if list(cmd[1:]) == ["-m", "modal", "app", "list", "--json"]:
            return subprocess.CompletedProcess(cmd, 0, json.dumps(script.get("apps", [])), "")
        return real_run(cmd, *a, **k)

    subprocess.run = run_program
    modal.App.run = run
    modal.Function.remote = remote
    app.paths_on_the_volume = lambda: list(script.get("volume", []))

    def no_file(path):
        raise FileNotFoundError(path)

    app.file_on_the_volume = no_file
    try:
        code = cli.main(argv)
    except SystemExit as e:
        code = e.code
    return code if isinstance(code, int) else 0 if code is None else 1


if __name__ == "__main__":
    sys.exit(main())

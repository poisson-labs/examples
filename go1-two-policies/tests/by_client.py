"""Runs one `go1` command with the launcher's own way to Modal and Modal's own client, kept from Modal's server.

    python by_client.py <folder for what was seen> <script as JSON> -- <the command's own arguments>

Nothing stands in for the launcher here: its `OnModal`, its app, its image and the client's settings, classes and errors
are the installed ones. Three calls of the client would reach Modal's server, and those are replaced:

  the volume's list            is the script's `volume` (default: empty)
  `App.run()`                  comes up without a server. As it does, every local file that the app's definition asked the
                               client for is listed by the client's own `get_files_to_upload`, which raises for a file that
                               is not there, as it does when a real app starts. It ends as modal/runner.py does: on Ctrl-C
                               inside it, it disconnects and returns quietly, and when the script says
                               `"closing": "fails"` that disconnect raises instead.
  `Function.remote()`          does what the script's `remote` says: "finished" (default), "ctrl-c", or "lost" for the
                               client's own ConnectionError.

Each app that came up adds a line to `<folder>/up.jsonl`: its name, the files listed, and for each of its functions how
many layers of local files its image has and whether the image under them is the one `go1 image` builds.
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

    import modal
    from modal._utils.async_utils import synchronizer
    from modal.mount import _Mount

    entries, real_new = [], _Mount._new

    def new(listed=[]):
        entries.extend(listed)
        return real_new(listed)

    _Mount._new = staticmethod(new)

    from go1_two_policies import cli
    from go1_two_policies.simulator import app, image

    installed = synchronizer._translate_in(image.installed)

    def image_of(function) -> dict:
        found = [d for d in synchronizer._translate_in(function).deps() if type(d).__name__ == "_Image"]
        layers, at = 0, found[0]
        while repr(at).startswith("Image(local files)"):
            at = at.deps()[0]
            layers += 1
        return {"layers": layers, "installed": at is installed}

    @contextmanager
    def run(self, *a, **k):
        files = sorted(str(remote) for entry in entries for _, remote in entry.get_files_to_upload())
        with open(seen / "up.jsonl", "a") as out:
            out.write(json.dumps({"app": self.name, "files": files,
                                  "functions": {name: image_of(f) for name, f in self.registered_functions.items()}}) + "\n")
        try:
            yield self
        except KeyboardInterrupt:
            if script.get("closing") == "fails":
                raise RuntimeError("disconnect failed")
            return

    def remote(self, *a, **k):
        how = script.get("remote", "finished")
        if how == "ctrl-c":
            raise KeyboardInterrupt
        if how == "lost":
            raise modal.exception.ConnectionError("Deadline exceeded")
        return how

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

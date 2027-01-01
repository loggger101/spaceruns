"""Everything that must still be true before a cell, asked without importing
any of the model: importing it installs its pins into the shared Python."""
import ast
import base64
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess

# The files a cell runs in the checkout.  The model itself is ENGINE, a package
# requirements.txt pins, in every checkout since master v1.105.0; before that it
# is modules/calc.py.
MODEL_PATHS = ("master.py", "modules", "run_pipeline.py", "requirements.txt",
               "requirements-rust.txt")
ENGINE = "spacemission"
MIN_FREE_GB = 8.0
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# What each class of asteroid is made of, beside a catalog that has only the
# class; and the name its release gives that file.
COMPOSITION, PUBLISHED_AS = "catalog_composition.csv", "composition.csv"
_PIN = re.compile(r"^([A-Za-z0-9_.-]+)\s*@\s*git\+\S+?@([^\s#@]+)")
_NAMED = re.compile(r"^([A-Za-z0-9_.-]+)\s*@\s*\S")


def _literal(path, name):
    """The string a file gives a field, read from its source."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if (isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            return node.value.value
    raise ValueError("%s gives no %s" % (path, name))


def _module(model, name):
    """A stage's file in the checkout."""
    return os.path.join(model, "modules", name + ".py")


def calc_version(model):
    """The release of the model this checkout runs.  A ValueError where the
    engine it pins is not the one installed: that one's version is not its."""
    if ENGINE not in pins(model):
        return _literal(_module(model, "calc"), "pipeline_version")
    wrong = pin_problem(model)
    if wrong:
        raise ValueError(wrong)
    folder = os.path.dirname(importlib.util.find_spec(ENGINE).origin)
    # The settings have a file of their own from spacemission 0.2.0.
    own = os.path.join(folder, "settings.py")
    return _literal(own if os.path.exists(own) else os.path.join(folder, "calc.py"),
                    "pipeline_version")


def price_release(model):
    """The price release this checkout pins."""
    return _literal(_module(model, "mineral_value"), "price_release")


def catalog_release(model):
    """The catalog release this checkout pins."""
    return _literal(_module(model, "catalog"), "catalog_release")


def master_version(model):
    """The release of the checkout as a whole."""
    with open(os.path.join(model, "master.py"), encoding="utf-8") as fh:
        found = re.search(r'^MASTER_VERSION = "([^"]+)"', fh.read(), re.M)
    if not found:
        raise ValueError("%s gives no MASTER_VERSION" % os.path.join(model, "master.py"))
    return found.group(1)


def pins(model):
    """Each package `requirements.txt` pins to a git tag, and the tag."""
    with open(os.path.join(model, "requirements.txt"), encoding="utf-8") as fh:
        found = [_PIN.match(line.strip()) for line in fh]
    return {m.group(1): m.group(2) for m in found if m}


def binaries(model):
    """The compiled modules this checkout's Rust is, from the file that installs it."""
    path = os.path.join(model, "requirements-rust.txt")
    with open(path, encoding="utf-8") as fh:
        found = sorted({m.group(1) for m in map(_NAMED.match, fh) if m})
    if not found:
        raise ValueError("%s names no compiled module" % path)
    return found


def installed(name):
    """(version, git tag) of an installed package; None for what is not known."""
    try:
        dist = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return None, None
    origin = json.loads(dist.read_text("direct_url.json") or "{}")
    return dist.version, origin.get("vcs_info", {}).get("requested_revision")


def edited(name):
    """An installed package's files that are not what pip wrote, by the sha256
    pip recorded for each."""
    dist, out = importlib.metadata.distribution(name), []
    # RECORD itself, because `dist.files` leaves out a file that is gone.
    for file, said, *_size in csv.reader((dist.read_text("RECORD") or "").splitlines()):
        if not said.startswith("sha256="):
            continue
        path, want = str(dist.locate_file(file)), said[len("sha256="):]
        have = os.path.exists(path) and base64.urlsafe_b64encode(
            bytes.fromhex(_digest(path))).decode().rstrip("=")
        if have != want:
            out.append(file)
    return out


def pin_problem(model):
    """Why importing this checkout would change the installed packages, or None."""
    wanted = pins(model)
    if not wanted:
        return "%s pins no package to a tag" % os.path.join(model, "requirements.txt")
    for name, tag in wanted.items():
        version, have = installed(name)
        if have != tag or "v%s" % version != tag:
            return ("%s is %s here (version %s), and this checkout pins %s; "
                    "running it would replace the installed one"
                    % (name, have or "not from a git tag", version, tag))
        files = edited(name)
        if files:
            return "the installed %s is not %s as pip wrote it: %s" % (
                name, tag, ", ".join(files[:6]))
    return None


def _digest(path):
    """sha256 of a file."""
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def binary_digest(name):
    """sha256 of a compiled module's one library, or None where there is not one."""
    spec = importlib.util.find_spec(name)
    if not (spec and spec.origin):
        return None
    folder = os.path.dirname(spec.origin)
    found = [f for f in os.listdir(folder) if f.endswith((".pyd", ".so"))]
    return _digest(os.path.join(folder, found[0])) if len(found) == 1 else None


def free_gb(path):
    """Free space on the drive holding `path`, which need not exist yet; None
    where the drive itself is not there."""
    while not os.path.exists(path):
        above = os.path.dirname(path)
        if above == path:
            return None
        path = above
    return shutil.disk_usage(path).free / 1e9


def _inputs(places):
    """Every file a cell reads that is not code, relative to the inputs folder."""
    folders = ("transportation", os.path.join("mineral_value", price_release(places.model)))
    out = ["asteroid_catalog.csv"]
    if os.path.exists(os.path.join(places.inputs, COMPOSITION)):
        out.append(COMPOSITION)
    for folder in folders:
        for at, _dirs, names in os.walk(os.path.join(places.inputs, folder)):
            out += [os.path.relpath(os.path.join(at, n), places.inputs) for n in names]
    return sorted(p.replace(os.sep, "/") for p in out)


def _catalog_manifest(places):
    """Stage 1's note beside the catalog; {} where there is none."""
    path = os.path.join(places.inputs, "catalog_manifest.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _catalog_is(manifest, inputs):
    """Whether the catalog here has the bytes this manifest's release has, as one
    file or as the two it is split into."""
    said = {name: (manifest.get(name) or {}).get("sha256") for name in ("catalog_csv", "working_csv")}
    table = ((manifest.get("files") or {}).get(PUBLISHED_AS) or {}).get("sha256")
    have = inputs["asteroid_catalog.csv"]
    return have == said["catalog_csv"] or (
        have == said["working_csv"] and table == inputs.get(COMPOSITION, ""))


def _model(places, inputs):
    """The releases a record names.  The catalog's only when the file has the
    bytes of that release: a cut-down one came from it and is not it."""
    beside = _catalog_manifest(places)
    release = beside.get("release_tag") if _catalog_is(beside, inputs) else None
    return {"master_version": master_version(places.model),
            "pins": {"catalog_release": release,
                     "price_release": price_release(places.model), **pins(places.model)}}


def snapshot(settings, places):
    """What a run is measuring with, taken at its first launch."""
    inputs = {p: _digest(os.path.join(places.inputs, *p.split("/")))
              for p in _inputs(places)}
    return {
        "model": _model(places, inputs),
        "run_toml": settings.digest,
        "packages": {n: installed(n)[0] for n in (*pins(places.model), "numpy", "pandas")},
        "binaries": {n: binary_digest(n) for n in binaries(places.model)},
        "inputs": inputs}


def _git(model, *args):
    """git's lines, or a CalledProcessError; read-only commands only."""
    done = subprocess.run(["git", *args], cwd=model, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW, check=True)
    return done.stdout.split("\n")[:-1]


def _code_problem(settings, places):
    """How the model's files differ from the commit this run measures."""
    try:
        moved = _git(places.model, "diff", "--name-only", settings.commit, "--", *MODEL_PATHS)
        moved += _git(places.model, "ls-files", "--others", "--exclude-standard",
                      "--", *MODEL_PATHS)
    except subprocess.CalledProcessError as exc:
        return "git cannot compare %s with %s: %s" % (
            places.model, settings.commit, exc.stderr.strip())
    if moved:
        return "the model's files are not %s's: %s" % (settings.commit, ", ".join(moved[:6]))
    return None


def priced(places):
    """The destinations the pinned price release has a table for."""
    with open(os.path.join(places.inputs, "mineral_value", price_release(places.model),
                           "manifest.json"), encoding="utf-8") as fh:
        return {entry.get("destination") for entry in json.load(fh)["files"].values()}


def _missing(settings, places):
    """What a cell of this run would look for and not find."""
    release = price_release(places.model)
    base = os.path.join(places.inputs, "mineral_value", release)
    for path in (os.path.join(places.inputs, "asteroid_catalog.csv"),
                 os.path.join(places.inputs, "transportation"),
                 os.path.join(base, "manifest.json")):
        if not os.path.exists(path):
            return "%s is not there" % path
    have, pin = _catalog_manifest(places).get("release_tag"), catalog_release(places.model)
    if have not in (None, pin):
        return ("the catalog in %s is %s, and this checkout pins %s; its Stage 1 "
                "installs that one" % (places.inputs, have, pin))
    have = priced(places)
    without = [d for d in settings.destinations if d not in have]
    if without:
        return "%s has no prices for %s" % (release, ", ".join(without))
    for name in binaries(places.model):
        if binary_digest(name) is None:
            return "%s is not installed; a run uses Rust" % name
    return None


def _no_room(places):
    """Which of the two folders a cell writes to could not hold it, or None."""
    for path in (places.work, places.cells):
        free = free_gb(path)
        if free is None:
            return "%s is on a drive that is not there" % path
        if free < MIN_FREE_GB:
            return "%.1f GB free at %s, and a cell needs %.0f" % (free, path, MIN_FREE_GB)
    return None


def _moved(launched, now):
    """What has changed since this run's first cell, or None."""
    if now["run_toml"] != launched["run_toml"]:
        return "run.toml was edited after this run started; give the new one a name of its own"
    for kind in ("packages", "binaries", "inputs"):
        was, is_ = launched[kind], now[kind]
        bad = sorted(k for k in set(was) | set(is_) if was.get(k) != is_.get(k))
        if bad:
            said = ["%s was %s, now %s" % (k, was.get(k), is_.get(k)) for k in bad[:6]]
            return "%s changed since this run started: %s" % (kind, "; ".join(said))
    return None


def changed(settings, places, launched):
    """What a cell runs that is not what this run measures, or None.  Asked
    before a cell and again after it: the workers read the model from disk
    long after the parent has."""
    return (pin_problem(places.model) or _code_problem(settings, places)
            or (launched and _moved(launched, snapshot(settings, places))) or None)


def problem(settings, places, launched):
    """The first reason a cell of this run must not start, or None."""
    return (pin_problem(places.model) or _code_problem(settings, places)
            or _missing(settings, places) or _no_room(places)
            or changed(settings, places, launched))

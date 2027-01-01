"""Publish a recorded run as a release of this repository: every archive, a
small copy of each for spaceview to open, the record and the checksums.

The release is a draft until GitHub's own sha256 of every file is the one here,
so nobody finds half of one.  Asked again, it carries on with the draft; one that
is out is never changed.
"""
import json
import os
import subprocess

from .archive import digest
from .places import fetch, online_only

GITHUB = "https://github.com/loggger101"
TERMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "terms.md")
SUMS, RECORD = "SHA256SUMS", "record.json"


class PublishError(Exception):
    """Something stops this run being published."""


def tag_of(run):
    """The release's tag."""
    return "results-" + run


def small_name(archive):
    """An archive's small copy, by name."""
    return archive[:-len(".csv.gz")] + "__small.csv.gz"


def archives(record, places):
    """[(path, sha256)] of each cell's archive, held to the record."""
    found = [(os.path.join(places.cells, d["archive"]), d["gz_sha256"])
             for d in record["done"]]
    gone = [path for path, _ in found if not os.path.exists(path)]
    if gone:
        raise PublishError("not there: %s" % ", ".join(gone))
    away = [path for path, _ in found if online_only(path)]
    if away and not places.download:
        raise PublishError("online-only, so publishing downloads %.0f MB and needs "
                           "--download: %s" % (sum(map(os.path.getsize, away)) / 1e6,
                                               ", ".join(away)))
    for path, sha in found:
        if path in away:
            fetch(path)
        if digest(path) != sha:
            raise PublishError("%s is not the archive the record names" % path)
    return found


def economies(record, places):
    """[(path, sha256)] of what each run of every hub at once flew, held to the record."""
    found = [(os.path.join(places.cells, "economy", name), sha) for d in record["done"]
             for name, sha in (d.get("economy") or {}).get("files", {}).items()]
    for path, sha in found:
        if not os.path.exists(path):
            raise PublishError("not there: %s" % path)
        if online_only(path):
            fetch(path)
        if digest(path) != sha:
            raise PublishError("%s is not the file the record names" % path)
    return found


def small_copies(record, places, folder):
    """[(path, sha256)] of each archive's small copy, made in `folder` if it is
    not there: it only gets its name once it is whole, and an archive never
    changes."""
    try:
        import spaceview
        from spaceview.small import SmallCopyError, write
    except ImportError as exc:
        raise PublishError("the small copies need spaceview: pip install -r "
                           "requirements-publish.txt (%s)" % exc) from exc
    catalog = os.path.join(places.inputs, "asteroid_catalog.csv")
    folder = os.path.join(folder, "spaceview-" + spaceview.__version__)
    os.makedirs(folder, exist_ok=True)
    made = []
    for cell in record["done"]:
        path = os.path.join(folder, small_name(cell["archive"]))
        if not os.path.exists(path):
            print("  making %s" % os.path.basename(path), flush=True)
            try:
                got = write(os.path.join(places.cells, cell["archive"]), catalog, path)
            except (OSError, SmallCopyError) as exc:
                raise PublishError("no small copy: %s" % exc) from exc
            if got["rows"] != cell["rows_out"]:
                os.remove(path)
                raise PublishError("%s has %d rows and the record says %d"
                                   % (cell["archive"], got["rows"], cell["rows_out"]))
        made.append((path, digest(path)))
    return made


def write_down(record, record_path, files, folder):
    """The checksums and the record beside them, as two more files."""
    with open(record_path, "rb") as fh:
        kept = fh.read()
    sums = "".join("%s  %s\n" % (sha, os.path.basename(path)) for path, sha in files)
    for name, data in ((RECORD, kept), (SUMS, sums.encode())):
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)
    return [(p, digest(p)) for p in (os.path.join(folder, RECORD), os.path.join(folder, SUMS))]


def notes(record, whole, small, economy=()):
    """The release's text: what was run, what came of it, what each file is, and
    the terms it is under."""
    import spaceview
    run, pins, first = record["run"], record["pins"], record["done"][0]
    out = ["What economicspace's Stage 4 found for every asteroid it could price: "
           "%s. The run is [`%s`](%s/spaceruns/tree/%s/runs/%s)."
           % (record["campaign"], run, GITHUB, tag_of(run), run), "",
           "Model: calc %s, economicspace [`%s`](%s/economicspace/commit/%s) (master v%s). "
           "Catalog: [`%s`](%s/AsteroidCatalog/releases/tag/%s). "
           "Prices: [`%s`](%s/spacevalue/releases/tag/%s)."
           % (first["calc_version"], record["commit"], GITHUB, record["commit"],
              record["master_version"], pins["catalog_release"], GITHUB,
              pins["catalog_release"], pins["price_release"], GITHUB, pins["price_release"]),
           "", "| cell | bodies | best mission | body | median body |", "|---|---|---|---|---|"]
    out += ["| `%s` | %s | %sx | %s | %sx |" % (
        d["cell"], format(d["rows_out"], ","), format(d["best_obj"], ",.4f"), d["winner"],
        format(d["median_obj"], ",.4f")) for d in record["done"]]
    out += ["", "A mission is given as its cost over its revenue: lower is better, and 1 "
            "breaks even.", "",
            "## Files", "",
            "Each cell is here twice. The **whole** result is what the model wrote, a row a "
            "body, sorted by profit; rank it by `total_cost_usd / gross_value_usd`. "
            "[What each column means](%s/spacemission#reading-profitability_catalogcsv)."
            % GITHUB, "",
            "The **small** copy has every body too, with fewer columns and the orbits "
            "added, and is all [spaceview](%s/spaceview) needs to show it. The costs, masses "
            "and model terms in it are for the best 5,000 bodies and blank for the rest." % GITHUB,
            "", "```",
            'pip install "spaceview @ git+%s/spaceview@v%s"' % (GITHUB, spaceview.__version__),
            "python -m spaceview %s" % os.path.basename(small[0][0]), "```", "",
            "| file | bytes | sha256 |", "|---|---|---|"]
    out += ["| `%s` | %s | `%s` |" % (os.path.basename(path),
                                       format(os.path.getsize(path), ","), sha)
            for pair in [*zip(whole, small), economy] for path, sha in pair]
    if economy:
        out += ["", "The `economy` files are the programmes flown to every hub at once, in "
                "the order they were picked, and what each hub bought."]
    out += ["", "`%s` has the same checksums for `sha256sum -c`, and `%s` is the run's own "
            "record." % (SUMS, RECORD), ""]
    with open(TERMS, encoding="utf-8") as fh:
        return "\n".join(out) + "\n" + fh.read()


def _gh(here, *args):
    """What GitHub's command line answers, run in this repository."""
    try:
        done = subprocess.run(["gh", *args], cwd=here, capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL)
    except OSError as exc:
        raise PublishError("cannot run gh, GitHub's command line: %s" % exc) from exc
    if done.returncode:
        raise PublishError("gh %s: %s" % (" ".join(args[:2]), done.stderr.strip()))
    return done.stdout


def _on_github(here, tag):
    """The release as GitHub has it, or None."""
    try:
        return json.loads(_gh(here, "release", "view", tag, "--json", "isDraft,url,assets"))
    except PublishError as exc:
        if "release not found" in str(exc):
            return None
        raise


def _differing(release, files):
    """The names whose bytes there are not the ones here, or are only in one."""
    there = {a["name"]: a.get("digest") for a in release["assets"]}
    here = {os.path.basename(path): "sha256:" + sha for path, sha in files}
    return sorted(n for n in {*there, *here} if there.get(n) != here.get(n))


def release(here, tag, title, text, files, commit):
    """Put it on GitHub, whole or not at all; its address."""
    found = _on_github(here, tag)
    if found and not found["isDraft"]:
        wrong = _differing(found, files)
        if wrong:
            raise PublishError("%s is out already, and its %s is not this one"
                               % (tag, ", ".join(wrong)))
        print("  %s is out already, and is these files" % tag)
        return found["url"]
    if not found:
        _gh(here, "release", "create", tag, "--draft", "--title", title, "--notes-file", text,
            "--target", commit)
        found = {"assets": []}
    for path, _ in files:
        name = os.path.basename(path)
        if name in _differing(found, files):
            print("  sending %s, %.0f MB" % (name, os.path.getsize(path) / 1e6), flush=True)
            _gh(here, "release", "upload", tag, path, "--clobber")
    wrong = _differing(_on_github(here, tag) or {"assets": []}, files)
    if wrong:
        raise PublishError("%s is still a draft: GitHub's copy of %s is not this one"
                           % (tag, ", ".join(wrong)))
    _gh(here, "release", "edit", tag, "--draft=false", "--notes-file", text)
    return _on_github(here, tag)["url"]

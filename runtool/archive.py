"""Keep a finished cell's result: compress it beside its final name, read it
back, and only then give it that name, once.  The columns a comparison reads go
into a small copy, in a folder of its own under the archives: nothing that lists
or globs the archives sees it, and an archive without one is read itself."""
import csv
import gzip
import hashlib
import itertools
import os
import shutil
import time

_CHUNK = 1 << 22
# How long a sync client or a reader may hold a file, in tries a second apart.
_PATIENCE = 600


class ArchiveTaken(Exception):
    """There is already a file of this name, and it is not replaced."""


class ArchiveDamaged(Exception):
    """The compressed copy does not hold what was compressed."""


def _sha(fh):
    """sha256 of an open binary file."""
    h = hashlib.sha256()
    while chunk := fh.read(_CHUNK):
        h.update(chunk)
    return h.hexdigest()


def digest(path):
    """sha256 of a file."""
    with open(path, "rb") as fh:
        return _sha(fh)


def digest_inside(path):
    """sha256 of what a gzip file holds."""
    with gzip.open(path, "rb") as fh:
        return _sha(fh)


def patiently(action, *args):
    """`action(*args)`, again each second while a file is held open."""
    for left in range(_PATIENCE, -1, -1):
        try:
            return action(*args)
        except PermissionError:
            if not left:
                raise
            time.sleep(1)


def rename_once(old, new):
    """Rename, raising FileExistsError rather than replacing `new`."""
    if os.name == "nt":
        os.rename(old, new)
    else:                       # rename(2) replaces; link(2) does not
        os.link(old, new)
        os.unlink(old)


def columns_of(archive_path):
    """Where an archive's small copy is, whether or not there is one."""
    folder, name = os.path.split(archive_path)
    return os.path.join(folder, "columns", name)


def for_comparing(archive_path):
    """What to open to compare missions: the small copy, or the archive."""
    small = columns_of(archive_path)
    return small if os.path.exists(small) else archive_path


def keep_columns(csv_path, archive_path, columns):
    """Write the small copy: those of `columns` the result has, read back.

    Called before the archive has its name, so one that is there already is
    from a try that a kill ended, and is written over.
    """
    final = columns_of(archive_path)
    part = final + ".part"
    os.makedirs(os.path.dirname(final), exist_ok=True)

    def kept(fh):
        """The result's rows, cut down."""
        rows = csv.reader(fh)
        head = next(rows)
        at = [n for n, name in enumerate(head) if name in columns]
        for row in itertools.chain([head], rows):
            yield [row[n] for n in at]

    with open(csv_path, encoding="utf-8", newline="") as src:
        with gzip.open(part, "wt", 6, encoding="utf-8", newline="") as dst:
            csv.writer(dst, lineterminator="\r\n").writerows(kept(src))
        src.seek(0)
        with gzip.open(part, "rt", encoding="utf-8", newline="") as back:
            same = all(a == b for a, b in itertools.zip_longest(kept(src), csv.reader(back)))
    if not same:
        os.remove(part)
        raise ArchiveDamaged("%s does not read back as %s" % (part, csv_path))
    patiently(os.replace, part, final)


def keep_economy(folder, archive_path, economy):
    """Keep the files of a run that flew every hub at once beside its archive, in a
    folder of their own; what the record says of them.

    `economy` is the model's word on them in its manifest.  They are a few kilobytes,
    so they stay as they are.  Called before the archive has its name, as
    `keep_columns` is, and writes over what a killed try left.
    """
    base, name = os.path.split(archive_path)
    os.makedirs(os.path.join(base, "economy"), exist_ok=True)
    files = {}
    for one in economy["files"].values():
        kept = "%s__%s" % (name[:-len(".csv.gz")], one["name"])
        final = os.path.join(base, "economy", kept)
        shutil.copyfile(os.path.join(folder, one["name"]), final + ".part")
        if digest(final + ".part") != one["sha256"]:
            os.remove(final + ".part")
            raise ArchiveDamaged("%s is not what the model wrote" % one["name"])
        patiently(os.replace, final + ".part", final)
        files[kept] = one["sha256"]
    return {**{k: v for k, v in economy.items() if k != "files"}, "files": files}


def store(csv_path, archive_path, note):
    """Archive a result and delete the raw file; the two sha256s.

    `note` is called with them before the file gets its final name, so a kill
    between the two leaves a record that says whose archive it is.
    """
    if os.path.exists(archive_path):
        raise ArchiveTaken(archive_path)
    part = archive_path + ".part"
    with open(csv_path, "rb") as src, gzip.open(part, "wb", compresslevel=6) as dst:
        shutil.copyfileobj(src, dst, _CHUNK)
    wanted = digest(csv_path)
    if digest_inside(part) != wanted:
        os.remove(part)
        raise ArchiveDamaged("%s does not read back as %s" % (part, csv_path))
    got = {"csv_sha256": wanted, "gz_sha256": digest(part)}
    note(got)
    try:
        patiently(rename_once, part, archive_path)
    except FileExistsError:
        os.remove(part)
        raise ArchiveTaken(archive_path) from None
    patiently(os.remove, csv_path)
    return got

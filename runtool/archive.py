"""Keep a finished cell's result: compress it beside its final name, read it
back, and only then give it that name, once."""
import gzip
import hashlib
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

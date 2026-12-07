"""UTF-8 documents and atomic writes for the file comparison demo."""

from __future__ import annotations

import codecs
from dataclasses import dataclass, field, replace
from hashlib import sha256
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class _FileVersion:
    device: int
    inode: int
    modified: int
    size: int
    digest: bytes

    @classmethod
    def from_bytes(cls, info: os.stat_result, contents: bytes) -> _FileVersion:
        return cls(
            info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size, sha256(contents).digest(),
        )


@dataclass(frozen=True)
class Document:
    text: str
    path: Path | None = None
    dirty: bool = False
    generation: int = 0
    _saved_text: str = field(default="", repr=False)
    _newline: str = field(default="\n", repr=False)
    _bom: bool = field(default=False, repr=False)
    _version: _FileVersion | None = field(default=None, repr=False)

    @classmethod
    def sample(cls, text: str, generation: int) -> Document:
        return cls(text=text, generation=generation, _saved_text=text)

    def with_text(self, text: str) -> Document:
        text = _normalize(text)
        if text == self.text:
            return self
        return replace(self, text=text, dirty=text != self._saved_text)


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _canonical_path(path: Path, *, strict: bool = False) -> Path:
    try:
        return Path(path).expanduser().resolve(strict=strict)
    except RuntimeError as error:
        raise ValueError(str(error)) from error


def _read(path: Path) -> tuple[bytes, os.stat_result]:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{path.name} is not a regular file.")
        contents = stream.read()
        latest = os.fstat(stream.fileno())
        if (info.st_mtime_ns, info.st_size) != (latest.st_mtime_ns, latest.st_size):
            raise OSError(f"{path.name} changed while it was being read.")
        return contents, latest


def load_document(path: Path, generation: int) -> Document:
    canonical = _canonical_path(path, strict=True)
    contents, info = _read(canonical)
    if b"\x00" in contents:
        raise ValueError(f"{canonical.name} appears to be binary. Choose a UTF-8 text file.")
    try:
        text = contents.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{canonical.name} is not valid UTF-8.") from error
    if "\u2029" in text:
        raise ValueError(f"{canonical.name} uses Unicode paragraph separators that Qt cannot preserve.")

    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    newline = max(("\n", "\r\n", "\r"), key={"\n": lf, "\r\n": crlf, "\r": cr}.__getitem__)
    normalized = _normalize(text)
    return Document(
        text=normalized,
        path=canonical,
        generation=generation,
        _saved_text=normalized,
        _newline=newline,
        _bom=contents.startswith(codecs.BOM_UTF8),
        _version=_FileVersion.from_bytes(info, contents),
    )


def _check_unchanged(path: Path, version: _FileVersion) -> os.stat_result:
    try:
        contents, info = _read(path)
    except FileNotFoundError as error:
        raise OSError(f"{path.name} was removed since it was opened or saved.") from error
    if _FileVersion.from_bytes(info, contents) != version:
        raise OSError(f"{path.name} changed on disk since it was opened or saved.")
    return info


def _atomic_write(path: Path, contents: bytes, version: _FileVersion | None) -> _FileVersion:
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".file-compare-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        if version is None:
            # Linking into place also fails atomically if the name now exists.
            os.link(temporary, path)
        else:
            info = _check_unchanged(path, version)
            temporary.chmod(stat.S_IMODE(info.st_mode))
            os.replace(temporary, path)
        return _FileVersion.from_bytes(path.stat(), contents)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _same_file(first: Path, second: Path) -> bool:
    if first == second:
        return True
    try:
        return first.samefile(second)
    except FileNotFoundError:
        return False


def save_document(
    document: Document, other: Document, path: Path | None = None, *, overwrite: bool = False,
) -> Document:
    target = document.path if path is None else _canonical_path(path)
    if target is None:
        raise ValueError("Choose a file path to save this document.")
    if other.path is not None and _same_file(target, other.path):
        raise ValueError("Choose a different path. This file is open in the other pane.")
    if target == document.path:
        version = document._version
        if version is not None and not document.dirty:
            _check_unchanged(target, version)
            return document
    else:
        if document.path is not None and _same_file(target, document.path):
            raise ValueError("Choose a different path. This path aliases the current document.")
        version = None
        if overwrite:
            try:
                previous, info = _read(target)
            except FileNotFoundError:
                pass
            else:
                version = _FileVersion.from_bytes(info, previous)

    encoding = "utf-8-sig" if document._bom else "utf-8"
    contents = document.text.replace("\n", document._newline).encode(encoding)
    try:
        version = _atomic_write(target, contents, version)
    except FileExistsError as error:
        raise FileExistsError(f"{target.name} already exists. Choose a new file name.") from error
    return replace(document, path=target, dirty=False, _saved_text=document.text, _version=version)

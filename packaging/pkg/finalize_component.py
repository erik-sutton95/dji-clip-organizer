#!/usr/bin/env python3
"""Rewrite a pkgbuild component package so it can be installed per-user.

macOS stamps com.apple.provenance on staged files. pkgbuild stores those
attributes as AppleDouble (._*) entries, which would land in the user's
home folder. This tool expands the component, drops those entries, rebuilds
the Payload with COPYFILE_DISABLE set, writes a Bom owned by 0/0, and sets
PackageInfo auth to none so a CurrentUserHome install does not ask for an
administrator password.
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def extract_payload(payload: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["COPYFILE_DISABLE"] = "1"
    with payload.open("rb") as fh:
        gzip = subprocess.Popen(
            ["gzip", "-dc"],
            stdin=fh,
            stdout=subprocess.PIPE,
            env=env,
        )
        try:
            run(["cpio", "-idmu"], cwd=dest, stdin=gzip.stdout, env=env, stdout=subprocess.DEVNULL)
        finally:
            gzip.stdout.close()
            if gzip.wait() != 0:
                raise SystemExit("gzip failed while extracting the package payload")


def delete_appledouble(root: Path) -> None:
    for path in sorted(root.rglob("._*"), key=lambda p: len(p.parts), reverse=True):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()


def repack_payload(src: Path, dest: Path) -> None:
    env = os.environ.copy()
    env["COPYFILE_DISABLE"] = "1"
    find = subprocess.Popen(
        ["find", ".", "-print"],
        cwd=src,
        stdout=subprocess.PIPE,
        env=env,
    )
    cpio = subprocess.Popen(
        ["cpio", "-o", "-H", "odc"],
        cwd=src,
        stdin=find.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    find.stdout.close()
    with dest.open("wb") as out:
        gzip = subprocess.Popen(
            ["gzip", "-c"],
            stdin=cpio.stdout,
            stdout=out,
            env=env,
        )
        cpio.stdout.close()
        if gzip.wait() != 0 or cpio.wait() != 0 or find.wait() != 0:
            raise SystemExit("failed to rebuild the package payload")


def lsbom_rows(bom: Path) -> list[str]:
    out = subprocess.check_output(["lsbom", str(bom)], text=True)
    return [line for line in out.splitlines() if line]


def write_bom(payload: Path, bom: Path) -> int:
    run(["mkbom", str(payload), str(bom)])
    uid = payload.stat().st_uid
    gid = payload.stat().st_gid
    if uid != 0 or gid != 0:
        data = bytearray(bom.read_bytes())
        needle = uid.to_bytes(4, "big") + gid.to_bytes(4, "big")
        replacement = b"\x00" * 8
        count = data.count(needle)
        rows_before = len(lsbom_rows(bom))
        if count != rows_before:
            raise SystemExit(
                f"BOM ownership patch expected {rows_before} uid/gid pairs, found {count}"
            )
        data = data.replace(needle, replacement)
        bom.write_bytes(data)
        rows = lsbom_rows(bom)
        owners = set()
        for line in rows:
            parts = line.split("\t")
            if len(parts) >= 3:
                owners.add(parts[2])
        if len(rows) != rows_before:
            raise SystemExit("BOM ownership patch changed the file list")
        if owners != {"0/0"}:
            raise SystemExit(f"BOM ownership patch left unexpected owners: {sorted(owners)}")
    return len(lsbom_rows(bom))


def install_kbytes(payload: Path) -> int:
    total = 0
    for dirpath, dirnames, filenames in os.walk(payload):
        dirnames[:] = [d for d in dirnames if d != "._" and not d.startswith("._")]
        for name in filenames:
            if name.startswith("._"):
                continue
            path = Path(dirpath) / name
            try:
                st = path.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
    return (total + 1023) // 1024


def update_package_info(info: Path, file_count: int, kbytes: int) -> None:
    text = info.read_text(encoding="utf-8")
    text = text.replace('auth="root"', 'auth="none"')
    if 'auth="none"' not in text:
        text = re.sub(r'\bauth="[^"]*"', 'auth="none"', text)
        if 'auth="none"' not in text:
            text = text.replace("<pkg-info ", '<pkg-info auth="none" ', 1)
    text = re.sub(r'numberOfFiles="[^"]*"', f'numberOfFiles="{file_count}"', text)
    text = re.sub(r'installKBytes="[^"]*"', f'installKBytes="{kbytes}"', text)
    info.write_text(text, encoding="utf-8")


def finalize(component_pkg: Path) -> None:
    component_pkg = component_pkg.resolve()
    work = component_pkg.parent / f".finalize-{component_pkg.stem}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    expanded = work / "expanded"
    payload = work / "payload"
    run(["pkgutil", "--expand", str(component_pkg), str(expanded)])
    extract_payload(expanded / "Payload", payload)
    delete_appledouble(payload)
    delete_appledouble(expanded)
    remaining = list(payload.rglob("._*"))
    if remaining:
        raise SystemExit(f"AppleDouble files remain in the payload: {remaining[:5]}")
    repack_payload(payload, expanded / "Payload")
    file_count = write_bom(payload, expanded / "Bom")
    update_package_info(expanded / "PackageInfo", file_count, install_kbytes(payload))
    finalized = work / "finalized.pkg"
    run(["pkgutil", "--flatten", str(expanded), str(finalized)])
    os.replace(finalized, component_pkg)
    shutil.rmtree(work)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] in {"-h", "--help"}:
        print("Usage: finalize_component.py <component.pkg>", file=sys.stderr)
        return 2
    finalize(Path(argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

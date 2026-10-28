"""Read-only verification injected into candidate containers before generation."""
import hashlib,pathlib

def verify(root,expected):
    root=pathlib.Path(root).resolve()
    if not expected:raise RuntimeError('No expected image files supplied')
    for relative,digest in expected.items():
        path=(root/relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():raise RuntimeError('Missing or unsafe image source: '+relative)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise RuntimeError('Image source differs from staged manifest: '+relative)
    return len(expected)

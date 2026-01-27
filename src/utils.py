import os
import re
import platform
from pathlib import Path

from .constants import MAX_PATH_LENGTH_WINDOWS


def is_heic(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in {".heic", ".heif"}


def sanitize_filename(name: str) -> str:
    """Remove or replace characters that are invalid in filenames."""
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    sanitized = re.sub(invalid_chars, '_', name)
    sanitized = sanitized.strip('. ')
    if not sanitized:
        sanitized = "unnamed"
    return sanitized


def check_output_writable(path: Path) -> tuple[bool, str]:
    """Check if we can write to the output directory."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        test_file = path / f".write_test_{os.getpid()}"
        test_file.touch()
        test_file.unlink()
        return True, ""
    except PermissionError:
        return False, f"Permission denied: Cannot write to {path}"
    except OSError as e:
        return False, f"Cannot write to {path}: {e}"


def is_path_too_long(path: Path) -> bool:
    """Check if path exceeds Windows limit (relevant for cross-platform)."""
    if platform.system() == "Windows":
        return len(str(path)) > MAX_PATH_LENGTH_WINDOWS
    return False


def count_potential_duplicates(selected_files: list[Path], output_path: Path, base_root: Path) -> int:
    """Count how many files would have duplicate names (existing or same-name conflicts)."""
    seen_names: dict[Path, set[str]] = {}
    duplicates = 0
    
    for src in selected_files:
        try:
            rel_parent = src.parent.relative_to(base_root)
            out_dir = output_path / rel_parent
        except ValueError:
            out_dir = output_path
        
        if out_dir not in seen_names:
            seen_names[out_dir] = set()
        
        stem = sanitize_filename(src.stem)
        base_key = stem.lower()
        out_file = out_dir / f"{stem}.jpg"
        
        if out_file.exists() or base_key in seen_names[out_dir]:
            duplicates += 1
        
        seen_names[out_dir].add(base_key)
    
    return duplicates


def unique_out_path(out_dir: Path, src_stem: str, name_counters: dict[str, int] = None, skip_duplicates: bool = False) -> tuple[Path, bool, bool]:
    """
    Generate unique output path efficiently using counter tracking.
    
    Returns: (path, was_renamed, should_skip)
    - was_renamed: True if name had to be modified
    - should_skip: True if skip_duplicates is True and this is a duplicate
    """
    if name_counters is None:
        name_counters = {}
    
    base_key = src_stem.lower()
    
    if base_key not in name_counters:
        base = out_dir / f"{src_stem}.jpg"
        if not base.exists():
            name_counters[base_key] = 1
            return base, False, False
        if skip_duplicates:
            name_counters[base_key] = 1
            return base, False, True
        name_counters[base_key] = 1
    
    if skip_duplicates:
        return out_dir / f"{src_stem}.jpg", False, True
    
    count = name_counters[base_key]
    name_counters[base_key] += 1
    
    cand = out_dir / f"{src_stem}_{count}.jpg"
    
    while cand.exists():
        count += 1
        name_counters[base_key] = count + 1
        cand = out_dir / f"{src_stem}_{count}.jpg"
    
    return cand, True, False


def compute_base_root(dropped_paths: list[Path]) -> Path:
    roots: list[str] = []
    for p in dropped_paths:
        roots.append(str(p) if p.is_dir() else str(p.parent))
    return Path(os.path.commonpath(roots))


def gather_heic_files(dropped_paths: list[Path], out_root: Path) -> list[Path]:
    heics: list[Path] = []
    seen_real_paths: set[str] = set()
    for p in dropped_paths:
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_symlink():
                    continue
                if out_root in f.parents:
                    continue
                if is_heic(f):
                    real_path = str(f.resolve())
                    if real_path not in seen_real_paths:
                        seen_real_paths.add(real_path)
                        heics.append(f)
        elif is_heic(p):
            if p.is_symlink():
                continue
            if out_root not in p.parents:
                real_path = str(p.resolve())
                if real_path not in seen_real_paths:
                    seen_real_paths.add(real_path)
                    heics.append(p)
    return heics

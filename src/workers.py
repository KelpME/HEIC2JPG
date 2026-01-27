import shutil
from pathlib import Path
from datetime import datetime

from PyQt5.QtCore import QThread, pyqtSignal

from .constants import MAX_IMAGE_DIMENSION
from .utils import check_output_writable, sanitize_filename, unique_out_path, is_path_too_long


class ConvertWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    done = pyqtSignal(int, int, int, int, int)  # found, converted, failed, skipped, renamed

    def __init__(self, selected_files: list[Path], output_path: Path, base_root: Path, 
                 skip_duplicates: bool = False):
        super().__init__()
        self.selected_files = selected_files
        self.output_path = output_path
        self.base_root = base_root
        self.skip_duplicates = skip_duplicates
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            from PIL import Image, ImageOps
            from PIL.ExifTags import TAGS
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception as e:
            self.status.emit(f"Missing conversion deps: {e}")
            self.done.emit(0, 0, 1, 0, 0)
            return

        out_root = self.output_path
        
        writable, err_msg = check_output_writable(out_root)
        if not writable:
            self.status.emit(err_msg)
            self.done.emit(0, 0, 1, 0, 0)
            return

        found = len(self.selected_files)
        if found == 0:
            self.progress.emit(0)
            self.status.emit("No files selected for conversion.")
            self.done.emit(0, 0, 0, 0, 0)
            return

        total_size = sum(f.stat().st_size for f in self.selected_files if f.exists())
        estimated_output_size = int(total_size * 0.8)
        
        try:
            free_space = shutil.disk_usage(out_root).free
            if free_space < estimated_output_size:
                self.status.emit(f"Insufficient disk space. Need ~{estimated_output_size // (1024*1024)}MB, have {free_space // (1024*1024)}MB")
                self.done.emit(found, 0, 0, found, 0)
                return
        except OSError:
            pass

        converted = 0
        failed = 0
        skipped = 0
        renamed = 0
        
        name_counters_by_dir: dict[Path, dict[str, int]] = {}

        for idx, src in enumerate(self.selected_files, start=1):
            if self._cancelled:
                skipped = found - idx + 1
                self.status.emit(f"Cancelled. {converted} converted, {skipped} skipped.")
                break

            try:
                if not src.exists():
                    raise FileNotFoundError(f"File not found: {src.name}")
                
                if src.stat().st_size == 0:
                    raise ValueError(f"Empty file: {src.name}")
                
                rel_parent = src.parent.relative_to(self.base_root)
                out_dir = out_root / rel_parent
                out_dir.mkdir(parents=True, exist_ok=True)
                
                if out_dir not in name_counters_by_dir:
                    name_counters_by_dir[out_dir] = {}

                try:
                    heif_file = pillow_heif.open_heif(src, convert_hdr_to_8bit=True)
                except Exception as e:
                    err_str = str(e).lower()
                    if "not a heif" in err_str or "invalid" in err_str or "signature" in err_str:
                        raise ValueError(f"Not a valid HEIC file: {src.name}")
                    raise
                
                num_images = len(heif_file)
                
                try:
                    for frame_idx, heif_image in enumerate(heif_file):
                        if self._cancelled:
                            break
                        
                        width, height = heif_image.size
                        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                            self.status.emit(f"Warning: {src.name} is very large ({width}x{height}), may use lots of memory")
                        
                        if num_images > 1:
                            frame_stem = f"{src.stem}_frame{frame_idx + 1}"
                        else:
                            frame_stem = src.stem
                        
                        frame_stem = sanitize_filename(frame_stem)
                        
                        out_path, was_renamed, should_skip = unique_out_path(
                            out_dir, frame_stem, name_counters_by_dir[out_dir], self.skip_duplicates
                        )
                        if should_skip:
                            skipped += 1
                            self.status.emit(f"Skipped duplicate: {src.name}")
                            continue
                        if was_renamed:
                            renamed += 1
                        
                        if is_path_too_long(out_path):
                            frame_stem = frame_stem[:50]
                            out_path, was_renamed, should_skip = unique_out_path(
                                out_dir, frame_stem, name_counters_by_dir[out_dir], self.skip_duplicates
                            )
                            if should_skip:
                                skipped += 1
                                continue
                            if was_renamed:
                                renamed += 1
                            if is_path_too_long(out_path):
                                raise OSError(f"Output path too long: {out_path}")
                        
                        im = Image.frombytes(
                            heif_image.mode,
                            heif_image.size,
                            heif_image.data,
                            "raw",
                        )
                        
                        exif_data = heif_image.info.get('exif')
                        
                        # Apply EXIF orientation to pixel data (handles Windows right-click rotation)
                        if exif_data:
                            im.info['exif'] = exif_data
                            im = ImageOps.exif_transpose(im)
                        
                        im_rgb = im.convert("RGB")
                        
                        save_kwargs = {
                            "format": "JPEG",
                            "quality": 90,
                            "optimize": True
                        }
                        if exif_data:
                            save_kwargs["exif"] = exif_data
                        
                        im_rgb.save(out_path, **save_kwargs)
                        
                        im.close()
                        im_rgb.close()
                finally:
                    del heif_file

                converted += 1
                if num_images > 1:
                    self.status.emit(f"Converted {converted}/{found}: {src.name} ({num_images} frames)")
                else:
                    self.status.emit(f"Converted {converted}/{found}: {src.name}")
            except FileNotFoundError as e:
                failed += 1
                self.status.emit(f"Not found: {src.name}")
            except ValueError as e:
                failed += 1
                self.status.emit(f"Invalid: {src.name} - {e}")
            except PermissionError:
                failed += 1
                self.status.emit(f"Permission denied: {src.name}")
            except OSError as e:
                failed += 1
                self.status.emit(f"Error: {src.name} - {e}")
            except Exception as e:
                failed += 1
                self.status.emit(f"Failed: {src.name}")

            self.progress.emit(int((idx / found) * 100))

        self.done.emit(found, converted, failed, skipped, renamed)


class OrganizedConvertWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    done = pyqtSignal(int, int, int, int, int)  # found, converted, failed, skipped, renamed

    def __init__(self, selected_files: list[Path], skip_duplicates: bool = False):
        super().__init__()
        self.selected_files = selected_files
        self.skip_duplicates = skip_duplicates
        self._cancelled = False
        self.date_suffix = datetime.now().strftime("%Y-%m-%d")

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            from PIL import Image, ImageOps
            from PIL.ExifTags import TAGS
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception as e:
            self.status.emit(f"Missing conversion deps: {e}")
            self.done.emit(0, 0, 1, 0, 0)
            return

        found = len(self.selected_files)
        if found == 0:
            self.progress.emit(0)
            self.status.emit("No files selected for conversion.")
            self.done.emit(0, 0, 0, 0, 0)
            return

        folders_with_heics: dict[Path, list[Path]] = {}
        for src in self.selected_files:
            parent = src.parent
            if parent not in folders_with_heics:
                folders_with_heics[parent] = []
            folders_with_heics[parent].append(src)

        for folder in folders_with_heics.keys():
            jpeg_folder = folder / f"JPEG_{self.date_suffix}"
            writable, err_msg = check_output_writable(jpeg_folder)
            if not writable:
                self.status.emit(err_msg)
                self.done.emit(0, 0, 1, 0, 0)
                return

        total_size = sum(f.stat().st_size for f in self.selected_files if f.exists())
        estimated_output_size = int(total_size * 0.8)

        converted = 0
        failed = 0
        skipped = 0
        renamed = 0
        processed = 0

        name_counters_by_dir: dict[Path, dict[str, int]] = {}

        for folder, files in folders_with_heics.items():
            if self._cancelled:
                break

            jpeg_folder = folder / f"JPEG_{self.date_suffix}"
            jpeg_folder.mkdir(parents=True, exist_ok=True)

            if jpeg_folder not in name_counters_by_dir:
                name_counters_by_dir[jpeg_folder] = {}

            for src in files:
                if self._cancelled:
                    skipped = found - processed
                    self.status.emit(f"Cancelled. {converted} converted, {skipped} skipped.")
                    break

                processed += 1

                try:
                    if not src.exists():
                        raise FileNotFoundError(f"File not found: {src.name}")

                    if src.stat().st_size == 0:
                        raise ValueError(f"Empty file: {src.name}")

                    try:
                        heif_file = pillow_heif.open_heif(src, convert_hdr_to_8bit=True)
                    except Exception as e:
                        err_str = str(e).lower()
                        if "not a heif" in err_str or "invalid" in err_str or "signature" in err_str:
                            raise ValueError(f"Not a valid HEIC file: {src.name}")
                        raise

                    num_images = len(heif_file)

                    try:
                        for frame_idx, heif_image in enumerate(heif_file):
                            if self._cancelled:
                                break

                            width, height = heif_image.size
                            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                                self.status.emit(f"Warning: {src.name} is very large ({width}x{height}), may use lots of memory")

                            if num_images > 1:
                                frame_stem = f"{src.stem}_frame{frame_idx + 1}"
                            else:
                                frame_stem = src.stem

                            frame_stem = sanitize_filename(frame_stem)

                            out_path, was_renamed, should_skip = unique_out_path(
                                jpeg_folder, frame_stem, name_counters_by_dir[jpeg_folder], self.skip_duplicates
                            )
                            if should_skip:
                                skipped += 1
                                self.status.emit(f"Skipped duplicate: {src.name}")
                                continue
                            if was_renamed:
                                renamed += 1

                            if is_path_too_long(out_path):
                                frame_stem = frame_stem[:50]
                                out_path, was_renamed, should_skip = unique_out_path(
                                    jpeg_folder, frame_stem, name_counters_by_dir[jpeg_folder], self.skip_duplicates
                                )
                                if should_skip:
                                    skipped += 1
                                    continue
                                if was_renamed:
                                    renamed += 1
                                if is_path_too_long(out_path):
                                    raise OSError(f"Output path too long: {out_path}")

                            im = Image.frombytes(
                                heif_image.mode,
                                heif_image.size,
                                heif_image.data,
                                "raw",
                            )

                            exif_data = heif_image.info.get('exif')

                            if exif_data:
                                im.info['exif'] = exif_data
                                im = ImageOps.exif_transpose(im)

                            im_rgb = im.convert("RGB")

                            save_kwargs = {
                                "format": "JPEG",
                                "quality": 90,
                                "optimize": True
                            }
                            if exif_data:
                                save_kwargs["exif"] = exif_data

                            im_rgb.save(out_path, **save_kwargs)

                            im.close()
                            im_rgb.close()
                    finally:
                        del heif_file

                    converted += 1
                    if num_images > 1:
                        self.status.emit(f"Converted {converted}/{found}: {src.name} ({num_images} frames)")
                    else:
                        self.status.emit(f"Converted {converted}/{found}: {src.name}")
                except FileNotFoundError as e:
                    failed += 1
                    self.status.emit(f"Not found: {src.name}")
                except ValueError as e:
                    failed += 1
                    self.status.emit(f"Invalid: {src.name} - {e}")
                except PermissionError:
                    failed += 1
                    self.status.emit(f"Permission denied: {src.name}")
                except OSError as e:
                    failed += 1
                    self.status.emit(f"Error: {src.name} - {e}")
                except Exception as e:
                    failed += 1
                    self.status.emit(f"Failed: {src.name}")

                self.progress.emit(int((processed / found) * 100))

        self.done.emit(found, converted, failed, skipped, renamed)


class ThumbnailWorker(QThread):
    thumbnail_ready = pyqtSignal(int, bytes, int, int)  # index, image_data, width, height
    thumbnail_failed = pyqtSignal(int)  # index
    batch_done = pyqtSignal()

    def __init__(self, file_paths: list[Path]):
        super().__init__()
        self.file_paths = file_paths
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            from PIL import Image
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:
            for idx in range(len(self.file_paths)):
                self.thumbnail_failed.emit(idx)
            self.batch_done.emit()
            return

        for idx, file_path in enumerate(self.file_paths):
            if self._cancelled:
                break
            try:
                with Image.open(file_path) as img:
                    img.thumbnail((160, 160), Image.Resampling.LANCZOS)
                    img = img.convert("RGB")
                    img_data = img.tobytes("raw", "RGB")
                    self.thumbnail_ready.emit(idx, img_data, img.width, img.height)
            except Exception:
                self.thumbnail_failed.emit(idx)

        self.batch_done.emit()

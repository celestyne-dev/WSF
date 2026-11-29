import os
import uuid as uuid_lib

from flask import current_app
from PIL import Image, ImageOps
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.media import Media, MediaVariant
from app.utils.responses import ApiError


class MediaService:
    """Validates, stores, and processes uploaded images on the Hostinger
    VPS filesystem. Flask only ever handles upload -> validate -> process
    -> persist metadata -> permissions; Nginx serves the resulting files
    directly from MEDIA_ROOT at MEDIA_URL in production (see
    app/__init__.py for the development-only Flask fallback route).
    """

    def __init__(self, app=None):
        self.app = app or current_app

    def _config(self, key):
        return self.app.config[key]

    def _variant_dir(self, subdir):
        path = os.path.join(self._config("MEDIA_ROOT"), subdir)
        os.makedirs(path, exist_ok=True)
        return path

    # Public, anonymous uploads (story submission photos) use strict=True:
    # the decoded image format must be one of these and match the
    # extension; the declared MIME type must agree; the pixel count is
    # capped (decompression bombs). The extension is only a first filter.
    STRICT_FORMATS = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}
    STRICT_MIME = {"JPEG": {"image/jpeg"}, "PNG": {"image/png"}, "WEBP": {"image/webp"}}
    STRICT_MAX_PIXELS = 40_000_000
    # Decoders Pillow may use, by allowed extension. Image.open() detects the
    # format from the bytes, not the extension, so without this a PSD, FITS,
    # TIFF, EPS... renamed to .jpg would reach that format's parser. Only the
    # formats WSF accepts are ever decoded (defence in depth on top of
    # keeping Pillow patched).
    DECODER_FORMATS = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "gif": "GIF"}

    def _decoders(self):
        allowed = self._config("ALLOWED_IMAGE_EXTENSIONS")
        return tuple(sorted({fmt for ext, fmt in self.DECODER_FORMATS.items() if ext in allowed}))

    def _open(self, source):
        return Image.open(source, formats=self._decoders())

    def validate(self, file_storage, strict=False):
        if not file_storage or not file_storage.filename:
            raise ApiError("No file provided.", 400, code="no_file")

        filename = file_storage.filename
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in self._config("ALLOWED_IMAGE_EXTENSIONS"):
            raise ApiError(f"File type .{ext} is not allowed.", 415, code="unsupported_media_type")

        file_storage.stream.seek(0, os.SEEK_END)
        size = file_storage.stream.tell()
        file_storage.stream.seek(0)
        if size > self._config("MAX_UPLOAD_SIZE"):
            raise ApiError("File exceeds the maximum upload size.", 413, code="file_too_large")

        try:
            image = self._open(file_storage.stream)
            image_format = image.format
            pixels = image.size[0] * image.size[1]
            image.verify()
        except Exception as exc:
            raise ApiError("File is not a valid image.", 415, code="invalid_image") from exc
        file_storage.stream.seek(0)

        if strict:
            expected = self.STRICT_FORMATS.get(ext)
            if expected is None or image_format != expected:
                raise ApiError("The file's contents don't match its type. Upload a JPEG, PNG or WebP image.",
                               415, code="invalid_image")
            declared = (file_storage.mimetype or "").lower()
            if declared and declared not in self.STRICT_MIME[expected]:
                raise ApiError("The file's declared type doesn't match the image.", 415, code="invalid_image")
            if pixels > self.STRICT_MAX_PIXELS:
                raise ApiError("This image is too large. Upload one under 40 megapixels.", 413, code="file_too_large")
            # Decode fully once: truncated or corrupt pixel data fails here,
            # not later during variant generation.
            try:
                with self._open(file_storage.stream) as full:
                    full.load()
            except Exception as exc:
                raise ApiError("File is not a valid image.", 415, code="invalid_image") from exc
            file_storage.stream.seek(0)

        return ext

    def _save_reencoded(self, file_storage, path, image_format):
        with self._open(file_storage.stream) as image:
            clean = ImageOps.exif_transpose(image)
            if image_format == "JPEG" and clean.mode not in ("RGB", "L"):
                clean = clean.convert("RGB")
            options = {"quality": 90} if image_format in ("JPEG", "WEBP") else {}
            clean.save(path, image_format, **options)
        file_storage.stream.seek(0)

    def save(self, file_storage, uploaded_by=None, alt_text=None, caption=None, credit=None, strict=False):
        """`strict=True` (public uploads): strict validation, and the stored
        "original" is re-encoded from the decoded pixels instead of copied
        byte for byte, so anything appended to the file (polyglot payloads)
        and all metadata (EXIF, including GPS location) are dropped."""
        ext = self.validate(file_storage, strict=strict)
        original_filename = secure_filename(file_storage.filename)
        file_uuid = str(uuid_lib.uuid4())
        stored_filename = f"{file_uuid}.{ext}"

        original_path = os.path.join(self._variant_dir("originals"), stored_filename)
        if strict:
            self._save_reencoded(file_storage, original_path, self.STRICT_FORMATS[ext])
        else:
            file_storage.save(original_path)

        base_image = ImageOps.exif_transpose(self._open(original_path))
        width, height = base_image.size
        media_url = self._config("MEDIA_URL").rstrip("/")

        media = Media(
            uuid=file_uuid,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=original_path,
            public_url=f"{media_url}/originals/{stored_filename}",
            mime_type=file_storage.mimetype or f"image/{ext}",
            original_format=ext,
            delivered_format="webp",
            width=width,
            height=height,
            file_size=os.path.getsize(original_path),
            alt_text=alt_text,
            caption=caption,
            credit=credit,
            uploaded_by_id=uploaded_by.id if uploaded_by else None,
        )
        db.session.add(media)
        db.session.flush()  # assign media.id for the variant rows below

        for variant_name, (max_w, max_h) in self._config("MEDIA_VARIANTS").items():
            variant_image = ImageOps.exif_transpose(self._open(original_path))
            if variant_image.mode not in ("RGB", "L"):
                variant_image = variant_image.convert("RGB")
            variant_image.thumbnail((max_w, max_h), Image.LANCZOS)

            variant_filename = f"{file_uuid}_{variant_name}.webp"
            variant_path = os.path.join(self._variant_dir(variant_name), variant_filename)
            variant_image.save(variant_path, "WEBP", quality=82)

            db.session.add(
                MediaVariant(
                    media_id=media.id,
                    variant=variant_name,
                    file_path=variant_path,
                    public_url=f"{media_url}/{variant_name}/{variant_filename}",
                    width=variant_image.width,
                    height=variant_image.height,
                    file_size=os.path.getsize(variant_path),
                )
            )

        db.session.commit()
        return media

    def delete(self, media):
        if media.is_referenced():
            raise ApiError("This file is still in use and cannot be deleted.", 409, code="media_in_use")

        paths = [media.file_path] + [variant.file_path for variant in media.variants]
        for path in paths:
            if os.path.exists(path):
                os.remove(path)

        db.session.delete(media)
        db.session.commit()

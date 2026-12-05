from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError
import base64
import binascii
import ipaddress
import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse


# Vercel rejects request bodies over 4.5 MB. Base64 adds ~33%, so a 3 MB image
# becomes ~4.0 MB of JSON. Limits below keep every request under Vercel's cap.
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_REQUEST_SIZE = 4_200_000   # whole JSON body
MAX_IMAGE_PIXELS = 20_000_000
MIN_THUMBNAIL_WIDTH = 50
MAX_THUMBNAIL_WIDTH = 1200
DEFAULT_THUMBNAIL_WIDTH = 300

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download_image(url):
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS image URLs are allowed.")

    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid image URL.")

    try:
        addresses = socket.getaddrinfo(
            parsed.hostname, None, type=socket.SOCK_STREAM
        )
    except socket.gaierror:
        raise ValueError("Could not resolve the image URL.")

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Image URL must point to a public address.")

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "ImageThumbnailService/1.0"}
    )

    opener = urllib.request.build_opener(NoRedirectHandler())

    try:
        with opener.open(request, timeout=8) as response:
            content_length = response.headers.get("Content-Length")

            if content_length and int(content_length) > MAX_IMAGE_BYTES:
                raise ValueError("Image is too large.")

            image_data = response.read(MAX_IMAGE_BYTES + 1)

    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("Unable to download the image.")

    if len(image_data) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large.")

    return image_data


def process_image(image_data, thumbnail_width=DEFAULT_THUMBNAIL_WIDTH):

    if type(thumbnail_width) is not int:
        raise ValueError("Thumbnail width must be a whole number.")

    if not MIN_THUMBNAIL_WIDTH <= thumbnail_width <= MAX_THUMBNAIL_WIDTH:
        raise ValueError(
            f"Thumbnail width must be between "
            f"{MIN_THUMBNAIL_WIDTH} and {MAX_THUMBNAIL_WIDTH} pixels."
        )

    if not image_data:
        raise ValueError("Image data is empty.")

    if len(image_data) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the 10 MB limit.")

    try:
        image = Image.open(BytesIO(image_data))

        if image.format not in ALLOWED_FORMATS:
            raise ValueError("Only JPEG, PNG and WEBP images are supported.")

        width, height = image.size

        if width * height > MAX_IMAGE_PIXELS:
            raise ValueError("Image dimensions are too large.")

        image.load()

    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("Invalid or corrupted image.")

    metadata = {
        "original_width": width,
        "original_height": height,
        "original_format": image.format,
        "original_size_bytes": len(image_data)
    }

    image = ImageOps.exif_transpose(image)   # respect phone-camera rotation
    image.thumbnail((thumbnail_width, thumbnail_width), Image.Resampling.LANCZOS)

    # Flatten transparency onto white (otherwise PNG alpha turns black in JPEG)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")

    output = BytesIO()

    image.save(
        output,
        format="JPEG",
        quality=85,
        optimize=True
    )

    thumbnail_bytes = output.getvalue()

    thumbnail_base64 = base64.b64encode(
        thumbnail_bytes
    ).decode("utf-8")

    metadata["thumbnail_width"] = image.width
    metadata["thumbnail_height"] = image.height
    metadata["thumbnail_size_bytes"] = len(thumbnail_bytes)

    result = {
        "success": True,
        "metadata": metadata,
        "thumbnail": "data:image/jpeg;base64," + thumbnail_base64
    }

    return result




def parse_request_body(body):
    """Validate the JSON body and return (image_bytes, thumbnail_width)."""
    request_data = json.loads(body)

    if not isinstance(request_data, dict):
        raise ValueError("JSON body must be an object.")

    image_base64 = request_data.get("image_base64")
    image_url = request_data.get("image_url")
    thumbnail_width = request_data.get("thumbnail_width", DEFAULT_THUMBNAIL_WIDTH)

    if type(thumbnail_width) is not int:
        raise ValueError("Thumbnail width must be a whole number.")

    if not MIN_THUMBNAIL_WIDTH <= thumbnail_width <= MAX_THUMBNAIL_WIDTH:
        raise ValueError(
            f"Thumbnail width must be between "
            f"{MIN_THUMBNAIL_WIDTH} and {MAX_THUMBNAIL_WIDTH} pixels."
        )

    if bool(image_base64) == bool(image_url):
        raise ValueError("Provide exactly one: image_base64 or image_url.")

    if image_base64:
        if not isinstance(image_base64, str):
            raise ValueError("image_base64 must be a string.")

        if image_base64.startswith("data:"):
            if "," not in image_base64:
                raise ValueError("Invalid image data URI.")
            image_base64 = image_base64.split(",", 1)[1]

        try:
            image_data = base64.b64decode(image_base64, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Invalid Base64 image data.")
    else:
        if not isinstance(image_url, str):
            raise ValueError("image_url must be a string.")
        image_data = download_image(image_url)

    return image_data, thumbnail_width

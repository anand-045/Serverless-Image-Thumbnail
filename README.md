# Serverless Image Thumbnail Microservice

A serverless Python API (Pillow on Vercel) that accepts an image as an uploaded
file (Base64) or a public image URL, extracts metadata, and returns an
optimized JPEG thumbnail as a data URI. Includes a small web UI.

**Live demo:** https://serverless-image-thumbnail.vercel.app

## Features

- Upload an image (up to 10 MB) or paste a public image URL
- Choose a thumbnail size from 50 to 1200 px for the longest side (aspect ratio preserved)
- Returns original/thumbnail dimensions, format and file sizes
- Returns the thumbnail as a `data:image/jpeg;base64,...` URI
- CORS enabled, consistent JSON errors, validation with 400 responses
- SSRF protection for URL mode (public addresses only, no redirects)

## Architecture

```
app.py              Single WSGI entrypoint (routing + request handling)
lib/processing.py   Validation, URL download (SSRF-safe), Pillow processing
public/             Frontend (index.html, style.css, script.js), served by Vercel's CDN
tests/test_api.py   Unit tests (python -m unittest tests.test_api)
```

Routing (in `app.py`):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/thumbnail` | Generate a thumbnail |
| OPTIONS | `/api/thumbnail` | CORS preflight (204) |
| GET | `/`, `/style.css`, `/script.js` | Static frontend from `public/` |

## API reference

### `GET /api/health`

```json
{"status":"healthy","service":"Serverless Image Thumbnail Microservice","message":"API is running successfully"}
```

### `POST /api/thumbnail`

`Content-Type: application/json`. Provide **exactly one** of `image_base64` or `image_url`.

| Field | Type | Required | Notes |
|---|---|---|---|
| `image_base64` | string | one of | Base64 of the image; a `data:image/...;base64,` prefix is accepted |
| `image_url` | string | one of | Public `http(s)` URL pointing directly to the image |
| `thumbnail_width` | integer | no | 50–1200, default 300; limits the longest side of the thumbnail |

**Success: 200**

```json
{
  "success": true,
  "metadata": {
    "original_width": 1200,
    "original_height": 800,
    "original_format": "JPEG",
    "original_size_bytes": 15628,
    "thumbnail_width": 600,
    "thumbnail_height": 400,
    "thumbnail_size_bytes": 1712
  },
  "thumbnail": "data:image/jpeg;base64,/9j/4AAQ..."
}
```

**Errors** always have the form `{"success": false, "error": "message"}`.

| Status | When |
|---|---|
| 400 | Invalid JSON, bad/missing fields, width out of range, not an image, unsupported format (only JPEG, PNG, WEBP), corrupt image, image too large, URL not public or not downloadable |
| 404 | Unknown path under the API |
| 405 | Wrong HTTP method |
| 500 | Unexpected server error |

### Limits

| Limit | Value |
|---|---|
| Request body | 4.2 MB (Vercel's hard cap is 4.5 MB) |
| Image via URL | 10 MB, downloaded by the server |
| Image pixels | 20 million |
| Formats | JPEG, PNG, WEBP |
| URL download timeout | 8 seconds |

The web UI lets users pick files up to 10 MB. Files over 3 MB are shrunk
in the browser before upload so the request fits under Vercel's body limit.
Calling the API directly with `image_base64` is limited to about 3 MB of
image data (Base64 adds about 33%).

## Examples

Replace `BASE` if you deploy elsewhere:

```
BASE=https://serverless-image-thumbnail.vercel.app
```

### curl: health check

```bash
curl https://serverless-image-thumbnail.vercel.app/api/health
```

### curl: image URL (macOS / Linux / Git Bash)

```bash
curl -X POST https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Content-Type: application/json" \
  -d '{"image_url":"https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Fronalpstock_big.jpg/640px-Fronalpstock_big.jpg","thumbnail_width":300}'
```

### curl: Base64 upload (macOS / Linux)

```bash
B64=$(base64 -w0 sample-images/sample.jpg)      # on macOS: base64 -i sample-images/sample.jpg
echo "{\"image_base64\":\"$B64\",\"thumbnail_width\":600}" > payload.json
curl -X POST https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Content-Type: application/json" -d @payload.json
```

### Windows PowerShell

```powershell
# Health
Invoke-RestMethod https://serverless-image-thumbnail.vercel.app/api/health

# Base64 upload, save the thumbnail to a file
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("sample-images\sample.jpg"))
$body = @{ image_base64 = $b64; thumbnail_width = 600 } | ConvertTo-Json -Compress
$r = Invoke-RestMethod https://serverless-image-thumbnail.vercel.app/api/thumbnail `
       -Method POST -ContentType "application/json" -Body $body
$r.metadata
[IO.File]::WriteAllBytes("thumb.jpg", [Convert]::FromBase64String($r.thumbnail.Split(",")[1]))

# Image URL
$body = @{ image_url = "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"; thumbnail_width = 300 } | ConvertTo-Json -Compress
Invoke-RestMethod https://serverless-image-thumbnail.vercel.app/api/thumbnail -Method POST -ContentType "application/json" -Body $body |
  Select-Object -ExpandProperty metadata
```

(With `curl.exe` on Windows, write the JSON to `payload.json` and use `-d @payload.json`.)

### Validation examples (expect 400)

```bash
# Not an image
curl -i -X POST https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Content-Type: application/json" \
  -d '{"image_base64":"aGVsbG8gd29ybGQ="}'

# Width out of range
curl -i -X POST https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Content-Type: application/json" \
  -d '{"image_url":"https://example.com/a.jpg","thumbnail_width":5000}'

# Private address (SSRF protection)
curl -i -X POST https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Content-Type: application/json" \
  -d '{"image_url":"http://127.0.0.1/a.jpg"}'
```

### CORS preflight

```bash
curl -i -X OPTIONS https://serverless-image-thumbnail.vercel.app/api/thumbnail \
  -H "Origin: https://example.com" -H "Access-Control-Request-Method: POST"
```

Expect `204` with `Access-Control-Allow-Origin: *`.

### Postman

1. New request: **POST** `https://serverless-image-thumbnail.vercel.app/api/thumbnail`
2. **Headers:** `Content-Type: application/json`
3. **Body → raw → JSON:**
   ```json
   {"image_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png", "thumbnail_width": 300}
   ```
4. **Send.** Expect `200` and `"success": true`.

For a file upload, paste the Base64 text of your image into `image_base64` instead of `image_url`.

## Security

- URL mode accepts only `http`/`https`, rejects embedded credentials, resolves the host and
  rejects non-public IP addresses, disables redirects, enforces a timeout and a size limit.
- Request size, image pixel count, format and width are all validated before processing.
- Known limitation: the hostname is resolved once for validation and again when
  connecting, so a DNS-rebinding attack is theoretically possible. Pinning the validated IP
  would close this.

## Run and deploy

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest tests.test_api -v

vercel --prod
```

Python 3.13 and Pillow 13.0.0 (see `pyproject.toml`).
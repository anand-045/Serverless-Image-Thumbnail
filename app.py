"""Single WSGI entrypoint for Vercel.

Static files (index.html, style.css, script.js) are served by Vercel's CDN
from public/. This app only handles the API routes:
    GET  /api/health
    POST /api/thumbnail
"""
import json

from lib.processing import MAX_REQUEST_SIZE, parse_request_body, process_image

CORS = [
    ("Access-Control-Allow-Origin", "*"),
    ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
    ("Access-Control-Allow-Headers", "Content-Type"),
]


def respond(start_response, status, data, extra=()):
    body = json.dumps(data).encode("utf-8")
    headers = [("Content-Type", "application/json"),
               ("Content-Length", str(len(body)))] + CORS + list(extra)
    start_response(status, headers)
    return [body]


def read_body(environ):
    try:
        length = int(environ.get("CONTENT_LENGTH") or "0")
    except ValueError:
        raise ValueError("Invalid Content-Length.")
    if length <= 0:
        raise ValueError("Request body is empty.")
    if length > MAX_REQUEST_SIZE:
        raise ValueError("Request is too large. Use an image under 3 MB.")
    return environ["wsgi.input"].read(length)


def app(environ, start_response):
    path = environ.get("PATH_INFO", "").rstrip("/") or "/"
    method = environ.get("REQUEST_METHOD", "GET")

    if path == "/api/health":
        if method == "GET":
            return respond(start_response, "200 OK", {
                "status": "healthy",
                "service": "Serverless Image Thumbnail Microservice",
                "message": "API is running successfully",
            })
    elif path == "/api/thumbnail":
        if method == "OPTIONS":
            start_response("204 No Content", CORS)
            return [b""]
        if method == "POST":
            try:
                image_data, width = parse_request_body(read_body(environ))
                return respond(start_response, "200 OK",
                               process_image(image_data, width))
            except (ValueError, json.JSONDecodeError) as error:
                return respond(start_response, "400 Bad Request",
                               {"success": False, "error": str(error)})
            except Exception:
                return respond(start_response, "500 Internal Server Error",
                               {"success": False, "error": "Internal server error."})
    else:
        return respond(start_response, "404 Not Found",
                       {"success": False, "error": "Endpoint not found."})

    return respond(start_response, "405 Method Not Allowed",
                   {"success": False, "error": "Method not allowed."})

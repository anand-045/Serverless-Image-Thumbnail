
const imageInput = document.getElementById("imageInput");
const uploadArea = document.getElementById("uploadArea");
const selectedFile = document.getElementById("selectedFile");
const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
const removeFile = document.getElementById("removeFile");

const imageUrlInput = document.getElementById("imageUrlInput");
const thumbnailWidth = document.getElementById("thumbnailWidth");
const widthDisplay = document.getElementById("widthDisplay");

const generateButton = document.getElementById("generateButton");
const statusMessage = document.getElementById("statusMessage");

const results = document.getElementById("results");
const originalPreview = document.getElementById("originalPreview");
const thumbnailPreview = document.getElementById("thumbnailPreview");

const originalDimensions = document.getElementById("originalDimensions");
const thumbnailDimensions = document.getElementById("thumbnailDimensions");
const originalFormat = document.getElementById("originalFormat");

const originalSize = document.getElementById("originalSize");
const thumbnailSize = document.getElementById("thumbnailSize");
const spaceSaved = document.getElementById("spaceSaved");

const downloadButton = document.getElementById("downloadButton");

const MAX_FILE_SIZE = 10 * 1024 * 1024;   // largest file the user may pick
const MAX_SEND_BYTES = 3 * 1024 * 1024;   // largest file sent to the server
const MIN_WIDTH = 50;
const MAX_WIDTH = 1200;

const ALLOWED_TYPES = [
    "image/jpeg",
    "image/png",
    "image/webp"
];

let currentFile = null;
let originalObjectUrl = null;
let thumbnailDataUrl = null;
let originalNatural = null;

// Source mode is derived: a selected file wins, otherwise the URL is used.
function getMode() {
    return currentFile ? "upload" : "url";
}

function clearFile() {
    currentFile = null;
    if (originalObjectUrl) {
        URL.revokeObjectURL(originalObjectUrl);
        originalObjectUrl = null;
    }
    originalPreview.removeAttribute("src");
    selectedFile.hidden = true;
}

// Format file sizes
function formatBytes(bytes) {
    if (bytes < 1024) {
        return bytes + " B";
    }

    if (bytes < 1024 * 1024) {
        return (bytes / 1024).toFixed(1) + " KB";
    }

    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
}

// Display status messages
function showStatus(message, type = "") {
    statusMessage.textContent = message;
    statusMessage.className = "status-message " + type;
}

// Reset generated results without removing the original image
function resetResults() {
    results.hidden = true;

    thumbnailPreview.src = "";
    thumbnailDataUrl = null;

    originalDimensions.textContent = "—";
    thumbnailDimensions.textContent = "—";
    originalFormat.textContent = "—";

    originalSize.textContent = "—";
    thumbnailSize.textContent = "—";
    spaceSaved.textContent = "—";
}

// Update whether generation is possible
function updateGenerateButton() {
    const validWidth =
        Number.isInteger(Number(thumbnailWidth.value)) &&
        Number(thumbnailWidth.value) >= MIN_WIDTH &&
        Number(thumbnailWidth.value) <= MAX_WIDTH;

    let hasSource = false;

    if (getMode() === "upload") {
        hasSource = currentFile !== null;
    } else {
        hasSource = imageUrlInput.value.trim().length > 0;
    }

    generateButton.disabled = !hasSource || !validWidth;
}

// Select an image file
function selectImage(file) {
    if (!file) {
        return;
    }

    if (!ALLOWED_TYPES.includes(file.type)) {
        showStatus("Please select a JPEG, PNG or WEBP image.", "error");
        return;
    }

    if (file.size > MAX_FILE_SIZE) {
        showStatus("Image must be 10 MB or smaller.", "error");
        return;
    }

    clearFile();
    imageUrlInput.value = "";   // one source at a time
    currentFile = file;

    originalObjectUrl = URL.createObjectURL(file);

    fileName.textContent = file.name;
    fileSize.textContent = formatBytes(file.size);

    selectedFile.hidden = false;

    originalPreview.src = originalObjectUrl;

    resetResults();
    showStatus("");
    updateGenerateButton();
}

// File input
imageInput.addEventListener("change", function () {
    if (imageInput.files.length > 0) {
        selectImage(imageInput.files[0]);
    }

    imageInput.value = "";
});

// Upload area click
uploadArea.addEventListener("click", function (event) {
    if (event.target.closest("label")) {
        return;
    }

    imageInput.click();
});

// Drag and drop
uploadArea.addEventListener("dragover", function (event) {
    event.preventDefault();
    uploadArea.classList.add("drag-over");
});

uploadArea.addEventListener("dragleave", function () {
    uploadArea.classList.remove("drag-over");
});

uploadArea.addEventListener("drop", function (event) {
    event.preventDefault();
    uploadArea.classList.remove("drag-over");

    const file = event.dataTransfer.files[0];

    if (file) {
        selectImage(file);
    }
});

// Remove selected image
removeFile.addEventListener("click", function () {
    clearFile();

    resetResults();
    showStatus("");
    updateGenerateButton();
});

// URL input
imageUrlInput.addEventListener("input", function () {
    if (currentFile) {
        clearFile();   // typing a URL replaces the selected file
    }
    resetResults();
    showStatus("");
    updateGenerateButton();
});

// Update custom thumbnail width
function updateWidth(value) {
    const width = Number(value);

    thumbnailWidth.value = value;
    widthDisplay.textContent = value;

    document.querySelectorAll(".preset-button").forEach(button => {
        button.classList.toggle(
            "active",
            Number(button.dataset.width) === width
        );
    });

    resetResults();
    updateGenerateButton();
}

// Preset buttons
document.querySelectorAll(".preset-button").forEach(button => {
    button.addEventListener("click", function () {
        updateWidth(button.dataset.width);
    });
});

// Custom width input
thumbnailWidth.addEventListener("input", function () {
    const value = thumbnailWidth.value;

    widthDisplay.textContent = value || "—";

    document.querySelectorAll(".preset-button").forEach(button => {
        button.classList.toggle(
            "active",
            Number(button.dataset.width) === Number(value)
        );
    });

    resetResults();
    updateGenerateButton();
});

// Convert uploaded file to Base64
function fileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();

        reader.onload = function () {
            resolve(reader.result);
        };

        reader.onerror = function () {
            reject(new Error("Could not read the selected image."));
        };

        reader.readAsDataURL(file);
    });
}

// Shrink big photos in the browser so the request stays under Vercel's 4.5 MB cap
async function prepareUpload(file) {
    originalNatural = null;

    if (file.size <= MAX_SEND_BYTES) {
        return fileToBase64(file);
    }

    showStatus("Large photo: optimizing in your browser first...");

    const img = await new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => reject(new Error("Could not read the selected image."));
        image.src = originalObjectUrl;
    });

    originalNatural = { width: img.naturalWidth, height: img.naturalHeight };

    let maxSide = 3000;
    let quality = 0.9;

    for (let attempt = 0; attempt < 6; attempt++) {
        const scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));

        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";           // avoid black background for transparent PNGs
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

        const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", quality));

        if (blob && blob.size <= MAX_SEND_BYTES) {
            return fileToBase64(blob);
        }

        maxSide = Math.round(maxSide * 0.75);
        quality = Math.max(0.7, quality - 0.05);
    }

    throw new Error("Could not shrink this image enough. Try a smaller image.");
}

// Change original image preview for URL mode
function previewImageUrl(url) {
    originalPreview.src = url;
}

// Display generated thumbnail and metadata
function displayResults(data) {
    const metadata = data.metadata;

    // If the browser shrank the photo first, show the REAL original details
    if (getMode() === "upload" && currentFile) {
        metadata.original_size_bytes = currentFile.size;
        if (originalNatural) {
            metadata.original_width = originalNatural.width;
            metadata.original_height = originalNatural.height;
        }
    }

    thumbnailDataUrl = data.thumbnail;
    thumbnailPreview.src = thumbnailDataUrl;

    originalDimensions.textContent =
        `${metadata.original_width} × ${metadata.original_height}`;

    thumbnailDimensions.textContent =
        `${metadata.thumbnail_width} × ${metadata.thumbnail_height}`;

    originalFormat.textContent = metadata.original_format;

    originalSize.textContent =
        formatBytes(metadata.original_size_bytes);

    thumbnailSize.textContent =
        formatBytes(metadata.thumbnail_size_bytes);

    const savedBytes =
        metadata.original_size_bytes - metadata.thumbnail_size_bytes;

    const savedPercent =
        metadata.original_size_bytes > 0
            ? Math.max(
                0,
                (savedBytes / metadata.original_size_bytes) * 100
            ).toFixed(1)
            : 0;

    spaceSaved.textContent = `${savedPercent}%`;

    results.hidden = false;

    results.scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
}

// Generate thumbnail
generateButton.addEventListener("click", async function () {
    const width = Number(thumbnailWidth.value);

    if (!Number.isInteger(width) || width < MIN_WIDTH || width > MAX_WIDTH) {
        showStatus(
            `Enter a whole number between ${MIN_WIDTH} and ${MAX_WIDTH}.`,
            "error"
        );
        return;
    }

    const requestData = {
        thumbnail_width: width
    };

    let sourceUrl = null;

    try {
        if (getMode() === "upload") {
            if (!currentFile) {
                showStatus("Please select an image first.", "error");
                return;
            }

            requestData.image_base64 = await prepareUpload(currentFile);

            originalPreview.src = originalObjectUrl;
        } else {
            const imageUrl = imageUrlInput.value.trim();

            if (!imageUrl) {
                showStatus("Please enter an image URL.", "error");
                return;
            }

            let parsedUrl;

            try {
                parsedUrl = new URL(imageUrl);
            } catch {
                throw new Error("Please enter a valid image URL.");
            }

            if (!["http:", "https:"].includes(parsedUrl.protocol)) {
                throw new Error("Only HTTP and HTTPS URLs are supported.");
            }

            requestData.image_url = imageUrl;
            sourceUrl = imageUrl;

            previewImageUrl(sourceUrl);
        }

        resetResults();

        generateButton.disabled = true;
        generateButton.textContent = "Generating thumbnail...";

        showStatus("Processing your image. Please wait...");

        const response = await fetch("/api/thumbnail", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(requestData)
        });

        const responseText = await response.text();

        let data;

        try {
            data = JSON.parse(responseText);
        } catch {
            throw new Error("Server returned an invalid response.");
        }

        if (!response.ok || !data.success) {
            throw new Error(
                data.error || "Thumbnail generation failed."
            );
        }

        displayResults(data);

        showStatus("Thumbnail generated successfully!", "success");

    } catch (error) {
        showStatus(error.message, "error");
    } finally {
        generateButton.textContent = "Generate thumbnail →";
        updateGenerateButton();
    }
});

// Download generated thumbnail
downloadButton.addEventListener("click", function () {
    if (!thumbnailDataUrl) {
        showStatus("Generate a thumbnail before downloading.", "error");
        return;
    }

    const link = document.createElement("a");

    link.href = thumbnailDataUrl;
    link.download = "pixelshrink-thumbnail.jpg";

    document.body.appendChild(link);
    link.click();
    link.remove();
});

// Initial setup
updateWidth(300);
updateGenerateButton();

// Press Enter in the URL box to generate
imageUrlInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !generateButton.disabled) {
        event.preventDefault();
        generateButton.click();
    }
});

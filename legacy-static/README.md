# Original storefront prototype

This is an offline design reference. All products are illustrations. Its basket uses local storage and the enquiry form downloads a local file. It has no connection to the House database or email.

Run `python legacy-static/build.py` from the repository root. Serve it locally with `python -m http.server 8080 --bind 127.0.0.1 --directory legacy-static/site`. With Playwright and Chromium installed, `python legacy-static/check_preview.py` exercises the prototype without a running HTTP server. Set CHROMIUM_BIN to use an existing Chromium executable.

The source and assets are separate from the Flask app. Generated files are ignored and Docker excludes the whole prototype. Never load its sample catalog into the operational store.

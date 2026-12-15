"""Configure extension for a deployed PUBLIC_URL read from backend/.env."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "backend" / ".env"


def read_public_url() -> str:
    configured = os.getenv("PUBLIC_URL", "").strip()
    if configured:
        return configured.rstrip("/")
    if not ENV_FILE.exists():
        raise SystemExit("Set PUBLIC_URL or create backend/.env")
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            if key.strip() == "PUBLIC_URL":
                return value.strip().rstrip("/")
    raise SystemExit(f"PUBLIC_URL not found in {ENV_FILE}")


def main() -> None:
    public_url = read_public_url()
    parsed = urlsplit(public_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SystemExit("PUBLIC_URL must be an absolute HTTP(S) URL")

    config = ROOT / "extension" / "config.js"
    config.write_text(
        f'export const SERVER = "{public_url}";\n\nexport const SITE_COOKIE = "token";\n',
        encoding="utf-8",
    )

    manifest_path = ROOT / "extension" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if public_url.startswith("https://"):
        host_permission = public_url + "/*"
        optional_local = ["http://localhost/*", "http://127.0.0.1/*"]
    else:
        host_permission = public_url + "/*"
        optional_local = ["http://localhost/*", "http://127.0.0.1/*"]

    provider_permissions = {
        "https://generativelanguage.googleapis.com/*",
        "https://api.openai.com/*",
        "https://api.anthropic.com/*",
        "https://openrouter.ai/*",
        "https://api.deepseek.com/*",
        "https://api.groq.com/*",
    }
    keep = [permission for permission in manifest["host_permissions"] if permission in provider_permissions]
    manifest["host_permissions"] = [host_permission] + keep
    manifest["optional_host_permissions"] = ["https://*/*", "http://localhost/*", "http://127.0.0.1/*"]
    for content_script in manifest["content_scripts"]:
        content_script["exclude_matches"] = [public_url + "/*"]
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Configured extension for {public_url}")


if __name__ == "__main__":
    main()

"""Download the GSS cumulative file (1972 to 2024, Release 3a) from NORC and unpack it. About 48 MB zipped, 600 MB unpacked."""
import hashlib
import urllib.request
import zipfile
from pathlib import Path

URL = "https://gss.norc.org/content/dam/gss/get-the-data/documents/stata/GSS_stata.zip"
SHA256 = "d4fd4e5057d53d6023e55d5114685430321c3ab00ef2bc11099c2358efc65dfe"
RAW = Path(__file__).resolve().parents[1] / "data/raw"

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    target = RAW / "GSS_stata.zip"
    if not target.exists():
        request = urllib.request.Request(URL, headers={"User-Agent": "gss-download/1.0"})
        with urllib.request.urlopen(request) as response, target.open("wb") as handle:
            while chunk := response.read(1 << 20):
                handle.write(chunk)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != SHA256:
        print("Warning: this is a different release from the one used in the paper. Results may differ slightly.")
    with zipfile.ZipFile(target) as archive:
        archive.extractall(RAW)
    print("ready:", *sorted(p.name for p in RAW.glob("GSS_stata/*.dta")))

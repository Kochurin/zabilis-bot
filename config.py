from pathlib import Path

ROOT = Path(__file__).parent


def load(path: Path = ROOT / ".env") -> dict[str, str]:
    if not path.exists():
        return {}
    rows = (line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines())
    return {k.strip(): v.strip().strip('"') for k, _, v in (r.partition("=") for r in rows if r and not r.startswith("#"))}


ENV = load()
BOT_TOKEN = ENV.get("BOT_TOKEN", "")
AD = ENV.get("AD", "1") != "0"

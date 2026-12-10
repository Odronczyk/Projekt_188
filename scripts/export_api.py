from pathlib import Path
import yaml
from app.main import app

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    spec = app.openapi()
    (ROOT / "openapi.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    from openapi_spec_validator import validate

    validate(spec)
    print(f"OpenAPI {spec['openapi']}: {len(spec['paths'])} ścieżek, walidacja OK")

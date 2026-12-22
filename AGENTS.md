# AGENTS.md

- Projektüberblick und Anleitungen stehen in der [README](README.md).
- Die CLI liegt in `src/device_report/`. `report` erfasst Gerätedaten, `analyze` wertet JSON-Berichte offline aus. Standardwerte stehen in `device_report.ini`. Änderungen an Aufrufen in der [CLI-Anleitung](docs/device_info.md) dokumentieren.
- Fastboot erfordert `--fastboot` und ein lokal per USB angeschlossenes Telefon. Tests simulieren Gerätezugriffe.
- Die Formatierung folgt `.editorconfig`. PNGs liegen in Git LFS. `out/` enthält lokale Ausgaben und `.gh_token` bleibt lokal.

## Prüfungen

- `python -m pytest`
- `python -m pylint --source-roots=. src tests`
- `python -m mypy --explicit-package-bases src tests`

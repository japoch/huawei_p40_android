# Android Portierungsprojekt

[![PR checks](https://github.com/japoch/huawei_p40_android/actions/workflows/pr-checks.yml/badge.svg?event=pull_request)](https://github.com/japoch/huawei_p40_android/actions/workflows/pr-checks.yml)

Ziel des Projekts ist es, ein aktuelles Android auf Basis von AOSP für das Huawei P40 lite zu bauen und auf dem Gerät zu installieren.

Eigenschaft | Wert
--- | ---
Smartphone | Huawei P40 lite
Modell | JNY-LX1
Prozessor | HiSilicon Kirin 810
Firmware | EMUI 12
Bootloader | Vermutlich gesperrt
Ansatz | AOSP-Portierung mit eigener Geräteunterstützung

## Dokumentation

- [Portierungsplan](docs/porting_plan.md) – Projektphasen von der Geräteanalyse bis zu den Hardwaretests.
- [Gerätebericht und Bootloader-Status](docs/device_info.md) – ADB und Fastboot einrichten, Gerätedaten erfassen und den Bootloader-Status abfragen.
- [GSI-Kompatibilität untersuchen](docs/gsi_compatibility.md) – A/B-Partitionierung, Mount-Konfiguration und Vendor-Schnittstellen prüfen.
- [ADB-Zugriff über das LAN](docs/adb_connect.md) – Das per USB angeschlossene Telefon über einen zweiten Windows-PC abfragen.

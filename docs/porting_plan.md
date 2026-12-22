# Portierungsplan für das Huawei P40 lite

## Phase 1 – Firmware und Hardware analysieren

- Den [Gerätebericht erstellen](device_info.md#gerätebericht-automatisch-erstellen) und Firmware-Buildnummer, Kernel-Version, Verified Boot (AVB) und Bootloader-Status prüfen.
- Die [GSI-Vorprüfung](gsi_compatibility.md) auswerten.

## Phase 2 – Bootloader entsperren

Huawei stellt keine offiziellen Unlock-Codes mehr bereit. [consumer.huawei.com]

Für JNY-LX1 mit EMUI 12 gibt es Berichte über unterschiedliche Hardwarevarianten, bei denen Firmware-Downgrades unterschiedlich riskant sind. Deshalb vorerst weder downgraden noch Bootloader-Partitionen verändern. [forum.gsmhosting.com]

Untersuchen, ob für die konkrete Firmware eine bekannte Entsperrmethode existiert.

## Phase 3 – AOSP kompilieren

- Ein möglichst unverändertes AOSP-System bauen.
- Anschließend die Geräteunterstützung für JNY-LX1 entwickeln.

## Phase 4 – Installation und Hardwaretests

Nach erfolgreicher Entsperrung das System installieren und folgende Funktionen prüfen.

- Bootvorgang
- Display und Touchscreen
- WLAN und Bluetooth
- Mobilfunk
- Kamera
- Audio
- Sensoren
- Energieverwaltung

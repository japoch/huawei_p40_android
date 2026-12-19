# Android Portierungsprojekt

Ausgangssituation:

Eigenschaft | Wert
--- | ---
Smartphone | Huawei P40 lite
Modell | JNY-LX1
Prozessor | HiSilicon Kirin 810
Firmware | EMUI 12
Bootloader | Vermutlich gesperrt
Ziel | Eigenes aktuelles Android kompilieren und installieren
Ansatz | AOSP-Portierung mit eigener Geräteunterstützung

## Strategie

Vier Phasen:

### Phase 1: Firmware und Hardware analysieren

[Messwerte eines JNY-LX1 mit EMUI 12.0.0.295 (C432)](docs/JNY-LX1-C432-12.0.0.295.md).

Untersuchen:
- Bootloader und Fastboot
- Partitionierung
- Kernel-Version
- Android-Treble-Unterstützung
- Vendor-Partition
- Verified Boot (AVB)
- Firmware-Buildnummer

### Phase 2: Bootloader entsperren

Huawei stellt keine offiziellen Unlock-Codes mehr bereit. [consumer.huawei.com]

Für JNY-LX1 mit EMUI 12 gibt es Berichte über unterschiedliche Hardwarevarianten, bei denen Firmware-Downgrades unterschiedlich riskant sind. Deshalb vorerst weder downgraden noch Bootloader-Partitionen verändern. [forum.gsmhosting.com]

Untersuchen, ob für die konkrete Firmware eine bekannte Entsperrmethode existiert.

### Phase 3: AOSP kompilieren

Möglichst unverändertes AOSP-System bauen.

Dann Geräteunterstützung für JNY-LX1 entwicklen.

### Phase 4: Installation und Hardwaretests

Nach erfolgreicher Entsperrung prüfen:
- Bootvorgang
- Display und Touchscreen
- WLAN und Bluetooth
- Mobilfunk
- Kamera
- Audio
- Sensoren
- Energieverwaltung

## Gerätebericht erstellen

Untersuchung über ADB durchführen.

ADB und Fastboot in Windows bzw. Linux installieren:

```shell
scoop install adb
```

```bash
sudo apt update
sudo apt install adb fastboot
```

USB-Debugging auf dem Huawei aktivieren und mit dem Computer verbinden.

Verbindung prüfen:

```sh
adb devices
```

Im Projektverzeichnis mit genau einem per USB angeschlossenen Android-Gerät ausführen.
Das Skript liest ausgewählte Systemeigenschaften, die Partitionsnamen unter
`/dev/block/by-name/` (alternativ `/dev/block/bootdevice/by-name/`), ausgewählte
Mounts und die Dateinamen der VINTF-Verzeichnisse aus. Die Ausgabe landet
auf dem Computer in `out/device_info.log`.

Windows (PowerShell):

```powershell
cmd /c "adb -d shell sh < src\get_device_info.txt > out\device_info.log"
```

Linux:

```sh
adb -d shell sh < ./src/get_device_info.txt > ./out/device_info.log
```

`<empty>` bedeutet, dass `getprop` keinen Wert geliefert hat. Bei einem Fehler
steht dort `<error>`. Ein leerer Wert allein schließt A/B-Updates nicht aus.

Für einen Vergleich nur die relevanten Werte aus dem Bericht übernehmen.
Keine ungekürzten Ausgaben von `adb devices`, `getprop` oder `fastboot getvar all`
veröffentlichen. Sie können Gerätekennungen enthalten.

## GSI-Kompatibilität untersuchen

Die Abschnitte `TREBLE` und `A/B AND SYSTEM` im Bericht liefern erste Hinweise.
Sie allein belegen keine Kompatibilität mit einem bestimmten Systemabbild.

### Mount-Konfiguration untersuchen

```powershell
adb -d shell mount | Select-String -Pattern "system|vendor|product|odm|cust"
adb -d shell df -h /system /vendor
```

```sh
adb -d shell mount | grep -E 'system|vendor|product|odm|cust'
adb -d shell df -h /system /vendor
```

Damit erfahren wir, wie Android die Partitionen tatsächlich einbindet.

### VINTF-Konfiguration auslesen

Hardware-Kompatibilitätsinformationen.

```sh
adb -d shell ls -l /vendor/etc/vintf/
adb -d pull /vendor/etc/vintf/ ./out/vendor-vintf/
adb -d shell ls -l /odm/etc/vintf/
adb -d pull /odm/etc/vintf/ ./out/odm-vintf/
```

### Bootloader-Analyse

```sh
adb -d reboot bootloader
fastboot devices
fastboot getvar all
fastboot oem get-bootinfo
```

Danach `fastboot reboot`.

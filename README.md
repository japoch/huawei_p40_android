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

## Vollständigen Gerätebericht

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

Anschließend folgenden Befehl in Windows bzw. Linux ausführen. Die Ergebnisse liegen unter `./out/device_info.log`.

```powershell
Get-Content ./src/get_device_info.txt -Raw | adb -d shell > ./out/device_info.txt
```

```bash
cat ./src/get_device_info.txt | adb -d shell > ./out/device_info.log
```

Falls /dev/block/by-name/ nicht existiert, probiere `adb -d shell ls -l /dev/block/bootdevice/by-name/`.

Oder einfacher:

```bash
adb -d shell 'getprop; uname -a; ls -l /dev/block/by-name/; cat /proc/partitions' > ./out/device_info.txt
```

## GSI-Kompatibilität bestimmen
### A/B-Partitionierung prüfen

```sh
adb -d shell '
echo "=== A/B ==="
getprop ro.build.ab_update
getprop ro.boot.slot_suffix
getprop ro.boot.dynamic_partitions

echo "=== SYSTEM ==="
getprop ro.build.system_root_image
getprop ro.build.version.sdk

echo "=== VNDK ==="
getprop ro.vndk.version
getprop ro.vendor.build.version.sdk
'
```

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
adb -d pull /vendor/etc/vintf/ ./huawei-vintf/
```

### Bootloader-Analyse

```sh
adb -d reboot bootloader
fastboot devices
fastboot getvar all
fastboot oem get-bootinfo
```

Danach `fastboot reboot`.

## Zwei Geräte unter Linux vergleichen

Das [optionale Python-Werkzeug](tools/jny/README.md) erstellt lokale Berichte
zu Firmware, Partitionen und Hardware-Schnittstellen. Zwei Berichte lassen
sich auch ohne angeschlossenes Gerät vergleichen.

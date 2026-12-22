# GSI-Kompatibilität untersuchen

Die folgenden Abfragen liefern Anhaltspunkte für die Kompatibilität mit einem Generic System Image (GSI). Für die USB-Verbindung siehe [ADB einrichten](device_info.md#adb-und-fastboot-einrichten).

## A/B-Partitionierung, System und VNDK prüfen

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

## Mount-Konfiguration untersuchen

Die Mounts zeigen, wie Android die Partitionen einbindet. `df` zeigt die Belegung von `/system` und `/vendor`.

### Windows

```powershell
adb -d shell mount | Select-String -Pattern "system|vendor|product|odm|cust"
adb -d shell df -h /system /vendor
```

### Linux

```sh
adb -d shell mount | grep -E 'system|vendor|product|odm|cust'
adb -d shell df -h /system /vendor
```

## VINTF-Konfiguration auslesen

Die VINTF-Dateien beschreiben die Schnittstellen der Vendor-Implementierung. Die folgenden Befehle listen die Dateien auf und kopieren sie zur Auswertung nach `./huawei-vintf/`.

```sh
adb -d shell ls -l /vendor/etc/vintf/
adb -d pull /vendor/etc/vintf/ ./huawei-vintf/
```

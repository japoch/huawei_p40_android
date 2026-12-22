# Gerätebericht und Bootloader-Status

## ADB und Fastboot einrichten

- Unter Windows mit Scoop installieren.

  ```powershell
  scoop install adb
  ```

- Unter Debian oder Ubuntu mit APT installieren.

  ```bash
  sudo apt update
  sudo apt install adb fastboot
  ```

- Am Huawei USB-Debugging aktivieren, das Telefon per USB anschließen und die Debugging-Abfrage bestätigen.
- Mit `adb devices` prüfen, ob das Telefon mit dem Status `device` angezeigt wird. Für eine Verbindung von einem zweiten Windows-PC siehe [ADB-Zugriff über das LAN](adb_connect.md).

## Gerätebericht erstellen

Die folgenden Befehle im Stammverzeichnis des Repositorys ausführen. Das [Geräteskript](../src/get_device_info.txt) erfasst unter anderem Firmware, Kernel, Treble, Verified Boot und Partitionen.

- Unter Windows wird der Bericht als `out/device_info.txt` gespeichert.

  ```powershell
  Get-Content ./src/get_device_info.txt -Raw | adb -d shell > ./out/device_info.txt
  ```

- Unter Linux wird der Bericht als `out/device_info.log` gespeichert.

  ```bash
  cat ./src/get_device_info.txt | adb -d shell > ./out/device_info.log
  ```

- Falls `/dev/block/by-name/` fehlt, den alternativen Pfad mit `adb -d shell ls -l /dev/block/bootdevice/by-name/` prüfen.

Für eine direkte Momentaufnahme ohne das Geräteskript genügt dieser Befehl.

```sh
adb -d shell 'getprop; uname -a; ls -l /dev/block/by-name/; cat /proc/partitions' > ./out/device_info.txt
```

## Bootloader-Status mit Fastboot abfragen

Das Telefon in den Bootloader-Modus neu starten, die Fastboot-Verbindung prüfen und die verfügbaren Informationen abfragen.

```sh
adb -d reboot bootloader
fastboot devices
fastboot getvar all
fastboot oem get-bootinfo
```

Mit `fastboot reboot` zu Android zurückkehren.

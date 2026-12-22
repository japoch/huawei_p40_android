# Gerätebericht und Bootloader-Status

## Gerätebericht automatisch erstellen

Nach der [Installation und Einrichtung](setup.md) den passenden Befehl im Stammverzeichnis des Repositorys ausführen.

| ADB-Verbindung | Befehl |
| --- | --- |
| Aus der Konfiguration | `python -m src.device_report report` |
| Telefon per USB am eigenen Rechner | `python -m src.device_report report --local` |
| ADB-Server auf einem anderen Rechner | `python -m src.device_report report --host 192.168.178.20 --port 5037` |

Bei mehreren erreichbaren Geräten mit `--serial` die Seriennummer aus `adb devices -l` angeben.

Die CLI speichert den Bericht standardmäßig unter `out/device_report.json`. Mit `--output` einen anderen Pfad wählen. Eine erfolgreiche Abfrage ersetzt den vorhandenen Bericht am gewählten Pfad.

- `properties` und `details` enthalten die abgefragten Android-Eigenschaften und Geräteinformationen. `diagnostics` enthält Meldungen zu einzelnen Abfragen.
- `analysis.bootloader_state` enthält den von Android gemeldeten Sperrstatus. `unknown` steht für einen unbekannten Zustand, `conflicting` für widersprüchliche Angaben. Die [GSI-Vorprüfung](gsi_compatibility.md) ergänzt Hinweise zur Image-Auswahl.

`report` kopiert lesbare VINTF-Manifeste, Fragmente und Kompatibilitätsmatrizen in einen neuen Ordner unter `out/device_report.json.vintf/`. Darin fasst `vintf.txt` alle exportierten XML-Dateien zusammen. Jeder Block beginnt mit einem Trenner und dem vollständigen lokalen Dateipfad. Der JSON-Bericht enthält den relativen Exportpfad unter `vintf_export`. Bei einem Übertragungsfehler bleibt der Gerätebericht verfügbar und enthält den Fehler unter `diagnostics`.

Alle Optionen für die Erfassung zeigt `python -m src.device_report report --help`.

### Standardwerte konfigurieren

Die CLI liest ihre Standardwerte aus [device_report.ini](../device_report.ini). Ein leeres `host` verwendet den lokalen ADB-Server. Ein leeres `serial` aktiviert die automatische Geräteauswahl. Mit `--local` lässt sich ein voreingestellter LAN-Host für einen Aufruf überschreiben.

Mit `--config` lassen sich einzelne Werte für einen Aufruf überschreiben. Beispielsweise kann eine lokale `pc1.ini` den ADB-Server festlegen.

```ini
[device_report]
host = 192.168.178.20
port = 5038
```

```sh
python -m src.device_report report --config pc1.ini
```

Explizite Optionen wie `--port 5037` haben Vorrang vor beiden Dateien. Relative Pfade beziehen sich auf das aktuelle Arbeitsverzeichnis.

## Gespeicherten Gerätebericht analysieren

`analyze` wertet den gespeicherten Bericht offline aus. Die Terminalausgabe zeigt Gerät und Software, Bootloader und Verified Boot, die GSI-Vorprüfung sowie das Partitionslayout. Hinweise heben fehlende Angaben, widersprüchliche Sperrzustände und Abfragemeldungen hervor.

```sh
python -m src.device_report analyze --input out/device_report.json
```

Ohne `--input` verwendet der Befehl den konfigurierten `output`-Pfad. Mit `--config` lässt sich dafür eine eigene INI-Datei angeben.

Wenn VINTF-Daten vorliegen, schreibt `analyze` den Markdown-Bericht `out/device_report.vintf.md` neben den JSON-Bericht. Er führt deklarierte HALs, Schnittstellen und Instanzen, Hardwarebereiche, FCM-Level und Anforderungen der Kompatibilitätsmatrizen auf. Bei älteren Berichten dient das im JSON enthaltene Vendor-Manifest als Ersatz für den XML-Export.

## Bootloader-Status mit Fastboot abfragen

Am USB-Rechner ausführen. Die CLI startet das Telefon in den Bootloader und anschließend zurück zu Android. Die Neustarts unterbrechen die ADB-Verbindung.

```powershell
python -m src.device_report report --local --fastboot
```

- `--fastboot-serial` angeben, falls die Fastboot-Seriennummer von der ADB-Seriennummer abweicht.
- `--fastboot-timeout` begrenzt das Warten auf Fastboot und auf die Rückkehr zu ADB sowie die Fastboot-Befehle. Der Standardwert beträgt 90 Sekunden je Schritt. `--fastboot-path` wählt bei Bedarf eine andere Fastboot-Installation.
- Die CLI speichert den ADB-Bericht vor dem ersten Neustart. Das Feld `fastboot` ergänzt Sperrstatus, Abfragequelle, Rückkehr zu ADB und etwaige Fehler.
- Die CLI fragt zuerst `getvar unlocked` ab. Bei Huawei-Geräten verwendet sie bei Bedarf zusätzlich `oem get-bootinfo`. Ein fehlender Status oder eine unbestätigte Rückkehr zu ADB ergibt Exitcode 1.

Falls das Telefon im Bootloader bleibt, mit `fastboot devices` die Seriennummer prüfen und mit `fastboot -s SERIENNUMMER reboot` Android starten.

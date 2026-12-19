# P40 lite unter Linux untersuchen

Voraussetzungen sind Python ab 3.9 und [ADB](https://developer.android.com/tools/adb).
Ein JNY-Gerät per USB verbinden und USB-Debugging für diesen Rechner erlauben.
Die Befehle im Projektverzeichnis ausführen.

```sh
adb -d get-state
python3 tools/jny/jny.py collect out/geraet-a
```

Die Abfragen laufen im gestarteten Android ohne Root-Zugriff. Das Skript schreibt
`report.md` und `report.json` auf dem Computer. Für eine zweite Messung einen
neuen Ordner angeben. Die Ausgabe bestehender Messungen bleibt erhalten.

```sh
python3 tools/jny/jny.py collect out/geraet-b
python3 tools/jny/jny.py compare out/geraet-a/report.json out/geraet-b/report.json
```

Der Vergleich verwendet die Partitionsnamen und ignoriert die wechselnden
Blockgerätenummern. Unterschiede bei laufenden Diensten können vom Zeitpunkt
der Messung abhängen. Das Werkzeug fragt weder Seriennummer noch IMEI ab und
speichert keine rohen Prozesslisten oder App-Pfade. Vor dem Teilen die
Modell-, SKU- und Firmwareangaben prüfen. Die Berichte bleiben lokal in `out/`.

## Ergebnisse einordnen

- `lpdump` liefert die logischen Bereiche in `super`. Die Größe ergibt sich
  aus der Anzahl der 512-Byte-Sektoren. Das Skript unterstützt die linearen
  Bereiche der Android-10-Textausgabe auf diesem Gerät. Die Größe einer
  Partition ist keine Aussage über den freien Platz im Dateisystem.
- Die XML-Dateien unter `/vendor/etc/vintf` und `/odm/etc/vintf` einschließlich
  der Fragmente liefern die deklarierten HAL-Versionen. Die Tabelle zeigt die
  Quellen getrennt und markiert Überschreibungen. `lshal` ergänzt die zum
  Messzeitpunkt registrierten HIDL-Dienste. Ein Strich bedeutet, dass kein
  Wert erfasst wurde. Die Liste schließt Passthrough-Implementierungen aus.
- Ein fehlender Wert belegt weder ein fehlendes Bauteil noch eine bestimmte
  Partitionierung. Die Auswertung ist für JNY mit Android 10 ausgelegt.

## Optionaler Vergleich mit den Android-14-Quelldateien

Für ein Gerät mit Zielstufe 4 und Kernel 4.14 lassen sich einzelne Anforderungen
aus dem AOSP-Tag `android-14.0.0_r1` lokal vergleichen. Die Versionsnummer 4
bezeichnet die Framework Compatibility Matrix (FCM) für Android 10.
Die folgenden Befehle einmal pro Vergleichsordner mit Bash ausführen.
Die drei öffentlichen Quelldateien werden von Google abgerufen.

```bash
set -o pipefail
dir=out/geraet-a
adb -d exec-out cat /proc/config.gz > "$dir/config.gz"
gzip -t "$dir/config.gz"
tag=refs/tags/android-14.0.0_r1
base=https://android.googlesource.com
curl -fsSL "$base/platform/hardware/interfaces/+/$tag/compatibility_matrices/compatibility_matrix.4.xml?format=TEXT" | base64 -d > "$dir/matrix.xml"
for file in android-base.config android-base-conditional.xml; do
    curl -fsSL "$base/kernel/configs/+/$tag/q/android-4.14/$file?format=TEXT" | base64 -d > "$dir/$file"
done
python3 tools/jny/check_q.py "$dir/report.json" "$dir/config.gz" "$dir/matrix.xml" "$dir/android-base.config" "$dir/android-base-conditional.xml"
```

Die Auswertung vergleicht Kerneloptionen einschließlich bedingter Regeln.
Für Android-HALs nennt sie die gemeinsamen Versionsnummern je Paket.
Sie prüft weder einzelne Instanzen noch die vollständige Zusammenführung
der Manifeste. Sie ersetzt keinen Lauf von `checkvintf` mit einem konkreten
Systemabbild. Aus den Ergebnissen lässt sich keine Installationsfreigabe ableiten.

[FCM-Lebenszyklus](https://source.android.com/docs/core/architecture/vintf/fcm)
· [VINTF-Manifeste](https://source.android.com/docs/core/architecture/vintf/objects)

## Tests ohne Telefon

```sh
python3 -B -m unittest discover -s tools/jny -v
```

# GSI-Kompatibilität mit der CLI untersuchen

Die Vorprüfung für ein Generic System Image (GSI) läuft beim [Erstellen des Geräteberichts](device_info.md#gerätebericht-automatisch-erstellen) automatisch. Die CLI zeigt das Ergebnis und die ermittelte GSI-Architektur an. Die Details stehen unter `analysis.gsi`.

## Vorprüfung einordnen

| Ergebnis | Bedeutung |
| --- | --- |
| `baseline_met` | Das Gerät unterstützt laut Android Treble, wurde mit Android 9 (API 28) oder neuer ausgeliefert und meldet eine bekannte ABI. |
| `treble_not_supported` | Das laufende Android meldet, dass Treble deaktiviert oder nicht unterstützt ist. |
| `inconclusive` | Mindestens ein Basismerkmal ist unbekannt, oder das Gerät wurde vor Android 9 ausgeliefert. |

Die CLI leitet die GSI-Architektur aus der primären Geräte-ABI ab. Wenn die primäre ABI fehlt, verwendet sie den ersten Eintrag der ABI-Liste. `launch_sdk` bezeichnet die API-Stufe bei der Markteinführung. `android_sdk` bezeichnet die API-Stufe des installierten Android. [Android-Dokumentation zu GSI-Anforderungen](https://developer.android.com/topic/generic-system-image/)

## Weitere Befunde

- `version_policy` bewertet die Linker-Einstellung `namespace.default.isolated` im Vendor-Abschnitt. `cross_version_possible` weist auf Unterstützung für neuere Android-Versionen hin. `same_android_only` beschränkt die Auswahl nach diesem Kriterium auf dieselbe Android-Version. Fehlende oder widersprüchliche Angaben ergeben `unknown`.
- `a_b_updates`, `active_slot`, `virtual_a_b`, `dynamic_partitions` und `system_as_root` beschreiben das gemeldete Partitionslayout. Die Mounts und Dateisystemgrößen stehen unter `details.mounts` und `details.filesystems`.
- `vintf_target_level` stammt aus dem Vendor-Manifest. Für die weitere Analyse stehen die [VINTF-Dateien lokal zur Verfügung](device_info.md#gerätebericht-automatisch-erstellen).
- `bootloader_unlocked` beschreibt den gemeldeten Entsperrstatus. Ein verfügbarer [Fastboot-Befund](device_info.md#bootloader-status-mit-fastboot-abfragen) hat bei diesem Feld Vorrang.

Die Angaben helfen bei der Vorauswahl. Ob ein bestimmtes Image auf dem Gerät läuft, hängt auch von dessen Vendor-Anforderungen und Partitionslayout ab. [AOSP-Dokumentation zu GSIs](https://source.android.com/docs/core/tests/vts/gsi)

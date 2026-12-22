# Glossar

## Android und Gerätezugriff

- **AOSP (Android Open Source Project)** – Die offene Quellcodebasis von Android. Sie dient als Ausgangspunkt für die Portierung. [AOSP-Überblick](https://source.android.com/docs/setup/about)
- **ADB (Android Debug Bridge)** – Werkzeug für den Zugriff auf ein laufendes Android-Gerät vom Rechner aus. Der ADB-Server vermittelt zwischen dem CLI-Client und dem Gerät. [ADB-Dokumentation](https://developer.android.com/tools/adb)
- **Fastboot** – Protokoll und Kommandozeilenwerkzeug für die Kommunikation mit einem Gerät im Fastboot-Modus. Der Gerätebericht kann darüber den Sperrstatus des Bootloaders abfragen. [AOSP-Dokumentation](https://source.android.com/docs/core/architecture/bootloader/fastbootd)
- **Platform-Tools** – Bestandteil des Android-SDK, zu dem `adb` und `fastboot` gehören. [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)
- **USB-Debugging** – Android-Entwickleroption, die den Zugriff per ADB über USB ermöglicht. [ADB-Dokumentation](https://developer.android.com/tools/adb)

## Startvorgang und Systemsoftware

- **Bootloader** – Programm, das beim Einschalten vor Android läuft und den Start des Betriebssystems vorbereitet. Der Sperrstatus beeinflusst, welche Systemsoftware auf das Gerät geschrieben und gestartet werden kann. [AOSP-Dokumentation zum Bootloader](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking)
- **AVB (Android Verified Boot)** – Androids Mechanismus zur Überprüfung der Integrität und Herkunft der Systemsoftware beim Start. Die Vertrauenskette erstreckt sich bis zu geprüften Partitionen wie `system` und `vendor`. [AOSP-Dokumentation zu Verified Boot](https://source.android.com/docs/security/features/verifiedboot)
- **Firmware** – Im Projekt die vom Hersteller für das Gerät ausgelieferte Systemsoftware. Die Buildnummer kennzeichnet den installierten Softwarestand.
- **Kernel** – Kern des Betriebssystems. Der Linux-Kernel von Android verwaltet unter anderem Prozesse, Speicher und den Zugriff auf Hardware. [Android-Architektur](https://source.android.com/docs/core/architecture)
- **Image** – Abbild einer Partition oder eines Dateisystems. Beim Flashen wird ein solches Abbild in den Gerätespeicher geschrieben.

## Partitionen und Updates

- **Partition** – Speicherbereich für einen bestimmten Teil der Gerätesoftware. `system` enthält das Android-System, `vendor` die hardwarespezifische Implementierung. [Android-Partitionen](https://source.android.com/docs/core/architecture/partitions)
- **Mount** – Einbindung eines Dateisystems unter einem Pfad wie `/vendor`. Der Gerätebericht erfasst, welche Dateisysteme wo eingebunden sind.
- **A/B-Updates und Slots** – A/B-Geräte können ein Update auf einem anderen Satz von Partitionen vorbereiten, während das aktuelle System im aktiven Slot läuft. [AOSP-Dokumentation zu A/B-Updates](https://source.android.com/docs/core/ota/ab)
- **Virtual A/B** – Variante von A/B-Updates, bei der Änderungen an dynamischen Partitionen vorübergehend in Snapshots liegen. [AOSP-Dokumentation zu Virtual A/B](https://source.android.com/docs/core/ota/virtual_ab)
- **Dynamische Partitionen** – Logische Partitionen wie `system` und `vendor`, deren Größen innerhalb der physischen `super`-Partition angepasst werden können. [AOSP-Dokumentation zur Partitionierung](https://source.android.com/docs/core/ota/dynamic_partitions/implement)
- **System-as-Root** – Layout, bei dem das Systemabbild auch das Wurzeldateisystem enthält. [AOSP-Dokumentation zum Partitionslayout](https://source.android.com/docs/core/architecture/partitions/system-as-root)

## GSI und Kompatibilität

- **GSI (Generic System Image)** – Generisches Android-Systemabbild auf Basis von AOSP. Es verwendet die vorhandene Vendor-Implementierung eines geeigneten Treble-Geräts. [Android-Dokumentation zu GSIs](https://developer.android.com/topic/generic-system-image/)
- **Treble** – Android-Architektur, die das allgemeine Android-System über definierte Schnittstellen von der gerätespezifischen Vendor-Implementierung trennt. [Android-Systemarchitektur](https://source.android.com/docs/core/architecture/partitions/shared-system-image)
- **ABI (Application Binary Interface)** – Legt fest, für welche Prozessorarchitektur und binären Schnittstellen nativer Code gebaut ist. Ein Beispiel ist `arm64-v8a`. [Android-ABIs](https://developer.android.com/ndk/guides/abis)
- **API-Level** – Zahl, die den Schnittstellenstand einer Android-Version bezeichnet. Der Gerätebericht erfasst sowohl die API-Stufe der Markteinführung als auch die der installierten Version. [AOSP-Dokumentation zu API-Stufen](https://source.android.com/docs/core/architecture/api-flags)
- **HAL (Hardware Abstraction Layer)** – Standardisierte Schnittstelle, über die Android gerätespezifische Funktionen wie Kamera oder Audio anspricht. [Android-Architektur](https://source.android.com/docs/core/architecture)
- **VINTF (Vendor Interface)** – Beschreibt anhand von Manifesten und Kompatibilitätsmatrizen, welche Schnittstellen das Android-Framework und die Vendor-Implementierung bereitstellen oder benötigen. [AOSP-Dokumentation zu VINTF](https://source.android.com/docs/core/architecture/vintf)
- **FCM (Framework Compatibility Matrix)** – Anforderungen des Android-Frameworks an die Vendor-Implementierung. Das Attribut `target-level` im Geräte-Manifest gibt deren angestrebte FCM-Version an. [AOSP-Dokumentation zu Geräte-Manifesten](https://source.android.com/docs/core/architecture/vintf/dm)
- **VNDK (Vendor Native Development Kit)** – Sammlung nativer Bibliotheken, die Android für Komponenten auf der Vendor-Partition bereitstellt. [AOSP-Dokumentation zu VNDK](https://source.android.com/docs/core/architecture/vndk)
- **Vendor-Linker-Namespace** – Regeln dafür, aus welchen Pfaden und anderen Namensräumen gerätespezifische Programme native Bibliotheken laden dürfen. [AOSP-Dokumentation zu Linker-Namespaces](https://source.android.com/docs/core/architecture/vndk/linker-namespace)

# Android-Telefon über ADB verbinden

**Motivation:** Ein direkter Anschluß des Android-Telefons an PC 2 über USB ist nicht möglich. Darum wird das Telefon an PC 1 angeschlossen. PC 2 sendet seine Abfragen über das private LAN an den ADB-Server auf PC 1.

![PC 2 verbindet sich über TCP-Port 5037 mit dem ADB-Server auf PC 1. Das Android-Telefon ist per USB an PC 1 angeschlossen.](adb_connect.drawio.png)

## Vorbereitung

- Beide Windows-11-Rechner befinden sich im selben LAN.
- Auf beiden Rechnern dieselbe Version der von ADB installieren, z.B. über `scoop install adb`.

## Telefon an PC 1 anschließen

- Am Telefon in den Entwickleroptionen **USB-Debugging** einschalten.
- Telefon per USB an PC 1 anschließen und die Debugging-Abfrage bestätigen.
- Auf PC 1 mit `adb devices -l` prüfen, ob das Telefon als `device` angezeigt wird.

## ADB-Server auf PC 1 im LAN bereitstellen

- Den lokalen ADB-Server beenden und den LAN-fähigen Server starten.

  ```powershell
  adb kill-server
  adb -a -P 5037 nodaemon server
  ```

- `-a` lässt den Server auf allen Netzwerkschnittstellen lauschen, sodass PC 2 ihn über das LAN erreicht.
- `-P 5037` legt den TCP-Port des ADB-Servers auf PC 1 fest. `5037` ist der Standardport und kann beim Start weggelassen werden.
- `nodaemon server` startet den Server im Vordergrund. **Strg+C** beendet ihn.

## Telefon von PC 2 abfragen

- In PowerShell mit `-H` die Adresse von PC 1 und mit `-P` dessen ADB-Port angeben. Die Seriennummer des Telefons mit Status `device` eingeben, um das Modell abzufragen.

  ```powershell
  $pc1 = '192.168.178.20'
  adb -H $pc1 -P 5037 devices -l
  $serial = Read-Host 'Seriennummer aus der Geräteliste'
  adb -H $pc1 -P 5037 -s $serial shell getprop ro.product.model
  # oder bei nur einem USB Gerät und default Port
  adb -H $pc1 -d shell getprop ro.product.model
  ```

## Zugriff beenden

- Auf PC 1 den ADB-Server mit **Strg+C** beenden.
- Falls die optionale Firewall-Regel angelegt wurde, diese auf PC 1 in PowerShell **als Administrator** mit `Remove-NetFirewallRule -Name 'ADB-LAN-PC2'` entfernen.

## Fehlersuche beim Verbindungsaufbau

- Auf PC 2 mit `Test-NetConnection $pc1 -Port 5037` prüfen, ob der ADB-Server erreichbar ist.
- Schlägt der Test fehl, prüfen, ob der ADB-Server auf PC 1 noch läuft und das Netzwerkprofil dort auf **Privat** steht.
- Falls die Windows-Firewall die Verbindung blockiert, TCP-Port 5037 auf PC 1 in PowerShell **als Administrator** für PC 2 freigeben.

  ```powershell
  New-NetFirewallRule -Name 'ADB-LAN-PC2' -DisplayName 'ADB von PC 2' `
      -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5037 `
      -LocalAddress 192.168.178.20 -RemoteAddress 192.168.178.66 -Profile Private
  ```

[Android-Debug-Bridge-Dokumentation](https://developer.android.com/tools/adb) · [ADB-Kommandozeilenreferenz](https://android.git.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md)

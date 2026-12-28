# App-Hub für Android

Zeigt, installiert und aktualisiert die eigenen Android-Apps von Rolf Walker (privater Eigengebrauch, ab Android 12).

**Installieren:** Im [neusten Release](https://github.com/rolfwalker71-commits/AppHub-releases/releases/latest) die Datei `AppHub-….apk` laden und öffnen. Danach aktualisiert sich der Hub selbst.

## Dateien
- `catalog.json`: von Hand gepflegt. Eine neue App braucht hier einen Eintrag, sonst nichts.
- `index.json`, `pins.json`, `icons/`: erzeugt die Action «Index» stündlich aus den neusten Releases. Nicht von Hand ändern.

Der Hub liest nur `index.json`. Paketname und Signatur jeder App sind in `pins.json` festgehalten. Weicht ein neues Release davon ab, bleibt der alte Eintrag stehen und die Action schlägt fehl.

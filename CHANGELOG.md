# Changelog

## 2026.12.3 (2026-12-26)

- Added a direct **Add script occurrence** option. It lets the same script be placed multiple times as a main button, chip, page button, or page entity, with separate names, icons, and variables for each occurrence.

## 2026.12.2 (2026-12-26)

- Added a **Dashboard** switch for each screen. It shows or dismisses the dashboard, reflects its visible state, and keeps it dismissed when switched off.
- Added buttons to restart PiPup, show or hide the welcome screen, and wake the Android display.

## 2026.12.1 (2026-12-26)

- Added **General settings** for screen mode, dashboard URL, broadcast URL, clock, call state, entrance controls, return timing, dimensions, and PiPup maintenance. Added short descriptions to every options menu and form.
- Added per-screen **Arcane Screen** or **Home Assistant dashboard** display mode. HA dashboards open in PiPup's WebView and use Home Assistant's own sign-in flow.
- Replaced the Main screen's Script data text field with **Edit script variables**, which accepts YAML including Home Assistant's `data:` block. The same script can be added multiple times to main buttons, chips, page buttons, or page entities, each with its own variables and customized display name.
- Added **Arrange item order** to set the position of Main screen buttons/chips and page buttons/entities within their section.
- Split PiPup version and Android microphone, overlay, audio-settings, and notification checks into individually named diagnostic sensors. All diagnostics share one ADB check.
- PiPup installation uses the pinned `1.3.0-arcane6` APK. When switching to an APK with a lower Android versionCode, installation first tries Android's downgrade option, then falls back to uninstall/reinstall and reapplies permissions.

## 2026.12.1b3 (pre-release)

- Reverted PiPup to the exact patched APK from release `2026.12.0` and restored its reported version `1.3.0-arcane6`. The APK is checksum-pinned and has the same versionCode as that release.
- PiPup installation now tries Android's `-d` install option when switching to an older versionCode, then falls back to uninstall/reinstall if Android rejects the downgrade. Permissions are reapplied after installation.

## 2026.12.1b2 (pre-release)

- Re-published the beta with the exact same official PiPup `1.3.0` APK as `2026.12.1b1` (SHA-256: `460d96d4b149ed4193f79f73384ec566603f4d01b77b32bc6836db5cf3b6c05b`).

## 2026.12.1b1 (pre-release)

- Added a per-screen display mode to show either Arcane Screen or a Home Assistant dashboard view in PiPup. Configure a route such as `/lovelace/0`; if Home Assistant asks for authentication, sign in through its own page on the device. Arcane Screen does not collect or store Home Assistant login credentials.
- Updated PiPup diagnostics and automatic installation to expect the official upstream PiPup `1.3.0` release distributed with this beta.
- Documented that dashboard performance depends on its cards and the Android screen's hardware.

## 2026.12.0 (2026-12-25)

Feature release since the Arcane Screen fork from the original 0.1.3.1 release.

- **Flexible pages:** configure up to eight pages per screen, hide pages separately on each screen, split button and entity rows where you choose, and add optional headers between rows. Button rows hold up to seven items; entity rows can use two or four columns. Move between pages with swipes or arrows and exit directly. The main screen keeps its six big buttons and eight chips.
- **Custom controls:** add buttons for any Home Assistant domain, toggle covers, pass script variables through the UI or JSON, and customize names and icons for buttons, chips, entities and sensors. Long-press supported light buttons for brightness, color temperature and color controls.
- **Configuration transfer:** export and import the complete screen configuration, including newer options.
- **Camera dashboard:** view four camera feeds at a time, swipe or page through larger camera lists, and tap a camera to enlarge it.
- **Energy dashboard:** browse energy distribution and electricity history, live electricity rates and battery state of charge/capacity, plus hourly water and gas pages from Home Assistant's Energy configuration.
- **Voice between screens:** record and broadcast a message to selected screens, choose one to five plays, and have the repeat count remembered. Start live calls between screens with an incoming-call screen and ringing until answer or decline.
- **Screen-to-screen navigation:** swipe between configured devices from the main screen; the active screen name appears above the clock, and the original screen returns after 90 seconds.
- **PiPup controls and diagnostics:** inspect the installed APK, permissions and memory; apply permissions or reinstall PiPup from the integration; open Android settings; configure nightly restarts; and automatically trim memory when needed.

Related open PiPup pull requests:

- [#113 Add sound-only playback endpoint](https://github.com/mhoogenbosch/PiPup/pull/113)
- [#115 Return to saved Arcane dashboard from PiPup launcher](https://github.com/mhoogenbosch/PiPup/pull/115)

## 0.1.5.19

- Updated the custom PiPup APK base from v0.31.0 to upstream v1.2.0 while retaining Arcane's restricted HTTPS microphone access.
- Removed the unreliable all-channel notification toggle from screen options and stopped overriding Android's notification setting at startup. Use `arcane_screen.open_pipup_notification_settings` to change the Service channel manually.

## 0.1.5.18

- Added an optional HTTPS Home Assistant origin for voice broadcast; the microphone button stays hidden when it is blank.
- Added a 1–5 broadcast repeat selector that remembers the last choice and waits for each playback to finish before replaying.
- PiPup install/update now grants microphone and audio app permissions, plus Android 13+ notification permission.
- Updated Arcane PiPup to 0.31.3-arcane1 with Android notification permission declared.

## 0.1.5.17

- Fixed Android WebView microphone capture by granting PiPup audio-routing settings permission in addition to microphone permission.
- Updated the custom PiPup app version so the integration installs this microphone fix automatically.

## 0.1.5.16

- Added an Arcane PiPup build that declares microphone permission and grants WebView audio capture only to the configured HTTPS Home Assistant origin.
- The integration installs the Arcane PiPup release APK, grants its microphone permission over ADB, and installs it automatically when the app version changes.
- The release workflow builds and publishes `PiPup.apk` with a SHA-256 checksum from pinned PiPup v0.31.0 source.
- Replacing the official PiPup signing certificate requires one uninstall/reinstall; PiPup app-local data is reset during that migration.

## 0.1.5.15

- Added a Main screen voice broadcast button to record a short message and send it to other configured Arcane Screens.
- Added short-lived, local-only audio delivery through Home Assistant and PiPup playback on the selected screens.

## 0.1.5.14

- Replaced the Android WebView native light color picker with an on-screen color palette.

## 0.1.5.13

- Opened light controls directly when a light button is held, without relying on Android WebView to synthesize a click.

## 0.1.5.12

- Fixed touch handling for light brightness and color-temperature controls on Android WebView screens.

## 0.1.5.11

- Removed default section labels from pages when their optional headers are blank.

## 0.1.5.10

- Fixed a missing import that stopped the screen data feed after adding Main screen chip customization.

## 0.1.5.9

- Added UI customization for Main screen chip names and icons.

## 0.1.5.8

- Changed page entities and sensors to compact name / state rows, with a per-page default of 2 or 4 entities per row.

## 0.1.5.7

- Fixed optional page headers so blank values save as empty instead of restoring the previous text.

## 0.1.5.6

- Fixed clearing saved page buttons and entities headers in the page editor.

## 0.1.5.5

- Expanded the selectable button and page icons with appliance, media, network, home, and sensor symbols.

## 0.1.5.4

- Added UI customization for page entity and sensor tile names and icons.
- Renamed the big-button customization menu item to clarify it covers Main screen and page buttons.

## 0.1.5.3

- Added a main-screen camera page with four live previews per page, swipe or arrow navigation, and tap to enlarge / restore.
- Fixed clearing the optional buttons and entities headers on a page.

## 0.1.5.2
- Added a per-page checkbox to show or hide each page on an individual screen.

## 0.1.5.0

- Long-press a light big button to open brightness, color-temperature, and color controls supported by that light.

## 0.1.4.9

- Added a guided UI to edit script variables while keeping the Script data JSON field available.
- Added a UI row editor for page button/entity row sizes and per-row headings.
- Added a Visit link on each screen device to open its configured dashboard page in a browser.

## 0.1.4.8

- Replaced JSON button name / icon overrides with a guided UI to select and customize each Main screen or page big button.

## 0.1.4.7

- Added per-button name and icon overrides for Main screen and page buttons, with values aligned to selected button order.

## 0.1.4.6

- Refresh Android Settings before opening PiPup's notification page so the global notification toggle reflects the latest ADB state.

## 0.1.4.5

- Added `arcane_screen.open_system_settings` to open the Android Settings home screen on a selected device over ADB.

## 0.1.4.4

- Apply PiPup's global Android notification AppOp and read it back to confirm Android accepted the configured on / off state.

## 0.1.4.3

- Increased ADB command and file-transfer timeouts from 30 to 45 seconds for slower screens during PiPup installation.

## 0.1.4.2

- Moved the PiPup Android notification enable / block control into each screen's options. It applies through ADB when the screen starts or its options are reloaded.
- The option controls all PiPup notification channels; the Android settings service remains available for channel-specific controls.

## 0.1.4.1

- Added `arcane_screen.set_pipup_notifications` to enable or block PiPup's Android notifications through ADB.
- This uses Android's package-level notification AppOp, so it affects all PiPup notification channels.

## 0.1.4.0

- Added `arcane_screen.open_pipup_notification_settings`, which uses ADB to open PiPup's Android notification settings so its notification sound can be changed on the device.

## 0.1.3.9

- Fixed a Main screen flash when switching directly between pages.

## 0.1.3.8

- Added previous / next controls and horizontal swipe navigation between pages.

## 0.1.3.7

- Restored the Main screen limits to 8 chips and 6 big buttons, with its fixed two-column button layout. Page count and per-page content stay independent.

## 0.1.3.6

- Added the main screen's exit control to every page.

## 0.1.3.5

- Increased the number of pages per screen from seven to eight.

## 0.1.3.4

- Kept custom row sizes and per-row headings on pages only; main screen buttons use a fixed seven-column layout.
- Added optional per-row headings for page buttons and page entities. For example, set row sizes to `[7, 2]` and row headers to `["", "Upstairs"]` to label the second row.
- Fixed row sizes and section headings not being included in screen feed data.

## 0.1.3.3

- Added an Export / import configuration option to copy screen options and pages between configured screens.
- Export JSON from the source screen, then import it on the destination screen. Import replaces the destination's current options.
- Import keeps newly added option keys automatically, so option additions do not need a matching transfer-code allowlist update.

## 0.1.3.2

- Removed practical caps on buttons, chips, and page entities. Rows display up to seven items.
- Added configurable row sizes and optional section headers to pages.
- Buttons can select entities from any Home Assistant domain; cover buttons open or close based on the cover state.
- Added JSON script data support. In **Main screen** options, enter an object keyed by script entity ID. For example:

  ```json
  {
    "script.cleaning": {
      "option": "sweeping",
      "segments": [4, 5, 6, 2]
    },
    "script.full_clean": {
      "option": "sweeping_and_mopping",
      "segments": [6]
    }
  }
  ```
  Each value is passed to Home Assistant under the `variables` field required by `script.turn_on`. The script can reference keys directly in templates, for example `{{ option }}` or `{{ segments }}`. The same mapping works for script buttons on pages.

- A long press on a light button raises its brightness.

### Configure row sizes

In Main screen options, set **Button row sizes** to a JSON list such as `[5, 7]`. This puts five buttons on the first row and seven on the second. Remaining buttons are placed on rows of seven. Leave the field empty to use seven per row throughout.

On a page, **Button row sizes** and **Entity row sizes** use the same format. **Optional buttons header** and **Optional entities header** set the section headings. Leave those fields empty to use the default headings.

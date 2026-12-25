# Changelog

## 0.1.5.20rc4 (pre-release)

- Fix screen swipes by forcing PiPup WebView to reload the selected screen's feed; show the current screen name above the clock on every screen.

## 0.1.5.20rc3 (pre-release)

- Make screen-to-screen swipes work on older Android WebViews by handling touch events as well as pointer events.

## 0.1.5.20rc2 (pre-release)

- Swipe left or right on the main screen to view another configured screen. The active screen name appears above the clock, and the dashboard returns to the original screen after 90 seconds without interaction.

## 0.1.5.20rc1 (pre-release)

- Fix PiPup launcher return after dismissing Arcane: read the saved dashboard URL from device-protected preferences and put PiPup's task behind Android Home so its status activity cannot cover the overlay. Verified on device 0.72.

## 0.1.5.20b28 (pre-release)

- Fix PiPup launcher taps when Android reuses an existing activity. Verified on device 0.71: tapping the app returns to the Arcane dashboard.

## 0.1.5.20b27 (pre-release)

- Tapping the PiPup launcher icon now returns to the saved Arcane dashboard. Added `arcane_screen.open_pipup_app_settings` to open PiPup's own status and permission screen when needed. This release requires PiPup `1.3.0-arcane2`.

## 0.1.5.20b26 (pre-release)

- Include a patched PiPup 1.3.0 test APK with a sound-only endpoint so incoming-call chimes can repeat without reopening the call popup. The integration installs it automatically; Android may uninstall the prior PiPup app once because the test APK uses a different signing key, which resets PiPup's local settings.

## 0.1.5.20b25 (pre-release)

- Lowered the main round action buttons to keep taps clear of Android's top notification edge.
- Repeat the incoming PiPup chime through a sound-only endpoint, keeping the call popup open; stop ringing on answer or decline. This requires the matching PiPup app update.
- Derive the Home consumed value from the configured energy flows when no Home meter has data.
- Show only electricity live-rate cards on Energy now, with Grid first; water and gas stay on their own pages.
- Convert recorder statistics into the displayed water and gas units separately.

## 0.1.5.20b22 (pre-release)

- Fall back to deriving Home consumption from configured energy flows when the Home meter has no hourly statistics.
- Keep battery names distinct and show state of charge and capacity when configured.
- Add separate swipe pages with hourly totals and live rates for water and gas; keep chart labels inside the visible area.
- Use the official PiPup v1.3.0 APK now that the upstream release is stable.

## 0.1.5.20b21 (pre-release)

- Reworked Energy into a distribution diagram and stacked hourly electricity chart, with a swipeable live rates page.
- Added battery grid-import, solar-charge, home-export, and grid-export flows to Energy data.

## 0.1.5.20b20 (pre-release)

- Energy dashboard reads both current and legacy Home Assistant Energy preference formats.
- Moved the main screen's round action buttons above the weather cards and centered them in the weather column.

## 0.1.5.20b19 (pre-release)

- Added an optional Energy dashboard page that reads configured Home Assistant energy sources, shows live rate values, and graphs today's hourly usage.
- Call screens now show “Call in progress” after the audio connection is established instead of reverting to “Connecting…”.

## 0.1.5.20b18 (pre-release)

- Call screens now show “Call in progress” after the audio connection is established instead of reverting to “Connecting…”.

## 0.1.5.20b17 (pre-release)

- Added an automatic, non-restarting PiPup memory trim option. It checks every 10 minutes, runs only above a memory threshold, skips calls, and has a 30-minute cooldown.
- The memory sensor now reports automatic trim configuration and the last trim time.
- Reduced screen interaction and redraw overhead by avoiding a computed-style read on every touch and batching glass-panel layout measurements.

## 0.1.5.20b16 (pre-release)

- Added a per-screen toggle for the nightly PiPup restart; existing screens keep the current enabled default and 03:30 time.
- Added a PiPup memory diagnostic sensor with process PSS and Android available-memory attributes.

## 0.1.5.20b15 (pre-release)

- Make incoming calls play PiPup's built-in chime by recreating the dashboard popup before showing the call page. PiPup does not replay a sound when updating an existing popup in place.

## 0.1.5.20b14 (pre-release)

- Fixed live calls failing after the target screen rang. The caller's signaling URL now drops the dashboard-only screen key and ID when switching to the call-session endpoint.

## 0.1.5.20b13 (pre-release)

- Use the official PiPup v1.3.0-beta.2 APK, which includes the WebView microphone audio-routing permission from upstream PR #110.
- Verify the upstream APK SHA-256 before attaching it to the Arcane Screen release; remove the custom APK build patch from the workflow.

## 0.1.5.20b12 (pre-release)

- Load the dashboard from the configured HTTPS broadcast/call origin so WebView microphone access uses the same secure origin as PiPup's allow-list.

## 0.1.5.20b11 (pre-release)

- Added **Send again** after a broadcast so the same recorded clip can be replayed without recording again.
- Incoming calls now wake the target screen through PiPup and play its built-in chime when the call page opens.

## 0.1.5.20b10 (pre-release)

- Refresh PiPup diagnostics immediately when the sensor is added, and expose its last-check timestamp.

## 0.1.5.20b9 (pre-release)

- Rebuilt the PiPup v1.3.0-beta.1 source with `MODIFY_AUDIO_SETTINGS` declared for Android WebView microphone capture on intercom hardware.
- Added `1.3.0-beta.1-arcane1` as the PiPup version so screens automatically replace the official-signed beta with this test build.

## 0.1.5.20b8 (pre-release)

- Added a per-screen **Reinstall PiPup APK** button to reinstall the expected APK even when its version already matches.

## 0.1.5.20b7 (pre-release)

- Added a per-screen **Apply PiPup permissions** button to reapply Android microphone, notification, and overlay permissions over ADB without restarting PiPup.
- PiPup diagnostics now include the audio-routing permission needed by some Android WebViews to capture microphone audio.

## 0.1.5.20b6 (pre-release)

- Added a per-screen PiPup diagnostics sensor showing the installed and expected APK versions plus microphone, overlay, and notification permission status.

## 0.1.5.20b5 (pre-release)

- Reapply PiPup overlay and microphone permissions during integration setup, including when the correct APK is already installed.

## 0.1.5.20b4 (pre-release)

- Replaced the broadcast repeat dropdown with five visible tap choices for better compatibility with Android WebView.

## 0.1.5.20b3 (pre-release)

- Removed the obsolete PiPup notification toggle from the Main screen options form. Android notification settings remain available through the dedicated settings service.

## 0.1.5.20b2 (pre-release)

- Use the official PiPup v1.3.0-beta.1 APK, which includes upstream microphone support, instead of building a patched APK.
- Defer loading the screen device module until the config flow needs it.

## 0.1.5.20b1 (pre-release)

- Added live screen-to-screen calls. The Main screen has a Call button; the other screen gets an Answer/Decline popup, and declining plays a short signal on the caller screen.
- Added local Home Assistant signaling and peer-to-peer WebRTC audio for calls.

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

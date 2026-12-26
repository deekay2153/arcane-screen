# Arcane Screen

**Turn a Hikvision indoor station into a calm, fast Home Assistant dashboard.**

A glass-style home dashboard and notification centre for Hikvision indoor stations (DS-KH9510) and other Android intercom screens, driven by Home Assistant.

![Before: the stock Hikvision screen. After: Arcane Screen](docs/before-after.webp)

![Arcane Screen dashboard with the active screen name, pages and eight chips](docs/dashboard.png)

| Banners from Home Assistant | Tap a chip for a card |
|---|---|
| ![A banner saying Alex is home](docs/banner-home.webp) | ![The front gate card with Open and Close](docs/chip-card.webp) |
| **Quick buttons and pages** | **Energy distribution and electricity use** |
| ![Quick buttons in place of the week forecast](docs/buttons.png) | ![Energy distribution and today's electricity chart](docs/energy-dashboard.png) |

| **Seven wallpapers, picked on the screen** | **Welcome-home cameras** |
| ![The wallpaper picker](docs/wallpaper-picker.webp) | ![Welcome home with three sample camera tiles](docs/welcome-home.webp) |

| Bin night: amber the evening before… | …red if the bins still aren't out |
|---|---|
| ![A "Bins out tonight" notice with the glass tinted amber](docs/notice-bin.webp) | ![A "Bins still not out" notice with the glass tinted red](docs/notice-bin-red.webp) |
| **Rain on the washing** | **Watering, washing machine, anything that starts and finishes** |
| ![A "Rain soon" banner](docs/banner-rain.webp) | ![A "Watering the garden" banner](docs/banner-water.webp) |

**Welcome home:** someone gets home, and the screen greets them with up to three live cameras until the garage shuts.

![Welcome home, Alex, with three camera tiles](docs/welcome-home.webp)

![The seven wallpapers](docs/wallpapers.webp)

*Screenshots use sample data and drawn sample camera pictures.*

Clock, weather now and for the week, what's up next in your calendars, a row of chips for the things you glance at (alarm, gate, garage, power, a room's temperature…), optional big buttons for the lights that matter, and banners and notices Home Assistant can put over it. Seven ready-made [blueprints](#ready-made-blueprints) cover welcome home, bin night, rain on the washing, arrivals, things left open, things that start and finish, and parcels. It steps aside when the intercom rings and comes back afterwards.

Built and tested on a **Hikvision DS-KH9510 indoor station** (Android 10, 1024×600). Other Android screens may work: reports welcome.

> Free and open source (MIT). Not affiliated with or endorsed by Hikvision, PiPup or Home Assistant.

## How it works

- The screen runs [PiPup](https://github.com/mhoogenbosch/PiPup), a small Android app that shows a web page on top of whatever is on screen.
- This integration **installs PiPup for you**, gives it permission to draw over other apps, and shows the dashboard page.
- The page is loaded **once** and keeps a line open to Home Assistant, which pushes new data down it. The page is never re-sent, so no white flashes.
- The page is designed for weak intercom hardware: no live blur, nothing moving behind the glass, only the changed part redrawn.

## Install

1. HACS → ⋮ (top right) → Custom repositories → add `https://github.com/deekay2153/arcane-screen` with type **Integration**. Then find **Arcane Screen** in HACS, download it and restart Home Assistant.
2. Settings → Devices & services → Add integration → **Arcane Screen**.
3. Enter the screen's IP address and pick its type:
   - **Hikvision indoor station:** next you enter the station's admin login (the one for its web page). The integration uses it to switch ADB on. It tries once each time you press Submit, and if the station ever refuses the login it stops trying until you type it again, so a wrong password can't lock the station's admin account. Some newer firmware (for example a DS-KH9310 on 2.2.88) no longer lets the integration switch ADB on: turn it on once in the screen's own Developer options, then set up as normal.
   - **Other Android screen:** turn on network ADB on the screen yourself first, and accept the "Allow debugging" prompt on the screen the first time. Also pick this for a Hikvision station that has no web page, or whose ADB you already switch on yourself.
   - The screen needs **Android 6.0 or newer** (PiPup's minimum). Older screens, such as some first-revision Hikvision stations, get a message saying so and nothing is installed.
4. The integration downloads PiPup from its official GitHub release, checks the file, installs it and starts it. This takes a minute or two.
5. Open the integration's **Configure** to pick what the screen shows.

## Options

| Option | What it does |
|---|---|
| Weather | Any weather entity. Shows now, the next 6 hours, and the week. |
| Hourly weather | Optional. Some providers (for example the Australian BOM integration) keep the hourly forecast on a separate weather entity: pick it here, or the hourly row stays empty. |
| Calendars | One or more calendars for "Up next" (next 7 days). |
| Cameras | Optional list of camera entities. When configured, a camera button opens a page with four live camera previews at a time. Swipe or use the arrows to move between groups; tap a camera to enlarge it, then tap it again to return to the grid. |
| Enable Energy dashboard page | Adds an Energy button to the main screen. Swipe through the electricity flow and hourly chart, live rates and battery state of charge/capacity, and separate hourly water and gas pages. It uses the sources configured in Home Assistant's Energy dashboard, including battery flows to and from the grid. |
| Screen to display (General settings) | Choose Arcane Screen or a Home Assistant dashboard. Home Assistant mode opens the dashboard route below in PiPup's WebView; sign in on the screen if Home Assistant asks. |
| Home Assistant dashboard path (General settings) | The route used in Home Assistant mode, for example `/lovelace/0` or `/dashboard-energy/energy`. Arcane Screen does not store HA credentials; the WebView may need signing in again if HA expires its session. |
| Voice broadcast (General settings) | Optional. Enter an HTTPS Home Assistant URL to enable the microphone button. Select screens, choose 1 to 5 plays (defaults to 1 and remembers your last choice), record up to 60 seconds, then press Send. |
| Screen calls (General settings) | Optional. Configure the HTTPS Home Assistant origin on both screens. The phone button opens a live call; the called screen rings every five seconds until answered or declined, and a decline plays a tone on the caller screen. |
| Chips | Up to 8 entities along the bottom. The symbol and tint show the state. A tap opens a card with the state and, where it makes sense, buttons (on/off, open/close, run). |
| Big buttons | Up to 6 entities from any domain, shown in place of the week forecast. The Main screen uses its fixed two-column layout. Long-press a light button to open brightness, color-temperature, and color controls supported by that light. |
| Show big buttons only while… | Optional on/off entity, for example a "babysitter mode" helper, so the buttons only appear when you want them. |
| Intercom call entity (General settings) | Optional. While its state is not idle/off, the dashboard steps aside, and it comes back 5 seconds after the call ends. For Hikvision, use a call-state sensor from a Hikvision intercom integration. |
| 24-hour clock (General settings) | Shows the time in 24-hour format instead of AM/PM. |
| Let chips open gates, garage doors and doors (General settings) | Off by default: these covers show state but have no Open/Close controls. See *Who can control what* before enabling. |
| Come back after (minutes) (General settings) | The exit button hides the dashboard; it returns by itself after this long. |
| Restart PiPup nightly / restart time (General settings) | Optional nightly restart, enabled by default at 03:30. Skipped if a call is in progress. |
| Automatically trim PiPup memory when needed (General settings) | Enabled by default. Android is asked to trim PiPup without restarting it when PiPup reaches 256 MB PSS or available device RAM falls to 512 MB or less. Skipped during calls and limited to once every 30 minutes. |
| Width / height (General settings) | The screen size in pixels (default 1024 x 600). |

Options are grouped into **Main screen** for displayed content, **General settings** for device behavior, and **Pages** for extra screens. Each menu item and form includes a short description.

Home Assistant dashboards use the same PiPup WebView as Arcane Screen. A simple dashboard may work well, while dashboards with many cards or heavy custom cards can be slower on intercom hardware. The dashboard route is local to the configured Home Assistant URL; credentials are handled by Home Assistant's regular login page, not by an integration password field.

To copy settings between screens, open **Export / import configuration** in the source screen's options, choose **Export**, and copy the JSON from the field. On the destination screen, open the same option, choose **Import**, paste the JSON, and submit. This replaces the destination screen's options, including its pages; it does not copy the screen address or connection credentials. Export includes all options currently saved for that screen, and import preserves new option keys automatically, so adding an option does not require a separate transfer-code update.

### Pages

Up to 8 pages, shown as a row of buttons just above the chips. Tapping one opens a clean screen of its own. Use the previous / next arrows in the top right or swipe across the page content to move between pages without returning to the Main screen. The back arrow returns to Main; the exit button closes the dashboard. It also goes back to Main by itself after 90 seconds without a tap. For each page you choose:

| Option | What it does |
|---|---|
| Name / icon | What the button in the row shows. |
| Show this page on this screen | Check this box to show the page button on this screen. Clear it to hide the page on this screen. Each screen has its own setting, so the same page configuration can be shared across devices with different visible pages. |
| Big buttons | Any number of entities from any domain. A tap toggles, runs, or opens/closes them where supported. Long-press a light button to open its supported brightness, color-temperature, and color controls. |
| Button names / icons | Open **Customize big button names and icons**, select a button, then enter its display name and choose an icon. Each button can be customized separately. |
| Entities and sensors | Any number of entities, shown in compact rows with the entity name on the left and its value or state on the right. A tap opens the same card as a chip (with on/off, open/close, run where allowed). |
| Entities per row by default | Choose 2 or 4 entity columns. Custom row sizes in **Customize page rows and headers** override this default for rows you define. |
| Headers and row sizes | The page form has a buttons header and an entities header. Use **Customize page rows and headers** to add/edit rows, set 1–7 items per row, and add an optional heading above each row. Rows without a custom size default to seven items. |
| Position / delete | Move the page along the row, or remove it. |

The same rules as the chips apply: locks and alarms stay view-only, and gates, garage doors and doors only get Open/Close if that option is on.

The **Customize main chips** option lets you set the displayed name and icon for each chip along the bottom of the Main screen. The **Customize main and page buttons** option lists big buttons together. Select an item, enter a label such as “Sweep upstairs,” and choose an icon from the expanded list. Leave its name empty and choose **Default** to restore the entity's normal display. The **Customize page entities and sensors** option does the same for tiles on pages. These only change how items look; their actions and script data stay the same.

Use **Arrange item order** to move a chip, big button, page button, or page entity/sensor to a chosen position within its section. Position 1 is first.

### Voice broadcast

First, open Arcane Screen options → **General settings** and enter **HTTPS Home Assistant URL for voice broadcast and calls**. Use the root origin the screen can reach, such as `https://homeassistant.example.com:8123` (no path). Leave it blank to hide the broadcast and call buttons. A valid HTTPS URL is required because Android WebView only grants microphone capture to a secure page origin; when configured, Arcane loads the dashboard from this same URL so it matches PiPup's microphone allow-list. If you have an older entry whose screen URL is already HTTPS, it is prefilled automatically.

Tap the microphone button, select one or more other configured screens, choose how many times the clip should play, then press **Record voice**, **Stop**, and **Send**. After sending, press **Send again** to replay the same clip without recording it again. Repeat choices from 1 to 5 are saved on that screen; the next broadcast starts with the last value you chose. Each selected screen waits for one playback to finish before the next repeat. The clip is limited to 60 seconds and 8 MB, held temporarily by Home Assistant, and served only to devices on the local network through a random, short-lived URL.

Cross-screen swiping lets you move between configured devices from the Main screen; the active screen name appears above the clock. After 90 seconds without interaction, it returns to the screen where you started. The pinned PiPup build is based on upstream `1.3.0` and reports `1.3.0-arcane6`; it includes the dashboard launcher fix, a sound-only endpoint for repeating call chimes, and `MODIFY_AUDIO_SETTINGS` for WebView microphone capture. The launcher was verified on device 0.72. Use `arcane_screen.open_pipup_app_settings` to open PiPup's own status and permission screen. PiPup restricts WebView microphone access to the configured HTTPS origin. During install/update, Arcane Screen grants microphone access and its Android audio/overlay permissions over ADB; on Android 13 and newer it also grants notification permission. PiPup notification channels remain controlled in Android Settings. When switching to an APK with a lower Android versionCode, Arcane Screen first tries Android's downgrade install option; if Android rejects it, the integration uninstalls and reinstalls PiPup, then reapplies permissions.

Each screen device includes a **PiPup health summary**, an **Installed PiPup version** sensor, and separate sensors for microphone, overlay, audio-settings, and notification access. Permission sensors show Granted, Not granted, Not required, Unknown, or Unavailable. They share one ADB check and refresh every five minutes.

Each screen also has a **PiPup memory** diagnostic sensor. Its value is PiPup's proportional set size (PSS) in MB; attributes include total and available device RAM, system-used percentage, and automatic trim status. It refreshes every five minutes. **Automatically trim PiPup memory when needed** asks Android to release app caches without restarting PiPup; the feature has a 30-minute cooldown and skips active calls. Android may reclaim some memory but does not guarantee that all memory is released. PiPup's current API has no cache-clear operation, and clearing a WebView cache would not reliably reclaim memory held by a running process.

Each screen device also has an **Apply PiPup permissions** button under diagnostic controls. Press it to reapply the Android permissions over ADB without restarting PiPup or Home Assistant. It can only grant permissions declared by the installed APK.

The **Reinstall PiPup APK** button downloads and checksum-verifies the integration's expected PiPup APK, installs it, reapplies permissions, and restarts PiPup. If Android requires replacing an APK signed by a different certificate, PiPup's local app data is reset.

### Screen calls

Set **HTTPS Home Assistant URL for voice broadcast and calls** on both the calling and called screens. This enables microphone capture for each screen's own HTTPS origin and makes that screen available for calls. Tap the phone button on the Main screen and choose one screen. Arcane Screen wakes it, then PiPup rings every five seconds until the call is answered or declined. Answer starts a live two-way audio call; either side can hang up. If the recipient declines, the caller hears a short decline tone. Calls require the screens to reach Home Assistant and each other on the local network; microphone access must have been granted by the Arcane PiPup install/update.

### Button rows and script data

On the Main screen options, choose buttons from any domain. Open **Edit script variables** to choose a configured script occurrence and paste its variables as YAML. You can also add another occurrence of the same script and place it as a main screen button, main chip, page button, or page entity. Each occurrence has independent variables, and its custom button or chip name is shown in the selector so you can tell them apart. Customize its name and icon from the matching button, chip, or page entity menu.

Paste the service-style `data:` block or just the variables. For example:

```yaml
data:
  option: "sweeping_and_mopping"
  segments: [4, 6, 5, 2, 1]
```

The values become the `option` and `segments` template variables in the Home Assistant script. Export/import includes each script occurrence and its independent variables.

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

For example, if `script.roborock_pro_clean` is one of your buttons and its sequence uses `{{ option }}` and `{{ segments }}`, enter:

```json
{
  "script.roborock_pro_clean": {
    "option": "off",
    "segments": [21, 16, 20, 18, 17, 22, 19]
  }
}
```

When tapped, Home Assistant receives a `script.turn_on` call with `variables: {"option": "off", "segments": [21, 16, 20, 18, 17, 22, 19]}`. The script can then use `{{ option }}` and `{{ segments }}` in its templates. Each script button can have a different object under its own entity ID; script buttons on pages use the same **Script data** mapping.

On a page, the **Buttons header** and **Entities header** fields set section headings. To customize individual rows, open **Customize page rows and headers**, choose the page section, and add/edit rows in order. Set each row's item count from 1 to 7 and optionally enter a heading, such as “Upstairs.”

For example, set row one to 7 items with no heading, then add row two with 2 items and the heading “Upstairs.” Save the layout when you're done.

## Previewing the configured screen

The Arcane Screen device in **Settings → Devices & services → Devices** has a **Visit** link to its dashboard page. Open it in a browser to preview the configured screen without using the physical display. It uses the Home Assistant address saved for that screen, so the browser needs to be able to reach that address.

This puts seven buttons on row one and labels the two buttons on row two “Upstairs”. Leave a row-size field empty to use seven items per row.

Locks and alarm panels are always view-only: a tap shows their state but can't unlock or disarm. Gates, garage doors and doors are view-only unless you turn on the option above.

## Actions

- `arcane_screen.banner`: slide a banner over the dashboard (message, optional title, icon, seconds, tone info/good/warn/alert). Tap it to close it sooner.
- `arcane_screen.notice`: a small pill under the clock that **stays** until it is cleared (id, text, icon, level info/good/warn/alert). Options: `tint` washes the glass amber (warn) or red (alert); `tap_clears` lets people tap it away; `banner_title` / `banner_message` slide a banner in too, but only when the notice is new, so an automation can re-send it as often as it likes. Notices survive a Home Assistant restart, and the screen's Dashboard sensor lists the ones showing in its `notices` attribute.
- `arcane_screen.clear_notice`: removes one notice by id, or all of them. Every clear (including a tap on the screen) fires an `arcane_screen_notice_cleared` event with the id.
- `arcane_screen.welcome`: full-screen "Welcome home, <name>" with a status line (optionally pulsing for a while, then a second line) and up to three cameras, the first one big. The cameras come from Home Assistant as small pictures a few times a second, so any camera entity works, and they can only be watched through the screen while the welcome screen is up. Closes after `seconds`, with a tap, or with `arcane_screen.close_welcome`; each close fires `arcane_screen_welcome_closed`.
- `arcane_screen.show` / `arcane_screen.dismiss` (optionally for some minutes).
- `arcane_screen.restart_pipup`: restarts PiPup and shows the dashboard again.
- `arcane_screen.open_pipup_notification_settings`: opens PiPup's Android notification settings on the screen using ADB, where you can set its notification category to Silent or turn off its sound.
- `arcane_screen.open_system_settings`: opens the Android Settings home screen on the selected screen using ADB.
- `arcane_screen.install_pipup`: installs the PiPup version this release was tested with.

Leave `screen` empty to act on every screen.

```yaml
action: arcane_screen.banner
data:
  title: Rain soon
  message: The washing is still out
  icon: rain
  tone: warn
  seconds: 20
```

Each screen also gets a **Dashboard** sensor: showing, hidden, in a call, reconnecting or offline.

## Ready-made blueprints

Click a button to add a blueprint to your Home Assistant, then create an automation from it and pick your own entities.

| | Blueprint | What it does |
|---|---|---|
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fwelcome_home.yaml) | **Welcome home** | Someone gets home: "Welcome home, Alex" with up to three cameras, closing when the garage (or any door you pick) shuts. |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fbin_night.yaml) | **Bin night** | The evening before collection: an amber "Bins out tonight" notice, red later if nobody taps it away, gone the next morning. Collection days from a calendar or fixed weekdays. |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fwashing_rain.yaml) | **Rain on the washing** | While your "washing is out" switch is on, checks the hourly forecast every 10 minutes and warns once when rain is likely. |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Farrived_home.yaml) | **Someone arrived home** | "Alex is home" when a chosen person gets home (ignores phones that just blinked off the Wi-Fi). |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fleft_open.yaml) | **Left open** | A door, gate, garage or window open for too long: a red notice until it is closed. |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fstarted_finished.yaml) | **Started and finished** | Irrigation zones, valves, the washing machine, the robot vacuum: a banner when it starts and when it finishes. |
| [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdeekay2153%2Farcane-screen%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Farcane_screen%2Fparcel_delivered.yaml) | **Parcel delivered** | A counter goes up (e.g. Mail and Packages): a banner, and a "2 parcels today" notice until midnight. |

## Who can control what

Read this before you put anything that opens or unlocks in the chips or big buttons.

- The screen's page talks to Home Assistant with a key that only that screen has. Home Assistant only accepts it from devices on your local network, and never through Home Assistant Cloud (remote UI).
- **But anyone on your network who wants the key can get it:** it is in the page address, and the screen's ADB and PiPup ports have no password. So treat every chip and big button as something **anyone on your Wi-Fi could press**: turning lights and switches on and off, running scripts and scenes, opening covers.
- That's why locks and alarms are always view-only, and gates, garage doors and doors are view-only unless you turn that option on. Don't put a script or switch that opens a door, gate or garage in the chips or buttons unless you're happy with that.
- If you run Home Assistant behind a reverse proxy, make sure it passes on the caller's real address, or Home Assistant may see every request as local.
- Your Home Assistant login and tokens are never on the screen.

## What it puts on the screen, and removing it

Setup installs exactly one app on the screen, **PiPup** (`nl.rogro82.pipup`), and gives it permission to draw over other apps. Nothing else on the screen is changed: the intercom's own apps and settings are left alone. On a Hikvision station, setup also switches ADB on. Home Assistant keeps its own ADB key in `.storage/arcane_screen_adbkey`.

To remove it:

1. Settings → Devices & services → Arcane Screen → ⋮ → **Delete**. The dashboard closes on the screen and the integration's saved notices are removed.
2. To take PiPup off the screen as well, from any computer with ADB:

   ```
   adb connect <screen-ip>:5555
   adb uninstall nl.rogro82.pipup
   ```

3. ADB stays on until you switch it off yourself.

## Things to know

- **ADB stays on.** It's needed for the nightly restart and for PiPup updates. Anyone on your network can reach it, so if that worries you, allow the ADB port (5555) only from your Home Assistant machine in your router or firewall.
- **PiPup's port (7979) has no login either:** anyone on your network could put a different page on the screen. The same firewall rule for port 7979 closes that.
- **Nightly restart.** On these 2 GB screens PiPup's memory grows by a few hundred MB a day. Above about 90% memory, a Hikvision station starts restarting its own software every few seconds, so this integration restarts PiPup every night by default.
- **Sound when PiPup restarts or receives a call.** Arcane Screen does not request a sound when it shows the dashboard or restarts PiPup. Incoming calls use PiPup's native chime and keep the call popup open while it repeats. Repeating uses PiPup's sound-only `POST /sound` API and requires the matching PiPup app build. Adjust the device's notification volume if the chime is too quiet; the Android **Service** notification channel setting controls app notifications and is separate from the popup chime. A PiPup restart force-stops the app, sends Android's quick-boot broadcast to start it again, and then shows the dashboard; the manual restart service and nightly restart use this same silent path. Android menu names vary. See [Android notification controls](https://support.google.com/android/answer/9079661) and [PiPup's sound option](https://github.com/mhoogenbosch/PiPup/blob/master/readme.md).
- **PiPup updates** come from this integration, one tested version at a time. PiPup's own update check is switched off, so nobody has to tap an install prompt on the screen.
- **The screen needs to reach Home Assistant** at the address you enter in setup (usually your local `http://<ip>:8123`). If Home Assistant itself serves HTTPS on port 8123 (for example with a DuckDNS certificate), `http://` gets no answer and `https://<ip>` fails the certificate check: use the name the certificate is for, and make sure the screen can resolve it at home. The page files (HTML and wallpapers) are public like any Home Assistant static file; the data line, the taps and the cameras only answer the screen's key from your local network.
- **Calls.** The dashboard can only step aside for a call if Home Assistant knows about the call: pick a call-state entity in the options (for Hikvision, for example, a call-state sensor from a community Hikvision intercom integration). Without one, use the exit button, or call `arcane_screen.dismiss` from your own automation.
- **Screen can't reach Home Assistant?** Some Android screens use a public DNS server or "Private DNS" and can't resolve local names. Use Home Assistant's IP address in setup, or set the screen's DNS to your router.
- **Fonts** load from Google Fonts (Inter); without internet the screen falls back to its system font.

## Credits

- [PiPup](https://github.com/mhoogenbosch/PiPup) by Martijn Hoogenbosch and contributors (MIT), a fork of the original PiPup by Rob Groenendijk. Arcane Screen pins the PiPup APK bundled with its `2026.12.0` release, based on upstream [v1.3.0](https://github.com/mhoogenbosch/PiPup/releases/tag/v1.3.0), which includes `MODIFY_AUDIO_SETTINGS` for intercom WebView microphone capture.
- Wallpapers are original artwork made for this project.
- Uses [adb-shell](https://github.com/JeffLIrion/adb_shell).

## Trying the page on a PC

```
python tools/demo.py
```

Then open `http://127.0.0.1:8798/arcane_screen_static/screen.html#feed=/feed&act=/act`. It uses sample data; taps are printed in the terminal.

## Tests

```
pip install pytest-homeassistant-custom-component
pytest tests -o asyncio_mode=auto
```

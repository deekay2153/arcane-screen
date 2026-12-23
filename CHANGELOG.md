# Changelog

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
  Each value is passed to Home Assistant under the `variables` field required by `script.turn_on`.

- A long press on a light button raises its brightness.

### Configure row sizes

In Main screen options, set **Button row sizes** to a JSON list such as `[5, 7]`. This puts five buttons on the first row and seven on the second. Remaining buttons are placed on rows of seven. Leave the field empty to use seven per row throughout.

On a page, **Button row sizes** and **Entity row sizes** use the same format. **Optional buttons header** and **Optional entities header** set the section headings. Leave those fields empty to use the default headings.

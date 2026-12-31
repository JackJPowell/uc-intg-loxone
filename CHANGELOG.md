# Loxone integration changelog

## 0.1.3

- Fix setup failing after submitting Miniserver connection details with the certificate verification option.

## 0.1.2

- Add setup logging

## 0.1.1

Initial release for Unfolded Circle Remote Two/3.

- Control supported Loxone lights, switches, blinds, gates, windows and pushbuttons.
- Adjust room temperature, audio playback and volume, sliders and numeric controls.
- View live sensor readings and device states on the Remote.
- Find individual lighting outputs and organize controls by their Loxone room names.
- Connect to a Miniserver locally or through Loxone Remote Connect, with support for two-step verification.
- Reconnect automatically after connection loss and remember authentication between restarts.

Setup requires entering the Miniserver connection details manually. See the [README](README.md)
for supported control types and limitations.

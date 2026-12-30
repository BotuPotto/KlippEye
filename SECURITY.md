# Security policy

## Reporting a problem

Please don't open a public issue for a security problem. Use GitHub's private reporting instead: **Security → Report a
vulnerability** on this repository. Describe what an attacker could do, the steps to reproduce it and the KlippEye release
(`klippeye version` on the Raspberry, or *Settings → Updates* in the dashboard). You will get an answer as soon as possible;
the fix comes in a new release and is mentioned in [CHANGELOG.md](CHANGELOG.md).

## Supported versions

Only the latest release receives security fixes. Update from the dashboard (*Settings → Updates → Update KlippEye*) or with
`klippeye update` on the Raspberry.

## How KlippEye is meant to be used

- KlippEye runs on your home network. Never open its ports (80, 443, 8085 and 8443) to the internet on your router. To reach the
  printer from outside, use a VPN such as ZeroTier, Tailscale or WireGuard ([guide, chapter 8](docs/GUIDE.md#8-using-it-away-from-home)).
- Turn on the optional password (*Settings → Access*, or `klippeye password`) when other people or devices share your network.
  The password protects KlippEye only: Moonraker (port 7125) has its own `[authorization]` settings.
- Moonraker's own port 7125 trusts the whole home network by default and runs a command sent with a `GET`, even from a
  web page opened at home. So does the other page on port 80 (81 after `klippeye web main`): it passes `/printer/` on to
  Moonraker. To close both, leave only `127.0.0.1` in `trusted_clients` under `[authorization]` in `moonraker.conf`.
  KlippEye asks Moonraker from there; the other page then asks for a Moonraker login, and a slicer that sends files to port
  7125 needs Moonraker's API key.
- What the AI monitor sends to the online service you configured depends on who watches the print. With *The online AI*, a
  picture at every look (one a minute unless you change it) for the whole print. With *The Raspberry*, only the pictures it
  is in doubt about and the second looks, and none with *Ask the online AI when in doubt* off. Past 5 mm the question also
  says how high the print is. With no AI service set up nothing is sent. Notifications by Telegram, Discord, Pushover and
  e-mail, if you set them up, carry a picture from the camera either way. Everything that goes out is listed in the
  [guide, chapter 10](docs/GUIDE.md#what-leaves-the-raspberry).
- With the password on, a guest can only look: the camera address of the snapshot test, repeated or typed query keys and
  the printer's configuration file (`configfile` alone or its `config` text) through `/printer/objects/` are refused for
  guests. Request bodies over 8 MB are refused (uploads excepted) and no more than four camera views are served at once, so
  one page cannot tie up the service.
- Known limit: the web server (waitress) keeps its default body limit of 1 GiB, so a very large body may be written to a
  temporary file before KlippEye answers 413. Lowering the limit would also cap the G-code files uploaded through port 8085,
  so it is left as it is. Keep KlippEye on a trusted network and behind the password.
- Known limit: another page can show the dashboard inside a frame (people do that with a web page card of Home
  Assistant). Without a password, a hostile page opened at home could lay it under its own buttons and get you to press
  them. With the password on it cannot: the login cookie is `SameSite=Strict` and the sign-in page refuses to be framed.
- Keys and passwords are kept in `~/printer_data/klippeye`, readable only by the user that runs the service. The password is
  stored only as a hash.

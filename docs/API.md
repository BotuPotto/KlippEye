# KlippEye service API

The KlippEye service (`backend/klippeye_backend.py`, with the routes of the monitor, the camera and the updates in `backend/routes_*.py`) serves the dashboard and answers on the same address
(usually `http://<raspberry>:8085`). This page lists what it answers, for scripts, home automation and other tools.
Everything is JSON unless said otherwise. Moonraker's own API is reached through the same address (see *Moonraker*
below).

## Access

* **No password** (the default): every request is answered, from the home network.
* **With a password** (Settings → Access): log in once with `POST /api/auth/login {"password": "..."}`; the answer sets
  the `klippeye_session` cookie (6 months), to send with every request. Without it: `401` with the header
  `X-KlippEye-Login: 1`.
* **Guests** (since 1.82): a token from the guest password only reads (printer, camera, G-code files, history); other
  requests answer `403 {"error": "guest"}`. Since 1.198.11 a guest's query string is read strictly: a repeated key, a key
  with `:` (`root:str=`), `configfile` alone or with `config` in `/printer/objects/*` (named fields are allowed) and `url` in `/api/camera/snapshot` are refused
  (since 1.201.11 nobody sends `url` by `GET`: `POST /api/camera/snapshot {"url": …}`).
* **Size**: a request body over 8 MB answers `413 {"error": "too_large"}` before the route reads it (1.198.11). Only the
  uploads are exempt: `/server/files/upload`, `/api/files` and the personal-layer import. The web server itself keeps its
  1 GiB default, so a huge body may reach a temporary file first (see SECURITY.md).
* **Network checks** (on by default): the service answers only when called by an IP address, the Raspberry's name or a
  home-network name (`.local`, `.lan`…), and refuses commands (POST, DELETE…) and the WebSocket coming from pages of
  other sites (`Origin` header). Scripts that send no `Origin` header are not affected. `klippeye access host-add NAME` allows
  another name. The `Sec-Fetch-Site` header is checked too, but browsers send it only over HTTPS.
* **Commands need a POST** (1.201.11): over plain http a browser does not say which page a `GET` comes from. Under
  `/printer/` a `GET` or `HEAD` answers only for `info`, `objects/list`, `objects/query`, `gcode/help` and
  `query_endstops/status`; any other answers `405`. An address with a `.` or `..` part answers `404`.
* Refusals have the form `{"ok": false, "error": "<code>", "message": "<words>"}`.

| Method | Path | What |
|---|---|---|
| GET | `/api/auth/status` | `{enabled, logged_in, role, guest_enabled, min_length}`; an admin also gets `network_checks` and `allowed_hosts` (1.198.11) |
| POST | `/api/auth/login` | `{password}` → sets the cookie; `role` is `admin` or `guest` |
| POST | `/api/auth/logout` | this device goes out |
| POST | `/api/auth/logout_all` | every other device goes out |
| POST | `/api/auth/password` | `{current?, new}` turns the password on or changes it |
| POST | `/api/auth/disable` | `{current}` removes the password |
| POST | `/api/auth/guest` | `{current, new}` sets or changes the guest password |
| POST | `/api/auth/guest/remove` | `{current}` removes it |

## The service

| Method | Path | What |
|---|---|---|
| GET | `/api/version` | `{release, server, frontend, git, python, data_dir, started, uptime, repair…}` |
| GET | `/api/diagnose` | the diagnostic report (text, no secrets) |
| GET/POST | `/api/update/channel` | the update channel (`stable` or `dev`) |
| GET | `/api/app/version`, `/app/KlippEye.apk` | the Android app the service can give |
| GET | `/api/logos`, `/logos/<name>` | the printer logos |

## Printer

| Method | Path | What |
|---|---|---|
| GET | `/api/status`, `/api/printer` | a summary of the printer's state (temperatures, print, position). `?with=a,b` adds objects to the one read: `phase_correction`, `idle_timeout`, `manual_probe`, `bed_screws`, and by name the heaters, temperature sensors and motor drivers such as `tmc2209 stepper_z` (at most 40) |
| POST | `/api/gcode` | `{script: "G28"}` → Moonraker's `/printer/gcode/script`. A refused command answers with its status and `{error: "Klipper's words"}`. `502` `{error: "Moonraker did not answer in time"}` means the command was sent and may still be running: do not send it again, look at the printer's state |
| GET | `/api/macros/list` | the macros with their parameters and defaults |
| GET | `/api/printer-macros` | the macros KlippEye made (park, wipe, load, unload, lights, pause at a layer) |
| GET | `/api/printer-macros/template?kind=` | the macro proposed for a function (`park`, `wipe`, `load`, `unload`, `light_on`, `light_off`, `layer_pause`) |
| POST | `/api/printer-macros/macro` | `{name, text}` creates, replaces (`text: null` removes) one |
| POST | `/api/printer-macros/wraps` | `{names}` macros that announce a filament change |
| GET | `/api/printers/self` | this printer as another KlippEye shows it: name, logo, state, progress, temperatures |
| GET | `/api/printers/peek?host=` | another printer of the home network, through this service |
| GET | `/api/shaper/files` | the input shaper measurements in `/tmp` (since 1.80) |
| GET | `/api/shaper/data?name=` | one measurement: frequencies, vibrations, each shaper's response and vibrations left |
| GET | `/api/tune/motors` | TMC Autotune: `installed`, and in `motors` the plugin's database (`id`, `resistance`, `inductance`, `torque`, `current`, `steps`) (since 1.204.0) |
| GET | `/api/tune/results?kind=` | the tuning tools' results read from the console and kept: `results` (`shaper`, `belts`, `vibrations`), `pngs` and `folder` of Shake&Tune's graphs (since 1.181.0). `?kind=probe` (since 1.205.0): the scanning probe's precision tests only, each with `method` (`touch` or `probe`), `range` (mm), `samples` and `time` |

## Prints

| Method | Path | What |
|---|---|---|
| GET/POST | `/api/schedule` | prints that start at a chosen time: `{entries, now}`; POST `{filename, at}` adds one |
| DELETE | `/api/schedule/<id>` | removes one |
| GET | `/api/print/snapshot` | one picture from the camera (JPEG); a stream address answers `502` |

## Config files

| Method | Path | What |
|---|---|---|
| GET | `/api/config/versions?path=` | earlier versions of a config file, newest first (1.81) |
| POST | `/api/config/versions` | `{path, content}` keeps one (the editor does it before each save) |
| GET | `/api/config/versions/<id>?path=` | `{content}` of one version |
| GET | `/api/logs/list`, `/api/logs/content?file=`, `/api/logs/download?file=` | the log files of the printer |

## AI monitor

| Method | Path | What |
|---|---|---|
| GET | `/api/print/detector/status` | is it watching, the last checks. `stats.watch` is null when the Raspberry was chosen; with the online AI it is `online`, or `reserve` while no service can answer and the Raspberry watches (`stats.watch_back` is the time a service is asked again). `stats.look` is the last look of the online AI: `at`, `count`, `service`, `model`, `failing` (0-100), `minimum`, `action`, `summary`, or `error`. `?with=last_analysis` adds the last AI analysis under `last`, so one call is enough |
| GET | `/api/print/last_analysis` | the last AI analysis. `look` is 1 for an alarm of the online AI that watches, told and not acted on, and 2 once its second look confirmed it or not. `min_confidence` is the confidence that was asked |
| POST | `/api/print/last_analysis/answer` | `{answer: "right" \| "false" \| "ignore"}` |
| GET | `/api/print/alerts/history` | the last alerts, newest first |
| GET | `/api/print/alerts/image/<name>` | the picture of an alert |
| POST | `/api/print/alerts/<id>/label` | `{label: "false" \| "right" \| null}`; for the alarm that is still open it is also its answer |
| GET | `/api/print/alerts/precision` | how right the alarms were |
| POST | `/api/logs/analyze` | ask the AI about a log (uses the AI service) |
| GET/POST | `/api/backend/config`, POST `/api/backend/config/reset` | the monitor's thresholds |
| GET/POST | `/api/ai/config` | the AI services (keys are never returned). `free_looks` of a service is how many questions a day its free plan allows (0: not known), `monitor.alarm_from` the confidence used when the person set none |
| GET | `/api/ai/models?provider=` | the models of a service; `monitor_only` marks one that only the monitor can use |
| GET/POST/DELETE | `/api/recordings…` | the pictures kept of the prints, their labels and the measurement of the monitor |
| GET/POST | `/api/camera/…` | camera calibration, overlay, snapshot, check (used by Settings → Camera) |

## Notifications

| Method | Path | What |
|---|---|---|
| GET | `/api/notifications/channels` | where the notifications go (ntfy, the other services, Firebase) |
| POST | `/api/notifications/ntfy` | `{enabled, new_topic, server, token, click}`; only the keys sent change |
| POST | `/api/notifications/service/<name>` | `{field: value}` or `{remove: true}`; `<name>` is `telegram`, `discord`, `email`, `pushover` or `gotify`; secrets come back as `"set"` |
| GET | `/api/notifications/app` | the topics the app listens to |
| POST | `/api/notifications/test` | sends a test through every channel |

## Home Assistant / MQTT (1.100)

| Method | Path | What |
|---|---|---|
| GET | `/api/mqtt` | the settings (never the password: `has_password`), `default_base_topic`, `running` (connected, error, lights) |
| POST | `/api/mqtt` | `{enabled, host, port, tls, username, password, password_clear, base_topic, discovery, discovery_prefix, commands, allow_cancel}`; an empty password keeps the saved one |
| POST | `/api/mqtt/test` | `{host, port, tls, username, password}` → `{ok, error}`: connects once to the broker |

On the broker (`<base>` is `klippeye/<host name>` unless set): `<base>/availability` (`online` / `offline`), `<base>/state`
(everything in one JSON), `<base>/status/<name>` (state, progress, elapsed, remaining, eta, file, layer, total_layers,
nozzle, nozzle_target, bed, bed_target, ai, ai_alarm, ai_summary), `<base>/light/<id>/state`; commands on
`<base>/command` (`pause`, `resume`, `cancel` when allowed) and `<base>/light/<id>/set` (`ON` / `OFF`). Every value is
retained; a value not known now is `None`. The stored copy of a command sent as retained, which the broker sends again
at each connection, is ignored; a client already connected gets it once, as an ordinary command.

## Moonraker

`/printer/…`, `/server/…`, `/machine/…` and `/webcam/…` on the KlippEye address are passed to Moonraker and to the
camera, with the same access rules as above. Moonraker's own documentation describes them:
<https://moonraker.readthedocs.io/en/latest/external_api/introduction/>. For example:

```sh
# the state of the print and the temperatures
curl "http://printer.local:8085/printer/objects/query?print_stats&extruder&heater_bed"
# a command
curl -X POST -H "Content-Type: application/json" -d '{"script": "G28"}' http://printer.local:8085/api/gcode
# with a password: log in once, keep the cookie
curl -c ke.txt -H "Content-Type: application/json" -d '{"password": "..."}' http://printer.local:8085/api/auth/login
curl -b ke.txt http://printer.local:8085/api/status
```

The routes not listed here are used by the dashboard itself and may change between releases.

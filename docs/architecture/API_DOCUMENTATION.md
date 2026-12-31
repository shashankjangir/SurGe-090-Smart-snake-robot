# Receiver commands and web interfaces

This is the interface I use for the maintained Gen 2.1/Gen 3 host system. It is not the binary protocol of the earlier onboard robot firmware.

## USB and radio transport

USB uses 115200 baud with newline-delimited text. The host interface sets DTR and RTS false before opening the port. Wireless commands go through the transmitter on ESP-NOW channel 1. The receiver accepts known commands in plain text; there is no authenticated command channel.

The implementation is [hardware.py](../../generations/gen3-experimental-3d/backend/surge_control/hardware.py). Neither importing it nor starting the web server opens a serial port.

| Command | Meaning and response |
| --- | --- |
| HELLO | Identification reply SURGE,2.1 |
| RUN | Arms target acceptance; OK,RUN or OK,RUN,ALREADY_ARMED |
| STOP | Disarms and requests torque-off on all twelve motors; OK,STOP only when confirmed |
| P,id:position:speed,... | Validates the whole target frame, clamps position to 796–3300 (±110°) and writes the servos |
| T | Motor feedback as T,id:load:velocity:position,... |
| D | Stopped-only diagnostic registers, torque, voltage, temperature and status |
| MAINT,UNLOCK,CONFIRM | Opens the stopped EEPROM maintenance window for 15 seconds |
| I,new_id | One-servo ID programming, allowed only after maintenance unlock; relocks afterward |
| OTA | Local USB maintenance entry on the receiving board itself |

Omitting speed in P uses the receiver default 2400. The protocol permits speeds 1–3400; Gen 3 validates its own 1–3000 command envelope and the current map saves 3000. Those are three different settings.

The table describes the current receiver source. The [handoff](../GEN3_HANDOFF.md) records the last flashed pair and the outstanding reflash for the widened joint limits. Verify the installed build before relying on its position range.

Unarmed position frames are ignored. Duplicate IDs, invalid targets or servo faults stop the receiver. Missing acknowledgements are checked against fresh register read-back where supported; failed or mismatched reads do not count as success.

STOP can return ERR,STOP,TORQUE_OFF_UNCONFIRMED. A software acknowledgement does not certify that the unsupported body cannot fall. The receiver's 750 ms target watchdog disables torque and emits STOP,WATCHDOG if armed targets stop arriving.

## Diagnostics and missing data

T includes only motors with valid feedback. The host represents missing readings as invalid; it does not fill them with 2048. D reports id:register8:torque:voltage_raw:temperature_raw:status entries. It rejects an armed request and does not unlock or write EEPROM.

Optional sensor lines start with T: rather than T,. They are separate from motor feedback. A sensor packet is not automatically a trusted robot pose.

## Web interfaces

The Flask routes are defined in [web_app.py](../../generations/gen3-experimental-3d/backend/web_dashboard/web_app.py). The separate Gen 2.1 website defines its own `/api/connect`, `/api/start`, `/api/stop`, `/api/controller`, `/api/params`, `/api/set_path`, `/api/status` and `/api/report` in [its web_app.py](../../legacy/gen2-st3215/backend/web_dashboard/web_app.py).

| Route family | Purpose |
| --- | --- |
| /api/gen3/status | Current Gen 3 job, state and feedback |
| /api/gen3/stop | Public Stop |
| /api/gen3/ports | Serial-port discovery |
| /api/gen3/ | Calibration, commissioning, finite trials, runs and firmware operations |
| /api/gen3/controller | Controller input |
| /api/localization | Explicitly verified external pose input |
| /api/system_stats | Host stats and sampled diagnostic battery estimate |

The route families above describe source organisation, not interchangeable request payloads. Read the matching route function and tests before writing an API client. The maintained API uses no login. Keep the request IDs, active run IDs, and confirmation steps used by the browser. Public Stop remains available.

See [software](../SOFTWARE.md) for runtime ownership and [OTA](../operations/FIRMWARE_OTA.md) for update commands.

The maintained browser's saved-record calls are in [gen3-records.js](../../generations/gen3-experimental-3d/backend/web_dashboard/static/data/gen3-records.js). Server persistence is in [surge_control/data/](../../generations/gen3-experimental-3d/backend/surge_control/data/), with validation and locking retained in `Gen3Control`. Shared gait amplitudes are capped at 90° and shared bias at ±90°. Per-joint travel follows the saved map, currently ±110°.

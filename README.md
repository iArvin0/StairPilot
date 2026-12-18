# Stair Master Pilot

Windows desktop controller for Stair Master 3D in Telegram Desktop. This repository preserves **Landing 3.5.8**, the build used in a recorded 1,076-point round. Scores vary with the game, window geometry and frame timing.

[راهنمای فارسی](README.fa.md)

## Quick start

1. Install 64-bit Python 3.12 or 3.13 on Windows. Enable the Python launcher or add Python to PATH.
2. Extract the whole ZIP to a writable folder. Run **Setup.cmd** once with internet access. It creates a local virtual environment and installs the pinned packages.
3. Open Stair Master 3D in Telegram Desktop. Keep the default portrait size and the game fully visible.
4. Run **Start.cmd**. Click **PLAY** in the game, keep the game focused, then press **F8** before the first jump.

| Key | Action |
| --- | --- |
| F8 | Start or stop steering |
| Esc | Exit and release the mouse |

The pilot holds the left mouse button and moves the system cursor. Avoid using the mouse during play. Stop before switching apps. Only use automation where the game rules permit it.

## How it works

MSS captures the game area. OpenCV detects the ball, landing discs and spikes in a 602 × 1068 reference frame. The pilot tracks movement and steers with Windows mouse input. It does not require Telegram credentials or submit scores directly.

## Troubleshooting

- **Focus Mini App** — the active window must be titled `Mini App: Game`. A different Telegram client or a localized title may prevent detection.
- **Start screen not recognized** — return to PLAY and wait for the ball and stairs before pressing F8.
- **Window size warning** — restore the default portrait shape. The controller requires a width of at least 300 pixels and a width/height ratio close to 0.564.
- **Missed landings** — fast moving stairs, palette transitions, overlays and clipped edge markers can affect tracking.

## Local diagnostics

After play, the application keeps up to three rounds of logs and ZIP files beside the script. These can contain cropped screen images, scores, cursor positions and timing. Keep them private. The supplied .gitignore excludes them. Do not upload the entire working directory after running the pilot.

## Offline checks

After setup, run the following from the project folder. The tests use synthetic frames and temporary files without steering the mouse.

```powershell
.\.venv\Scripts\python.exe -B -m unittest -v
```

This is an independent project, unaffiliated with Telegram or GAMEE.

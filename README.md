# Vocal Mixer

A native desktop app (Windows, macOS, Linux) for singers: drop in a song or paste a
YouTube link, and it splits the track into **Vocals, Drums, Bass and Other** with
[Demucs](https://github.com/facebookresearch/demucs) (`htdemucs`). You then mix
them live on studio-style faders, either as Vocals + Instrumental or as all
four stems. There's no browser, no web server, and no
export step: just load, split, and sing.

![icon](assets/icon.png)

## Features

- **Drop or paste:** drag `.mp3 .wav .m4a .flac .ogg` files anywhere on the
  window, use **Open File**, or paste any `yt-dlp`-supported link and press
  **Split**. You can also drag a link from your browser.
- **Background processing:** downloading and splitting run off the UI thread,
  with live status (`Downloading…` → `Splitting vocals…` → `Ready`), a progress
  bar and a **Cancel** button.
- **Instant replays:** separated stems are cached (keyed by file hash or by
  video id), so a song you've split before loads in about a second. The
  **Recent** list switches between cached songs, and **Clear Cache** frees
  the disk space.
- **Real-time mixer with two views:** switch between **Simple** and
  **4 Stems** at any time without re-splitting or interrupting playback.
  - **Simple** shows Vocals, Instrumental (drums + bass + other together)
    and Master.
  - **4 Stems** shows Vocals, Drums, Bass, Other and Master.

  Each strip has a 0–150% fader with a % / dB readout (double-click resets it
  to 100%), a slim level meter with peak hold, and a mute button.
- **Key / Transpose:** shift the song from −6 to +6 semitones without changing
  the tempo (Spotify's [pedalboard](https://github.com/spotify/pedalboard)).
  The new key starts playing in about a second, and keys you've already used
  switch instantly. Use the − / + buttons, `[` `]` or `↓` `↑`, and click the
  readout to go back to the original key. Loading a new song resets the key to 0.
- **Presets:** `Original`, `Minus` (no vocals) and `Vocals only`. They work in both views.
- **Transport:** Play/Pause, Stop, −5s / +5s, and a clickable, draggable
  waveform with elapsed and total time.
- **Export Mix:** the button at the bottom right of the transport bar saves
  exactly what you hear (view, faders, mutes, master and key) as an
  **MP3 (320 kbps)** or a **WAV (16-bit, 44.1 kHz)** file. The name is filled in
  for you (`<song>_mix`, or `<song>_minus` when the vocals are off), and the app
  remembers your last folder. Export runs in the background and works offline,
  so playback keeps going. When it finishes, **Show in Folder** opens the file's location.
- **Shortcuts:** `Space` plays or pauses, `M` mutes the vocals, `←`/`→` jump
  5 s, `[`/`]` or `↓`/`↑` change the key, and `Ctrl/Cmd+O` opens a file. Press `Esc` to leave the link box.
- **Languages:** English (default) and Armenian (Հայերեն). Switch from the
  language button in the top bar. The app remembers your choice and ships
  its own Armenian font (Noto Sans Armenian, SIL OFL), so the text looks
  the same on every system.
- **Update banner:** on startup the app checks GitHub Releases in the
  background and shows a small banner when a newer version is out.

## Download & install

Get the latest version from the
**[Releases page](https://github.com/davitMartirosyan/Mixer/releases/latest)**.
You don't need Python, FFmpeg or anything else. Pick the file for your computer:

| Your computer | File to download |
| --- | --- |
| Windows 10/11 (64-bit) | `VocalMixer-<version>-windows-x64-setup.exe` |
| Mac with Apple Silicon (M1 or newer) | `VocalMixer-<version>-macos-arm64.dmg` |
| Linux (64-bit) | `VocalMixer-<version>-linux-x86_64.AppImage` |

**Windows**
1. Run **VocalMixer-…-setup.exe**.
2. If SmartScreen says "Windows protected your PC", click **More info →
   Run anyway**. This appears because the app isn't code-signed.
3. Follow the installer. You can choose the install folder and whether to add
   a desktop shortcut. No administrator rights are needed.
4. Start **Vocal Mixer** from the Start menu. To remove it, go to
   **Settings → Apps → Installed apps → Vocal Mixer → Uninstall**.

**macOS**
1. Open the **.dmg** and drag **Vocal Mixer** onto the **Applications**
   folder shown next to it.
2. The first time, open Applications, **right-click Vocal Mixer → Open →
   Open**. The app isn't notarized by Apple. If macOS says the app "is
   damaged", run this in Terminal:
   `xattr -cr "/Applications/Vocal Mixer.app"`
3. To uninstall, drag the app to the Trash.

**Linux**
```bash
chmod +x VocalMixer-*-linux-x86_64.AppImage
./VocalMixer-*-linux-x86_64.AppImage
```
Most file managers also let you double-click the file once it's executable
(Properties → Permissions → "Allow executing").

The first song you split downloads the AI model (about 80 MB) once. After
that, splitting works offline.

**Updating:** when a new version is out, a banner with an **Update Available**
button appears at the top of the app. Click it, download the new installer and
run it. On Windows it updates the existing install, and on macOS you drag the
new app over the old one. Your cached songs are kept.

## How it works

| Module | Role |
| --- | --- |
| `main.py` | Entry point (`multiprocessing.freeze_support()` so frozen builds can spawn the separation process). |
| `config.py` | `APP_VERSION`, `GITHUB_REPO`, audio constants, OS-standard cache folder. |
| `audio_engine.py` | `sounddevice.OutputStream` callback mixes the four stems (`vocals·gV + (drums·gD + bass·gB + other·gO)·gInst`) × master and applies a soft clipper. Gains ramp across each ~10 ms block, so faders, mutes and presets respond instantly without clicks. The callback also computes RMS and peak levels for the meters. |
| `splitter.py` | `SplitJob` (`QThread`): runs yt-dlp → Demucs (4 stems) → cache → loads the stems. Demucs runs in a child process, so **Cancel** stops it at once. It picks CUDA → MPS (Apple Silicon) → CPU and falls back to CPU if the GPU fails. |
| `transpose.py` | Pitch shifting on a background thread. It shifts a window around the playhead first, then the whole song, and swaps buffers in the engine without moving the playhead. Keeps an LRU cache of shifted pairs per key. |
| `exporter.py` | Offline render on a `QThread`: the current gains × stems (pitch-shifted when the key isn't 0, reusing the transpose cache when it can) → the same soft clipper as playback plus a peak ceiling → 16-bit WAV, or MP3 through the bundled ffmpeg (`libmp3lame -b:a 320k`). It writes to a temp file first, so a failed export never leaves a partial file. |
| `i18n.py` | English and Armenian UI strings; `tr("key")` picks the current language. |
| `updater.py` | Asynchronous GitHub "latest release" check; fails silently. |
| `ui/mixer_window.py` | Main window, drag & drop, shortcuts, job wiring, 60 FPS meter timer. |
| `ui/export_dialog.py` | The dark Export Mix dialog (name, folder, format, summary). |
| `ui/widgets.py` | Dark QSS theme, custom-painted VU meters, faders, channel strips and waveform. |

FFmpeg comes from `imageio-ffmpeg` (`imageio_ffmpeg.get_ffmpeg_exe()`), so nobody
has to install it. If that copy can't be found, the app uses a system `ffmpeg`.

Cache locations:

- **Windows:** `%LOCALAPPDATA%\VocalMixer\Cache`
- **macOS:** `~/Library/Caches/VocalMixer`
- **Linux:** `~/.cache/vocalmixer`

The first split downloads the `htdemucs` model weights (~80 MB) into the PyTorch
hub cache. After that, splitting works offline.

## Run from source

You need Python 3.11.

```bash
# macOS / Linux
./run.sh            # creates .venv, installs requirements, launches the app

# Windows
run.bat
```

Or set it up by hand:

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py [optional-file-or-url]
```

**Linux:** install PortAudio once with `sudo apt install libportaudio2`. Built
releases already include it.

**NVIDIA GPU (Windows/Linux):** for much faster splitting, install a CUDA build of
PyTorch before the requirements, e.g.
`pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124`.
Apple Silicon Macs use the GPU (MPS) automatically.

## Build standalone apps

```bash
pip install -r requirements.txt pyinstaller pillow
pyinstaller --noconfirm build.spec
```

The output is `dist/VocalMixer/` (Windows/Linux) or `dist/VocalMixer.app` (macOS).
To wrap it in an installer, run `iscc /DAppVersion=1.0.2 installer\windows.iss`
([Inno Setup 6](https://jrsoftware.org/isinfo.php)) on Windows,
`installer/build_dmg.sh 1.0.2 release` on macOS, or
`installer/build_appimage.sh 1.0.2 release` on Linux.
The build bundles Python, Qt, PyTorch/Demucs, yt-dlp, FFmpeg and PortAudio, so
end users don't need to install anything.

### Automated releases (GitHub Actions)

`.github/workflows/release.yml` builds Windows, macOS (Apple Silicon) and
Linux packages on `windows-latest`, `macos-latest` and `ubuntu-latest`.

1. `GITHUB_REPO` in `config.py` points to this repository, so the in-app
   update checker reads its Releases. The repository must be **public** so
   users can download releases and the checker can see them.
2. Push a version tag:
   ```bash
   git tag v1.0.0 && git push origin v1.0.0
   ```
3. The workflow stamps the tag's version into `APP_VERSION`, builds all three
   packages and attaches them to a GitHub Release. You can also start it by
   hand from the **Actions** tab (`workflow_dispatch`). Leave the tag empty to
   only produce downloadable artifacts.

The CI builds use the CPU build of PyTorch on Windows and Linux, because CUDA
builds are over GitHub's 2 GB release-asset limit. For GPU speed on NVIDIA,
build locally with a CUDA PyTorch installed.

Each release contains a Windows setup.exe (Inno Setup), a macOS .dmg and a Linux
AppImage. Before packaging, CI runs a real split, a pitch shift and a WAV + MP3 export inside each packaged app
(`--self-test`).

## Troubleshooting

- **"Could not open audio output":** check that an output device is
  connected and not held exclusively by another app. The engine tries
  44.1 kHz first, then the device's native rate.
- **Splitting is slow:** on CPU, expect roughly 0.5–2× the song's length,
  depending on the machine. A GPU is many times faster.
- **A link fails:** yt-dlp has to keep up with the sites. Update it with
  `pip install -U yt-dlp`, or download a new release of the app.

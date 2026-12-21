"""UI translations (English default, Armenian). Use tr("key", **fields)."""
from __future__ import annotations

LANGUAGES = {"en": "English", "hy": "Հայերեն"}
DEFAULT_LANGUAGE = "en"

_current = DEFAULT_LANGUAGE

STRINGS: dict[str, dict[str, str]] = {
    # top bar
    "url_placeholder": {"en": "Paste a YouTube or song link, or drop a file anywhere…",
                        "hy": "Տեղադրեք YouTube-ի կամ երգի հղումը, կամ քաշեք ֆայլը պատուհանի մեջ…"},
    "open_file": {"en": "Open File", "hy": "Բացել ֆայլ"},
    "open_file_tip": {"en": "Open an audio file  (Ctrl/⌘ O)", "hy": "Բացել աուդիո ֆայլ  (Ctrl/⌘ O)"},
    "split": {"en": "Split", "hy": "Բաժանել"},
    "split_tip": {"en": "Download, split into stems and load", "hy": "Ներբեռնել, բաժանել շերտերի և բեռնել"},
    "recent": {"en": "Recent", "hy": "Վերջինները"},
    "no_songs": {"en": "No songs yet", "hy": "Դեռ երգեր չկան"},
    "clear_cache_menu": {"en": "Clear cache…", "hy": "Մաքրել քեշը…"},
    "language": {"en": "Language", "hy": "Լեզու"},
    # status
    "no_song": {"en": "No song loaded", "hy": "Երգ բեռնված չէ"},
    "hint_start": {"en": "Drop an audio file onto the window, or paste a link above.",
                   "hy": "Քաշեք աուդիո ֆայլը պատուհանի մեջ կամ տեղադրեք հղումը վերևում։"},
    "cancel": {"en": "Cancel", "hy": "Չեղարկել"},
    "ready": {"en": "Ready", "hy": "Պատրաստ է"},
    "preparing": {"en": "Preparing…", "hy": "Նախապատրաստում…"},
    "cancelling": {"en": "Cancelling…", "hy": "Չեղարկվում է…"},
    "cancelled": {"en": "Cancelled.", "hy": "Չեղարկված է։"},
    "cache_cleared": {"en": "Cache cleared.", "hy": "Քեշը մաքրված է։"},
    "busy": {"en": "Still working on the previous song. Cancel it first.",
             "hy": "Նախորդ երգը դեռ մշակվում է։ Նախ չեղարկեք այն։"},
    "audio_unavailable": {"en": "Audio output unavailable", "hy": "Աուդիո ելքը հասանելի չէ"},
    "audio_open_failed": {"en": "Could not open audio output: {err}", "hy": "Չհաջողվեց բացել աուդիո ելքը՝ {err}"},
    # pipeline
    "checking_cache": {"en": "Checking cache…", "hy": "Քեշի ստուգում…"},
    "looking_up": {"en": "Looking up link…", "hy": "Հղման ստուգում…"},
    "downloading": {"en": "Downloading…", "hy": "Ներբեռնում…"},
    "splitting": {"en": "Splitting stems…", "hy": "Շերտերի բաժանում…"},
    "splitting_on": {"en": "Splitting stems ({device})…", "hy": "Շերտերի բաժանում ({device})…"},
    "loading_model": {"en": "Loading AI model ({device})…", "hy": "AI մոդելի բեռնում ({device})…"},
    "decoding": {"en": "Decoding audio…", "hy": "Աուդիոյի վերծանում…"},
    "saving_stems": {"en": "Saving stems…", "hy": "Շերտերի պահպանում…"},
    "loading_stems": {"en": "Loading stems…", "hy": "Շերտերի բեռնում…"},
    "file_not_found": {"en": "File not found: {path}", "hy": "Ֆայլը չի գտնվել՝ {path}"},
    "not_in_cache": {"en": "That song is no longer in the cache.", "hy": "Այդ երգն այլևս քեշում չէ։"},
    "no_playable": {"en": "No playable item found at that link.", "hy": "Այդ հղումով նվագելի բան չի գտնվել։"},
    "no_audio_file": {"en": "Download finished but no audio file was produced.",
                      "hy": "Ներբեռնումն ավարտվեց, բայց աուդիո ֆայլ չստացվեց։"},
    "sep_failed": {"en": "Separation failed: {err}", "hy": "Բաժանումը ձախողվեց՝ {err}"},
    "sep_exited": {"en": "Separation process exited unexpectedly (code {code}).",
                   "hy": "Բաժանման գործընթացն անսպասելիորեն ավարտվեց (կոդ {code})։"},
    # mixer
    "mixer": {"en": "Mixer", "hy": "Միքսեր"},
    "simple": {"en": "Simple", "hy": "Պարզ"},
    "four_stems": {"en": "4 Stems", "hy": "4 շերտ"},
    "vocals": {"en": "Vocals", "hy": "Վոկալ"},
    "instrumental": {"en": "Instrumental", "hy": "Գործիքային"},
    "drums": {"en": "Drums", "hy": "Թմբուկ"},
    "bass": {"en": "Bass", "hy": "Բաս"},
    "other": {"en": "Other", "hy": "Այլ"},
    "master": {"en": "Master", "hy": "Մաստեր"},
    "mute": {"en": "Mute", "hy": "Անջատել ձայնը"},
    "unmute": {"en": "Unmute", "hy": "Միացնել ձայնը"},
    "fader_tip": {"en": "Drag, scroll, or double-click to reset to 100 %",
                  "hy": "Քաշեք, պտտեք անիվը կամ կրկնակի սեղմեք՝ 100 % վերադարձնելու համար"},
    # key
    "key_title": {"en": "Key / Transpose", "hy": "Տոնայնություն"},
    "semitone_unit": {"en": "st", "hy": "կտ"},
    "key_down_tip": {"en": "Down one semitone  ( [  or  ↓ )", "hy": "Մեկ կիսատոն ցածր  ( [  կամ  ↓ )"},
    "key_up_tip": {"en": "Up one semitone  ( ]  or  ↑ )", "hy": "Մեկ կիսատոն բարձր  ( ]  կամ  ↑ )"},
    "key_reset_tip": {"en": "Click to go back to the original key",
                      "hy": "Սեղմեք՝ օրիգինալ տոնայնությանը վերադառնալու համար"},
    "tempo_same": {"en": "Tempo stays the same", "hy": "Տեմպը չի փոխվում"},
    "shifting_to": {"en": "Shifting to {st}…", "hy": "Տեղափոխում՝ {st}…"},
    "finishing": {"en": "{st} · finishing…", "hy": "{st} · ավարտվում է…"},
    "transpose_failed": {"en": "Transpose failed: {err}", "hy": "Տրանսպոզիցիան ձախողվեց՝ {err}"},
    # presets
    "presets": {"en": "Presets", "hy": "Պրեսեթներ"},
    "preset_original": {"en": "Original", "hy": "Օրիգինալ"},
    "preset_minus": {"en": "Minus  ·  no vocals", "hy": "Մինուս  ·  առանց վոկալի"},
    "preset_vocals": {"en": "Vocals only", "hy": "Միայն վոկալ"},
    "preset_original_tip": {"en": "Every stem at 100 %", "hy": "Բոլոր շերտերը՝ 100 %"},
    "preset_minus_tip": {"en": "Vocals muted, instruments at 100 %", "hy": "Վոկալն անջատված է, գործիքները՝ 100 %"},
    "preset_vocals_tip": {"en": "Vocals at 100 %, instruments muted", "hy": "Վոկալը՝ 100 %, գործիքներն անջատված են"},
    # transport
    "stop": {"en": "Stop", "hy": "Կանգնեցնել"},
    "back5": {"en": "Back 5 s  (←)", "hy": "5 վ հետ  (←)"},
    "fwd5": {"en": "Forward 5 s  (→)", "hy": "5 վ առաջ  (→)"},
    "play_pause": {"en": "Play / Pause  (Space)", "hy": "Նվագել / Դադար  (Space)"},
    "wave_empty": {"en": "Drop a song or paste a link to see its waveform",
                   "hy": "Քաշեք երգը կամ տեղադրեք հղումը՝ ալիքաձևը տեսնելու համար"},
    # dialogs and banner
    "open_song": {"en": "Open song", "hy": "Բացել երգ"},
    "audio_files": {"en": "Audio files", "hy": "Աուդիո ֆայլեր"},
    "all_files": {"en": "All files", "hy": "Բոլոր ֆայլերը"},
    "clear_cache_title": {"en": "Clear cache", "hy": "Մաքրել քեշը"},
    "clear_cache_body": {"en": "Delete all separated songs ({size} MB)?\nThey will need to be split again next time.",
                         "hy": "Ջնջե՞լ բոլոր բաժանված երգերը ({size} ՄԲ)։\nՀաջորդ անգամ դրանք պետք է կրկին բաժանվեն։"},
    # export
    "export_btn": {"en": "Export Mix", "hy": "Արտահանել"},
    "export_tip": {"en": "Save the current mix as an MP3 or WAV file", "hy": "Պահպանել ընթացիկ միքսը MP3 կամ WAV ֆայլով"},
    "export_title": {"en": "Export Mix", "hy": "Միքսի արտահանում"},
    "export_name": {"en": "File name", "hy": "Ֆայլի անունը"},
    "export_folder": {"en": "Save to", "hy": "Պահպանել"},
    "browse": {"en": "Browse…", "hy": "Ընտրել…"},
    "export_format": {"en": "Format", "hy": "Ձևաչափ"},
    "format_mp3": {"en": "MP3 · 320 kbps", "hy": "MP3 · 320 կբ/վ"},
    "format_wav": {"en": "WAV · 16-bit · 44.1 kHz", "hy": "WAV · 16 բիթ · 44.1 կՀց"},
    "export_action": {"en": "Export", "hy": "Արտահանել"},
    "summary_mode": {"en": "Mode", "hy": "Ռեժիմ"},
    "summary_key": {"en": "Key", "hy": "Տոնայնություն"},
    "summary_muted": {"en": "Muted", "hy": "Անջատված"},
    "summary_none": {"en": "None", "hy": "Ոչինչ"},
    "key_original": {"en": "Original", "hy": "Օրիգինալ"},
    "export_need_name": {"en": "Enter a file name.", "hy": "Մուտքագրեք ֆայլի անունը։"},
    "export_bad_folder": {"en": "Choose a folder that exists.", "hy": "Ընտրեք գոյություն ունեցող թղթապանակ։"},
    "export_overwrite": {"en": "“{name}” already exists. Replace it?",
                         "hy": "«{name}» ֆայլն արդեն գոյություն ունի։ Փոխարինե՞լ այն։"},
    "export_no_ffmpeg": {"en": "ffmpeg was not found, so MP3 export is unavailable. Try WAV.",
                         "hy": "ffmpeg-ը չի գտնվել, MP3 արտահանումը հասանելի չէ։ Փորձեք WAV։"},
    "exporting": {"en": "Exporting mix… {pct} %", "hy": "Միքսի արտահանում… {pct} %"},
    "export_done": {"en": "Exported: {path}", "hy": "Արտահանված է՝ {path}"},
    "export_failed_title": {"en": "Export failed", "hy": "Արտահանումը ձախողվեց"},
    "export_failed": {"en": "Could not export the mix.\n\n{err}", "hy": "Չհաջողվեց արտահանել միքսը։\n\n{err}"},
    "export_cancelled": {"en": "Export cancelled.", "hy": "Արտահանումը չեղարկված է։"},
    "show_in_folder": {"en": "Show in Folder", "hy": "Ցույց տալ թղթապանակում"},
    "update_available": {"en": "Update Available", "hy": "Թարմացնել"},
    "update_text": {"en": "Vocal Mixer {version} is available. You have {current}.",
                    "hy": "Հասանելի է Vocal Mixer {version}։ Ձեր տարբերակը՝ {current}։"},
    "dismiss": {"en": "Dismiss", "hy": "Փակել"},
    "shortcuts_html": {
        "en": """<div style='font-size:12px'><b>Keyboard shortcuts</b><br><br>
<table cellspacing='0' cellpadding='3'>
<tr><td style='color:#8B93A7'>Space</td><td>Play / pause</td></tr>
<tr><td style='color:#8B93A7'>M</td><td>Mute vocals</td></tr>
<tr><td style='color:#8B93A7'>← &nbsp;→</td><td>Jump 5 seconds</td></tr>
<tr><td style='color:#8B93A7'>[ &nbsp;] &nbsp;or &nbsp;↓ &nbsp;↑</td><td>Change key (±1 semitone)</td></tr>
<tr><td style='color:#8B93A7'>Ctrl/⌘ O</td><td>Open a file</td></tr>
<tr><td style='color:#8B93A7'>Esc</td><td>Leave the link box</td></tr>
</table><br><span style='color:#8B93A7'>Double-click a fader to reset it to 100 %.<br>
Drop audio files or links anywhere on the window.</span></div>""",
        "hy": """<div style='font-size:12px'><b>Ստեղնաշարի դյուրանցումներ</b><br><br>
<table cellspacing='0' cellpadding='3'>
<tr><td style='color:#8B93A7'>Space</td><td>Նվագել / դադար</td></tr>
<tr><td style='color:#8B93A7'>M</td><td>Անջատել վոկալը</td></tr>
<tr><td style='color:#8B93A7'>← &nbsp;→</td><td>5 վայրկյան հետ / առաջ</td></tr>
<tr><td style='color:#8B93A7'>[ &nbsp;] &nbsp;կամ &nbsp;↓ &nbsp;↑</td><td>Փոխել տոնայնությունը (±1 կիսատոն)</td></tr>
<tr><td style='color:#8B93A7'>Ctrl/⌘ O</td><td>Բացել ֆայլ</td></tr>
<tr><td style='color:#8B93A7'>Esc</td><td>Դուրս գալ հղման դաշտից</td></tr>
</table><br><span style='color:#8B93A7'>Կրկնակի սեղմեք ֆեյդերի վրա՝ 100 % վերադարձնելու համար։<br>
Քաշեք աուդիո ֆայլերը կամ հղումները պատուհանի ցանկացած մաս։</span></div>"""},
}


def set_language(code: str) -> str:
    global _current
    _current = code if code in LANGUAGES else DEFAULT_LANGUAGE
    return _current


def language() -> str:
    return _current


def tr(key: str, **fields) -> str:
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_current) or entry["en"]
    return text.format(**fields) if fields else text


def tr_status(payload) -> str:
    """Status sent from the separation process: a key or (key, fields)."""
    if isinstance(payload, (tuple, list)) and len(payload) == 2:
        return tr(payload[0], **payload[1])
    return tr(str(payload)) if str(payload) in STRINGS else str(payload)

# iPod Enhanced

I wanted gapless playback on my monochrome iPod 4G. Once that worked, I
added a few features I liked on later iPods. Pomodoro was just for fun.

The 4G and 5.5G patches build on Apple's original firmware and keep the
native interface and controls.

[Open the browser patcher](https://sd-zhang.github.io/ipod-enhanced/) ·
[Download patches](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r68-r51)

Choose the patch and matching Apple IPSW below. The patcher checks the
IPSW's SHA-256 and applies the patch locally in your browser.

## Tested compatibility

| iPod model | Original Apple IPSW (Apple download) | Stock version in About | Patch | Hardware report |
| --- | --- | --- | --- | --- |
| Monochrome click-wheel 4G | [iPod_4.3.1.1.ipsw](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2691.20060912.ipDcw/iPod_4.3.1.1.ipsw) | `3.1.1` | [iPod_4.3.1.1-r68.ipepatch](https://github.com/sd-zhang/ipod-enhanced/releases/download/r68-r51/iPod_4.3.1.1-r68.ipepatch) | In use on r68 |
| Monochrome click-wheel 4G Rev A | [iPod_10.3.1.1.ipsw](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2692.20060912.pODcW/iPod_10.3.1.1.ipsw) | `3.1.1` | [iPod_10.3.1.1-r68.ipepatch](https://github.com/sd-zhang/ipod-enhanced/releases/download/r68-r51/iPod_10.3.1.1-r68.ipepatch) | Host tests only |
| 5.5G (Late 2006) | [iPod_25.1.3.ipsw](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2967.20080313.Cnvkg/iPod_25.1.3.ipsw) | `1.3` | [iPod_25.1.3-r51.ipepatch](https://github.com/sd-zhang/ipod-enhanced/releases/download/r68-r51/iPod_25.1.3-r51.ipepatch) | In use on r51 |

The IPSW links point directly to Apple. All three downloads match the
[stock checksums](docs/BUILDING.md#stock-inputs-and-manifest-scope).
The two 4G IPSWs contain identical firmware but require different patches.
Other models, including the original 5G and the 4G photo/color, are unverified.

After installation, **Settings → About** shows `3.1.1 / r68` on the 4G and
`1.3 / r51` on the 5.5G. [Previous release](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r51-r25) ·
[Hardware reports](docs/KNOWN_ISSUES.md)

## What's new compared with stock

### Both models

- **Recently Added** comes first in Music and shows up to 60 albums, newest additions first.
- **Playing Next** lets you jump to another song in the queue. Hold Center on Now Playing to open it.
- **Now Playing shortcuts** also let you browse the album or artist, change Shuffle or Repeat, set a Sleep Timer or edit On-The-Go.
- **Main Menu** shortcuts let you pin Recently Added and Playing Next.
- **After USB eject**, the iPod restores supported music queues paused at the saved position. Songs removed during sync drop out.
- **Sleep Timer** can stop at the end of a track, disc or album.
- **Hold Menu** on the main menu to toggle the backlight.
- **Pomodoro** shows the focus round and gives you a longer break every fourth round.
- **Alarm Backlight** flashes the backlight for Clock alarms and Pomodoro.

### Monochrome 4G

- **Gapless playback** for compatible AAC, MP3 and ALAC tracks. [5G+]
- **Long names scroll** when highlighted, with longer pauses for reading. [Enhancement]
- **Artists** hides artists who appear only on compilations. [iPod photo · Enhancement]
- **Disc headings** separate tagged multi-disc albums with small labels and thin rules. [New]
- **Quick Scroll** adds letter jumps in Songs, Artists, Albums, Genres and Composers. In multi-disc albums it jumps between discs and shows the disc number. [5G+ · Enhancement]
- **Hold Menu** to return to the main menu from most screens. [5G+]
- **Search** finds artists, albums, songs, playlists, podcasts and audiobooks. Pin it in Settings → Main Menu.
- **Play Next** and **Play Last** add songs, albums or playlists to the queue. Move or remove songs in Playing Next.
- **Sort Albums** by title or release date within an artist.
- **Volume Limit** caps headphone volume. Find it in Settings. [5G+]
- **Pomodoro** in Extras → Clock uses the Clock's large digits. [New]
- **Clock shortcuts** in Settings → Main Menu can pin Sleep Timer, Pomodoro and other Clock items. [Enhancement]

### 5.5G

- **Pomodoro** below Stopwatch in Extras, with native Stopwatch graphics and
  a saved Main Menu option.
- **Disc headings and numbered Quick Scroll**, using the native color interface.
- **Easier Quick Scroll activation** across lists: about 20% less initial movement.
- **Clicker output choices** restore Speaker and Headphones alongside On and Off.

The 5.5G retains its stock Search, gapless playback, letter scrolling, Hold Menu and
Volume Limit. Both targets reduce repeated work in native queue creation,
script lookup and disc scrolling. Slides can share processor time with audio
decoding when enough audio is buffered. [Performance evidence](docs/README.md#performance-work)

## Documentation

[User guide](docs/USER_GUIDE.md) · [Build and install](docs/BUILDING.md) ·
[Current releases](docs/FIRMWARE_RELEASES.md) · [Known issues](docs/KNOWN_ISSUES.md) ·
[Engineering guide](docs/README.md) · [MIT license](LICENSE)

The [browser patcher](docs/BUILDING.md#browser-patcher) is a self-contained
HTML file built with Rom Patcher JS. [Python patch tools](docs/BUILDING.md#apply-with-python)
are also available. Both create an IPSW. Neither flashes the iPod.
The patches are developer previews. No public installation method has been validated.

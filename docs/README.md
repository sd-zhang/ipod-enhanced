# Engineering guide

Use the [user guide](USER_GUIDE.md) for controls, [build guide](BUILDING.md) for
commands and inputs, [release record](FIRMWARE_RELEASES.md) for current candidates
and verification, and [known issues](KNOWN_ISSUES.md) for outstanding hardware work.

## Source boundaries

This is the active firmware repository. The sibling
`ipod-classic-firmware-research` checkout is a reference archive; do not resume
the failed Classic UI/Cover Flow prototype here.

| Target or area | Source and responsibility |
| --- | --- |
| Monochrome click-wheel 4G, Apple 3.1.1 | `gapless/` owns playback; `menu_scroll/` highlighted names; `navigation_qol/` library, navigation and performance; `clock_pomodoro/` Clock, alarms, LCD protection and combined verification. These contain 4G-specific native addresses. |
| Late-2006 5.5G, Apple 1.3 | `targets/ipod55g/` contains its independent builder, addresses, resources and native service contracts. It retains stock playback. |
| Local evidence | `build/` contains pinned inputs, generated releases, frozen sources, traces and immutable receipts. These are build dependencies and evidence, not cleanup targets. |

Keep the source paths and pinned inputs intact. Native addresses, display/input
contracts and installation assumptions are not interchangeable between models.

## Engineering references

| Reference | Contents |
| --- | --- |
| [4G navigation](../navigation_qol/README.md) | Recently Added, Actions, On-The-Go, Volume Limit, library filtering, disc headings and numeric scrolling, native queue/script performance, wheel recovery and highlighted-name scrolling. |
| [4G alarms and LCD](../clock_pomodoro/ALARM_PATTERN.md) | Buzzer/light timing, preference behavior, Pomodoro timer delivery and LCD transaction protection. |
| [4G playback](../comparisons/iPod_4G_Mono_vs_5_5G_Gapless.md) | Gapless backport, codec boundaries, ALAC packet repairs and release diagnostics. |
| [5.5G navigation and performance](../targets/ipod55g/README.md) | Recently Added, Actions, disc headings and scrolling, shared drawing routines, queue creation, USB resume and artwork, script lookup, Clicker output choices and stock platform boundaries. |
| [5.5G Clock, Pomodoro and alarms](../targets/ipod55g/CLOCK_NATIVE.md) | Native widgets, RTC/timers, Main Menu customization and backlight concurrency. |

## Performance work

5.5G r51 and 4G r68 address the interface waiting behind audio decoding
during a slide. See the [5.5G](../targets/ipod55g/README.md#r51-slide-priority-and-decoded-audio)
and [4G](../navigation_qol/README.md#slide-priority-and-decoded-audio) references
for the audio limits. Instruction counts did not predict these stalls.

The [5.5G r50 comparison](FIRMWARE_RELEASES.md#55g-r50) measures queue
construction after library import with up to 32 playlist listeners.
The [5.5G r47 comparison](FIRMWARE_RELEASES.md#55g-r47) covers repeated
Music updates before the slide into Now Playing. The [d24 device timings](KNOWN_ISSUES.md#performance-and-playback-limits)
separate the bitmap updates, slide copies and display transfers.
[r46](FIRMWARE_RELEASES.md#55g-r46) counts song selection
and the first next-song lookup together. [r44](FIRMWARE_RELEASES.md#55g-r44)
covers queue construction and listener delivery.

The [5.5G r43 comparison](FIRMWARE_RELEASES.md#55g-r43) measures text
drawing and popup notifications using movement requests from the
[d22 device log](KNOWN_ISSUES.md#performance-and-playback-limits).
The [r42 comparison](FIRMWARE_RELEASES.md#55g-r42) covers slide rendering
and list event delivery.

The [4G preview checks](FIRMWARE_RELEASES.md#current-monochrome-4g-candidate)
cover slide priority in r68, song selection in r67, slide reversals in r66, USB resume and queue
construction in r65, plus Albums and Recently Added in r64.

The [r62 and r31 comparison](FIRMWARE_RELEASES.md#recently-added-and-main-menu-performance)
covers Main Menu refresh, album navigation and the cost of opening Recently Added.

Both targets skip redundant empty-index cleanup during queue creation and use
checked implicit-global lookup shortcuts. The 5.5G additionally reuses safe
navigation history and trims UI dispatch work. Disc scrolling avoids repeated
lookup, popup text copying or reveal requests where each model's live state
proves the work unnecessary. The references above contain measurements and
tradeoffs; native instruction counts are not measured frame rates or battery gains.

Earlier 4G PCM/index work, wheel-delivery recovery, rejected Pomodoro-tick
recovery, long-track fallback and LCD protection remain part of the combined
build. Exact ALAC output coverage is 44.1 kHz, stereo 16-bit, 4096-frame packets;
other formats and arbitrary disk delays do not inherit that claim.

## Evidence and contribution workflow

The [build guide](BUILDING.md#release-evidence) defines frozen source snapshots,
immutable receipts and reproduction requirements. The same guide owns the
[pre-push checks](BUILDING.md#pre-push-checks); current contracts belong in the
references above, while session plans, handoffs and historical run logs stay
in ignored local evidence directories.

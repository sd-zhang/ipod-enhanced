# Known issues and hardware acceptance

This page owns current device observations, unverified hardware behavior and
practical limits. [Release status](FIRMWARE_RELEASES.md) owns candidate hashes
and local validation. Broad positive feedback is not an exhaustive device test.

## Current device reports

| Target | Latest evidence |
| --- | --- |
| 4G | User confirms r50 works after flashing. It retains the host sort-title fix, shared top reveal and final-disc corrections. This is overall hardware acceptance, not a per-feature test record. r44/r45 remain withdrawn after the r45 boot loop. The user flashed r51 on 2026-12-02 and reports on 2026-12-04 that it is good: the same kind of overall acceptance, with no per-feature record. |
| 5.5G | User confirms r19 works after flashing. r20, r22, r23 and r24 have not been flashed as releases; the diagnostic builds on r20 boot and play, and diagnostics d09 on r23 and d11 on r24 play the reported album without gaps. The user flashed the r25 release on 2026-12-04 and reports that it boots; playback and features on it are not yet reported. The user flashed r21 and reports the continuous-album gap unchanged; other behavior on r21 was not reported. Earlier overall feedback also reported gapless no longer problematic. Specific Clicker output, disc gestures and long-running timer checks were not separately reported. |

The 4G Rev A stock IPSW contains the same uncompressed firmware member as the
regular 4G package. A separate r51 patch preserves Rev A's updater manifest
and passes local reconstruction checks. It has not been flashed on Rev A hardware.

The user now reports an audible gap between tracks of one continuous-mix
album on the 5.5G that the 4G and a computer play without one; the installed
5.5G revision was not stated. Decoder/output behavior remains stock. That
album's 40 AAC files carry no gapless tag, and the synced database timing is
self-consistent for all of them, so the two models receive the same delay,
count and padding. The same records store a track length 1.5 to 25 ms longer
than the audible samples for 37 of the 40 tracks, and the stock 5.5G moves to
the next track from a Music UI check of playback position against that
length. The user then compared three continuous albums on the 5.5G: gaps on
the reported album, occasional and inconsistent gaps on a second album whose
lengths also run long, and none on an album whose lengths are exact. r21
limited the time-table length to the audible samples on that evidence. The
user flashed r21 and the reported album still gaps, so the stored length is
not the cause, or not the only one, and r21 is withdrawn. The user then
flashed diagnostic d01. Its log shows the Music UI asking for the next track
within a millisecond of the engine's report, so the UI is not the delay, and
shows both recorded changes of the album as a stop about 0.65 s short of the
stored length followed by an ordinary start about 1.2 s later, both after
the user had skipped or sought. The d02 log then recorded 22 uninterrupted
changes on that album and on one reported clean: all three on the reported
album start the next track on time within about 50 ms, and the only late ones
are about 0.1 s at a 48 kHz track among 44.1 kHz tracks. Computed from the
logged positions, the d01 changes gapped by about 0.55 s and the d02 changes
of the same tracks did not. The d03 log then recorded a third album gapping
by about 0.36 s at eleven of twenty uninterrupted changes, each after a late
start of the next track, with the stock read-ahead running every time. The
gapping albums' files carry 1.3 to 2.7 MB of embedded cover art ahead of the
audio; the clean album's carry 0.07 MB. The d05 log shows the cause of a late
start: the read-ahead holds only a prefix of the next file, the first audio
lies beyond it, and the one read that fetches it takes 458 ms from an idle
disk the firmware has switched off. r22 keeps the disk powered across the
track's end in that case, and r23 makes the read-ahead load the head of the
file and the audio instead of the art between them. The user flashed
diagnostic d09, which is r23 with the recorder: its log has six changes of
the reported album, all within 50 ms of exact, four starting from r23's
cached audio and two from a disk the r22 hold had kept on. The r23 release
archive itself has not been flashed. r24 is r23 with the hold renewed on
every position check in a track's last three seconds, because the native
loader can replace a single hold with its own shorter one, and with the
read-ahead leaving the next file unopened when no cache block is free.
The user flashed diagnostic d11, which is r24 with the recorder: its log
has four changes of the reported album, all within 16 ms of exact, the
hold renewed four or five times before each change that needed it, and no
file opened on any of thirteen passes without a free block. No native
loader vote fell in a track's last three seconds in that run, so the
replacement the renewal guards against was not observed. The r24 release
archive itself has not been flashed. The same two logs show a read of
about half a second from a stopped disk in the middle of each track after
the first, followed by a reload of the cache. It is inaudible, and r23 and
r24 cause it on art-heavy files by dropping the block that holds the sample
tables; r25 keeps that block, as the stock firmware does on a normal start.
r25 also applies the art skip to MP3 files, whose art sits in an ID3 tag:
79 of the library's 2,575 MP3 files qualify. r22 to r24 also powered the
disk for about seven seconds around nearly every change, because they
voted unless the whole next file was loaded; r25 casts no vote when the
start of the next file is loaded. Last, a track the user starts took the
stock load in r23 and r24: for an art-heavy file the art was loaded and
then kept for the whole track, half the cache for the reported album, and
the following track got almost nothing preloaded, as at the first change
of the d11 log. r25 applies the art skip to those starts too. The user
flashed r25 on 2026-12-04 and reports that it boots. No playback on it has
been reported and it writes no log, so none of its changes has been
observed, and no MP3 has been played in any log. The same
library holds 58 long 320 kb/s MP3 records with correct lengths but one
identical gapless count of 9,687,050 samples, delay 2048 and zero padding;
their origin is unknown. Whether
the stock 5.5G cuts those tracks at that count has not been reported. The
read-only inspection and the earlier closed report are in
`build/ipod55g-gapless-report-02/` and
`build/ipod55g-clicker-01/gapless-hardware-report.json`.

The user also reported rare forward fast-scroll entry inside the final disc
jumping backward to its first song on 4G, with the installed revision unspecified.
The r43 correction is retained. The user subsequently requested ordinary forward
song scrolling without popup activation in the final disc; r47 adds that 4G rule.
The final-disc backward jump also reproduces in the 5.5G native wheel tests.
r17 carries the same direction guard, while r18 also suppresses inactive
forward entry, matching 4G r49. The later r50/r19 success report does not
separately identify this gesture.
Real disc jumps retain first-song selection and heading alignment; active
mode retains its endpoint clamp. Regression evidence is in
`build/disc-endpoint-01/` and `build/ipod55g-final-disc-entry-01/`.

The r50/r19 builds add the Enhanced revision in About. The user confirmed both
work after receiving their flash commands. Native layout and text-fit evidence
remains separate from this general device report; non-English fit and an
exhaustive feature checklist were not reported.

r51 keeps r50's features and changes two native paths: queue construction
skips cache cleanup when every owned cache slot is empty, and Artists, Genres,
Composers and playlist-entry names reuse the Albums initial shortcut. It passes local validation,
and the user flashed it and reports that it is good. That is an overall
report: the specific observations on this page were made on r50 or earlier,
and the two tuned paths were not reported on separately.

5.5G r20 keeps r19's features and changes one native path: queue construction
skips cache cleanup when every owned cache slot is empty. It passes local
validation only. The 5.5G feature observations on this page still describe
r19 or earlier; the later ones are the gap reports on r21 and the device
logs of the diagnostic builds, up to d11 on r24. r25 is flashed and boots;
nothing else about it has been observed.

## Remaining hardware acceptance

| Area | What still needs observation | Native evidence |
| --- | --- | --- |
| About versions | Check non-English label fit and repeated navigation; the user reports r50 and r19 work. | Native getter/resource, layout and font-fit tests pass. |
| 5.5G gap on continuous albums | r25 is flashed and boots. For a measured run, flash diagnostic d18 (r25 plus the recorder) and start the first track from the menu. Let the reported album run through three or more track changes untouched, then an album of MP3 files with large embedded art through three or more, pause, wait about ten seconds and connect the iPod. The log should show no half-second read in the middle of a track, MP3 starts from memory, no power vote before a change whose next track's start is loaded, and a first track that loads a head and a window in place of twelve blocks from byte 0. The second and third albums of the earlier comparison have not been logged on r23 or later. | [Sixth](../targets/ipod55g/README.md#sixth-device-log) and [seventh device logs](../targets/ipod55g/README.md#seventh-device-log): d09 (r23 plus the recorder) and d11 (r24 plus the recorder) play ten changes of the reported album without gaps. [r25](../targets/ipod55g/README.md#r25-keeps-an-mp4-head) passes native tests only. |
| 5.5G r20 queue scan | Flash and boot r20. Open songs from Songs, an album and a long playlist; skip tracks, shuffle and use On-The-Go; note whether long-list song opening still stutters. | [Empty-cache scan](../targets/ipod55g/README.md#r20-empty-cache-scan) matches the r19 helper in native tests. |
| 4G r51 tuning | Start playback from Songs and from a long playlist or album, then change tracks and reorder with On-The-Go. Open Artists, Genres and Composers for the first time after boot and check their letter jumps, including names with host sort initials. | [Queue cleanup and index shortcuts](../navigation_qol/README.md#queue-construction) match pinned r50 in native tests. |
| 4G sort titles | Check article/custom-sort title letters with the actual library; r50 is reported working. | [ARMv4T import and title-sort handling](../navigation_qol/README.md#main-songs-title-jumps). |
| 5.5G Clicker | Listen to each mode while idle and playing music; verify the saved choice after reboot. Apple's video restriction remains. | [Settings, persistence and audio routing](../targets/ipod55g/README.md#clicker-output-choices). |
| Disc positioning | Check that inactive forward scrolling in the final disc stays ordinary without a popup on both models. Check real jumps, reversal, timeout, release and the short final-disc bottom limit. 5.5G r18 retains Apple's reverse-entry thresholds. | [4G disc navigation](../navigation_qol/README.md#disc-headings-and-numeric-scrolling) and [5.5G disc navigation](../targets/ipod55g/README.md#disc-headings-and-numeric-scrolling). |
| 4G wheel delivery | Determine whether intermittent wheel-only freezes recur with the current firmware. The original incident has not been attributed by a controlled device test. | [Rejected-event recovery](../navigation_qol/README.md#wheel-delivery-and-albums-indexing). |
| 4G Songs Quick Scroll | Check top alignment on entry and jumps, full final-page clamping, release, reversal and returning to ordinary scrolling in a real library; these were not individually reported in the r50 confirmation. | [Title cache, native input and popup tests](../navigation_qol/README.md#main-songs-title-jumps). |
| Pomodoro and alarms | Exercise long-running timers, visibility changes, sleep/wake, cancellation and backlight restoration on both models. | [4G timer/LCD ownership](../clock_pomodoro/ALARM_PATTERN.md) and [5.5G timer/backlight ownership](../targets/ipod55g/CLOCK_NATIVE.md). |

## Performance and playback limits

Long-list song-opening transitions on 5.5G were reported as visibly choppy,
with Songs worst. Later overall positive feedback does not separately measure
that animation. Native queue, script and disc-scroll instruction counts do not
establish physical frame rate, storage latency or battery savings; see the
[4G](../navigation_qol/README.md#queue-and-script-performance) and
[5.5G](../targets/ipod55g/README.md#playback-queue-creation) measurements.

On 5.5G r23 and r24, restarting an art-heavy track during its first minute
loads it from the disk again; stock restarts it from memory until its cache
range first moves. r25 restores that: see
[the start gate](../targets/ipod55g/README.md#r25-keeps-an-mp4-head).

4G highlighted-name scrolling was reported as blurry. It retains the native
8-pixel/140-ms animation; panel response and concurrent playback/UI load have
not been isolated on hardware. See the
[scrolling limits](../navigation_qol/README.md#verification-and-operating-limits).

4G exact ALAC output coverage is limited to the tested packet geometry, sample
rate, channel count and sample depth. Format changes and arbitrary storage
stalls do not inherit a gapless guarantee. The
[playback reference](../comparisons/iPod_4G_Mono_vs_5_5G_Gapless.md#known-limits)
owns codec-specific boundaries and reproduction details.

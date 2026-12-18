# Known issues and hardware acceptance

This page owns current device observations, unverified hardware behavior and
practical limits. [Release status](FIRMWARE_RELEASES.md) owns candidate hashes
and local validation. Broad positive feedback is not an exhaustive device test.

## Current device reports

The maintainer is using 4G r68 and 5.5G r51 on hardware. The specific
checks below remain open unless a result is recorded. The 4G Rev A
patch has only been tested on the host.

| Target | Latest evidence |
| --- | --- |
| 4G | A readback after the r59 update showed a partial installation. The user reported that r50 and r51 worked overall. In r56, Search opened blank and the query was hard to see. The r57 editor and r58 library search have host coverage only. r44/r45 remain withdrawn after the boot loop. |
| 5.5G | The user reported a substantial improvement on [r41](FIRMWARE_RELEASES.md#55g-r41) after a pause and choppy slide on r38. Frame pacing still feels uneven. [d23 and d24 device timings](#performance-and-playback-limits) show a long queue copy in Songs and an uneven slide. [r47](FIRMWARE_RELEASES.md#55g-r47) has only host measurements. Earlier reports include slow album navigation, a blank Playing Next list on r27 and Sleep Timer issues on r28. |

On the 4G, normal song selection sometimes cuts directly to Now Playing.
The installed revision was unspecified. In a native replay on stock and r66,
a queued metadata refresh cancelled the slide. [r67](FIRMWARE_RELEASES.md#4g-r67)
preserves the slide when the requested panel is already selected. The host
controlled message delivery. Its timing on the reported iPod is unknown.
Check Center from a settled Songs list and from an album, both stopped and
while changing tracks. Confirm that the title and elapsed time update.

[r66](FIRMWARE_RELEASES.md#4g-r66) covers a separate case when going Back
and immediately selecting another song. An unfinished reversal can still
intentionally travel only a few pixels.

[4G r68](FIRMWARE_RELEASES.md#monochrome-4g-r68) and
[5.5G r51](FIRMWARE_RELEASES.md#55g-r51) let a slide take turns with decoding
while enough audio is waiting. The scheduling change has host tests. Compare the
slide into Now Playing from an album and from Songs, and going Back while
music plays. Let a continuous album change tracks while opening and closing
menus, and listen for gaps. A slide in a song's last four seconds keeps
Apple's priorities and can still stutter.

On [4G r65](FIRMWARE_RELEASES.md#4g-r65), USB
resume has host coverage only. Check the paused time and Playing Next
after eject, then listen for the actual resume point. On attempt 05,
check song opening with a library containing many playlists. Repeat with Shuffle
and with the current song removed during sync. The tests supply the disk
and library reload, so USB timing and memory pressure on a real iPod remain
open. A restart, failed import, unsupported queue or allocation failure can
leave Now Playing empty.

On [5.5G r48](FIRMWARE_RELEASES.md#55g-r48), the user reported that USB
resume appeared to work, but Now Playing opened without the album cover.
Whether Play alone brought it back is uncertain. [r49](FIRMWARE_RELEASES.md#55g-r49)
requests artwork while paused. On hardware, check the cover and elapsed time
immediately after eject, before pressing Play or skipping. Eject latency,
long sessions and the exact audible resume position remain unverified.

On [5.5G r50](FIRMWARE_RELEASES.md#55g-r50), time song selection from a
long Songs list after syncing many playlists. Check the selected song,
Playing Next and the next track with Shuffle off and on. Repeat after USB
resume. Earlier queue tests left Apple's library-ready flag clear, which
hid the per-track playlist notifications. The new host tests set that flag.
Actual listener counts and the effect on the pause before the slide still
need device measurements.

The 4G Rev A stock IPSW contains the same uncompressed firmware member as the
regular 4G package. A separate r68 patch preserves Rev A's updater manifest
and passes local reconstruction checks. It has not been flashed on Rev A hardware.

The user reported an audible gap between tracks of one continuous-mix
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

The user reported that 4G r51 worked overall. The changes to queue
construction and initials in Artists, Genres, Composers and playlist
entries have no separate device report.

5.5G r20, r22, r23 and r24 have host checks only as release builds.
Diagnostics based on r20 booted and played music. The r21 release did
not close the reported gap. Diagnostics d09 on r23 and d11 on r24 played
the reported album without gaps. The user reported that r25 booted on
2026-12-04. Playback on that release, Clicker routing, disc gestures
and long-running timers still lack specific confirmation.

## Remaining hardware acceptance

The 4G sometimes fails to appear on a Mac. The failing stage is unknown.
In one successful connection the Mac's sync agent recognized the iPod about
14 seconds after disk appearance. Two transient mount failures in the agent
log cleared within a millisecond. For a failed connection, check USB detection,
disk appearance, volume mount and Finder recognition separately. The traced
USB routines match stock 3.1.1. Host tests cannot establish cable, power,
device timing or macOS behavior during a failure.

**4G r59 installation** produced a partial firmware image on one device.
Two identical reads disagreed with the expected OS in 53 sectors. The
directory checksum alone matched r59. The cause is unknown. If the
installer rejects an unrecognized OS, keep the readback and resolve the
mismatch before updating. A complete r59 repair has not been confirmed.

**4G album opening speed.** The owner reports slower entry to Recently
Added and albums. The exact revision and library size are unknown. r64
reduces the comparison work on the host. Compare cold and repeated opens
on the device, including an album’s song list and a return with Menu.

**Recently Added on 4G r62 and 5.5G r31** has host coverage only. On each
device check first open with the drive idle, Center before moving the wheel,
the last row, a multi-disc album and the return position after Menu. Add a
track to an existing album, sync and check its new position. Check Home
pinning and reset. The list uses the dates supplied by the sync software.
When many dates match, albums retain their native order. A library with no
dated albums can yield an empty list.

**5.5G album navigation.** The user reported delays both on entering
Music → Albums and on opening an album's song list. The installed revision
was not confirmed. Local tests found the same full-library scans in stock
and r29. [r30](FIRMWARE_RELEASES.md#55g-r30) reduces repeated work in both
scans. On hardware, compare first open and Back → reopen, including after
the drive has idled. Check the All row, artwork, Quick Scroll letters,
track order and disc headings. Host tests do not measure disk wake time
or LCD transitions.

**5.5G r27 Playing Next** opened with no title or rows on hardware. In a
host test, a list created before playback retained zero rows after a queue
was available. r28 refreshes the list on entry and uses a static title.
Check first open from Now Playing and the optional Home shortcut on device.

**Sleep Timer on 5.5G and 4G.** On 5.5G the timer indicator was missing
for End of Track and End of Album. The seek bar showed no remaining time, but Play
after waking restarted the finished song. On 4G, End of Album displayed
“Unavailable”. Host tests reproduced a 4G rejection of valid sorted queues.
The sort order on the affected device is unknown.

Since 4G r61 and 5.5G r29, the timer uses the minute field on Now Playing
and selects the next song with playback stopped. On 4G r64 and 5.5G r33,
check that **Track**, **Disc** and **Album** fit beside the clock below the title bar
with Shuffle and Repeat on. Check that a skip or cancellation clears the
label and a timed selection restores the minutes.
On the same multi-disc album, check that End of Disc plays the final samples
and stops before the next disc, while End of Album continues. After wake,
verify Play starts the next song and that a queue with Repeat off finishes
at its last song. Also retry the 4G album that showed “Unavailable” with
Shuffle off. Physical display, sleep and wake remain unverified.

**Playing Next on 4G r60 and 5.5G r28** has host coverage for menu order,
duplicate tracks, selection and the speaker icon. On hardware, check a
long title in both highlight states, let the track change with the list
open and jump to a different occurrence of the same recording. Check
5.5G after shuffling and verify the Home shortcut after a restart.
The 5.5G viewer declines a jump if its displayed entry no longer matches
the queue. Reopen Playing Next after changing the queue.

**5.5G r26** fixes a wrong-song edit reproduced in r25's native Actions
scripts. If playback advanced while Add or Remove was visible, the command
could affect the new song. The r26 host tests cover automatic advances,
duplicate songs, a shuffle change, replaced entries, reopening Actions
and a track change during a playlist index rebuild.
Check playback and playlist contents across a track change on hardware.

**4G Search** opened blank on the device with r56. The user had to press
Menu and could not tell what had been entered. The host reproduced a stale
one-row list on first open. r57 paints a field, caret and alphabet independently
of that row. The first frame and edits pass the monochrome raster tests.
Verify the first open from Music and the optional Home shortcut on hardware,
including while a song plays. Check long queries and Menu from results.

On r58, check first-open latency on a large library and confirm that the
icons, highlighted row and long names fit. Try opening an artist, album
and playlist and returning to the same result. Check a podcast episode
and an audiobook on disk. If a record fails to load, its title can still
match but it appears as an ordinary song.

A query with no matches still scans the whole library in batches. If the
timer misses a delivery under load, press Center on Searching… in the
result list to resume. Playing Next still needs device checks with both
an empty queue and a paused song.

The 4G r55 candidate has only been tested on the host. In r52–r54, adding a
song from Artists → artist → All to On-The-Go could copy a different track
when albums were ordered by year. A second Browse shortcut could also do
nothing. r55 passes native tests for both cases, including a failed allocation,
a changed song and returning through three nested shortcuts. Verify both
actions with the click wheel and check playlist contents on hardware.

In r52 and r53 a first
letter could put 48 results above the keyboard and an empty library could
show 37 blank rows. The r54 tests cover the separate Results list, empty
library message and rejection of actions from a replaced index. Device checks
still include title and artist fit, Hold Center on a result, Cancel selected
on Clear Upcoming, and persistence of both shortcuts and artist album order.
Queue timings on a physical drive remain unmeasured.

Check start-up, a quick lift
and re-touch, the selected track after a disc heading, and Back into a scrolled
playlist or Search results. Check edits around a track change, moving an
earlier song to play next, End of Album across discs, timed
sleep cancellation, and gapless joins on headphones. A shared album title
can still combine unrelated releases in Apple's album query. Search accepts
English letters, digits and spaces. It does not fold accented characters.

| Area | What still needs observation | Native evidence |
| --- | --- | --- |
| About versions | Check non-English label fit and repeated navigation; the user reports r50 and r19 work. | Native getter/resource, layout and font-fit tests pass. |
| 5.5G gap on continuous albums | r25 booted on hardware. For a measured run, flash diagnostic d18 (r25 plus the recorder) and start the first track from the menu. Let the reported album run through three or more track changes untouched, then an album of MP3 files with large embedded art through three or more, pause, wait about ten seconds and connect the iPod. The log should show no half-second read in the middle of a track, MP3 starts from memory, no power vote before a change whose next track's start is loaded, and a first track that loads a head and a window in place of twelve blocks from byte 0. The second and third albums of the earlier comparison have not been logged on r23 or later. | [Sixth](../targets/ipod55g/README.md#sixth-device-log) and [seventh device logs](../targets/ipod55g/README.md#seventh-device-log): d09 (r23 plus the recorder) and d11 (r24 plus the recorder) play ten changes of the reported album without gaps. [r25](../targets/ipod55g/README.md#r25-keeps-an-mp4-head) has native test coverage. |
| 5.5G r20 queue scan | Flash and boot r20. Open songs from Songs, an album and a long playlist; skip tracks, shuffle and use On-The-Go; note whether long-list song opening still stutters. | [Empty-cache scan](../targets/ipod55g/README.md#r20-empty-cache-scan) matches the r19 helper in native tests. |
| 4G r51 tuning | Start playback from Songs and from a long playlist or album, then change tracks and reorder with On-The-Go. Open Artists, Genres and Composers for the first time after boot and check their letter jumps, including names with host sort initials. | [Queue cleanup and index shortcuts](../navigation_qol/README.md#queue-construction) match pinned r50 in native tests. |
| 4G sort titles | Check article/custom-sort title letters with the actual library; r50 is reported working. | [ARMv4T import and title-sort handling](../navigation_qol/README.md#main-songs-title-jumps). |
| 5.5G Clicker | Listen to each mode while idle and playing music; verify the saved choice after reboot. Apple's video restriction remains. | [Settings, persistence and audio routing](../targets/ipod55g/README.md#clicker-output-choices). |
| Disc positioning | Check that inactive forward scrolling in the final disc stays ordinary without a popup on both models. Check real jumps, reversal, timeout, release and the short final-disc bottom limit. 5.5G r18 retains Apple's reverse-entry thresholds. | [4G disc navigation](../navigation_qol/README.md#disc-headings-and-numeric-scrolling) and [5.5G disc navigation](../targets/ipod55g/README.md#disc-headings-and-numeric-scrolling). |
| 4G wheel delivery | Determine whether intermittent wheel-only freezes recur with the current firmware. The original incident has not been attributed by a controlled device test. | [Rejected-event recovery](../navigation_qol/README.md#wheel-delivery-and-albums-indexing). |
| 4G Songs Quick Scroll | Check top alignment on entry and jumps, full final-page clamping, release, reversal and returning to ordinary scrolling in a real library; these were not individually reported in the r50 confirmation. | [Title cache, native input and popup tests](../navigation_qol/README.md#main-songs-title-jumps). |
| Pomodoro and alarms | Exercise long-running timers, visibility changes, sleep/wake, cancellation and backlight restoration on both models. | [4G timer/LCD ownership](../clock_pomodoro/ALARM_PATTERN.md) and [5.5G timer/backlight ownership](../targets/ipod55g/CLOCK_NATIVE.md). |

## Performance and playback limits

On the 5.5G, the user reported choppy transitions when opening a track
from a long list, especially Songs. Navigation felt snappier on
[r34](FIRMWARE_RELEASES.md#55g-r34) and “much snappier” on
[r35](FIRMWARE_RELEASES.md#55g-r35). [r36](FIRMWARE_RELEASES.md#55g-r36)
reduces the cost of drawing covers already in memory. The user still saw
a short pause followed by roughly three steps into Now Playing.

The [d19 device trace](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics) also
shows a stall going Back to the main menu. A 30 ms animation tick arrived
127 ms late. A redraw and a 500 ms timer handler occupied 127 ms of that
interval. The handler took 86 ms and included 426 list property events.
The first nonzero update was already 52% through the slide. These timings
include tracing and any interruptions on the UI thread. That capture lost
the song starts.

[r37](FIRMWARE_RELEASES.md#55g-r37) reduces the work of clearing the
background and dispatching widget notifications. [r38](FIRMWARE_RELEASES.md#55g-r38)
also reduces the CPU work before Now Playing opens when selecting a song
requires a new queue. The queue still grows one track at a time. After
installing r38 the user reported that some lists felt faster, but selecting
a song still produced a pause followed by a choppy slide.

The [d21 device capture](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics)
retained both selections. Labels follow the test order and sort selectors
6 and 5. Durations below are milliseconds. Each column is one opening.

| Stage | Album | Songs |
| --- | ---: | ---: |
| Build queue | 26 | 941 |
| Prepare playback after queue creation | 476 | 260 |
| Playback start call | 9 | 7 |
| Refresh selected track | 148 | 182 |
| Selection to slide request, including the above | 676 | 1,407 |
| Slide request to first nonzero progress | 691 | 464 |
| **Selection to first nonzero progress** | **1,366** | **1,872** |
| Selection to slide completion | 1,458 | 2,272 |

On Songs the filtered copy took 854 ms and locating the selection took
another 82 ms. On the album most of the pre-slide delay fell inside
`0xacd80`, which changes player state through `0xeb610`. The capture cannot
separate file access, callbacks and scheduling inside that call.

Both openings painted the initial frame, then processed another window
update before the first 30 ms tick. That update took 61.7 ms on Album and
63.2 ms on Songs. It entered the compositor from the repaint handler at
`0x202f80`. The first tick arrived about 73 ms late in both cases.
Repainting the same animation position can restore overwritten pixels, as
confirmed with a synthetic surface. The log does not show whether the
device actually needed that repair.

The first recorded step jumped to 34% both times. Album went straight to
100% after that. Songs reached 46% and then 100%. The first album step
spent 7 ms copying pixels and 274 ms between the copy and the compositor's
return. During the Songs slide two message handlers occupied 229 ms
before the last tick. The measured times include interruptions and
recorder overhead. The physical panel and audible start were not measured.

[r39](FIRMWARE_RELEASES.md#55g-r39) addresses one contributor to UI work.
The log counts list property events without logging their IDs, so it cannot
predict how many qualify for the shortcut. [r40](FIRMWARE_RELEASES.md#55g-r40)
reduces the ARM work of copying entries and locating the selected one.
[r41](FIRMWARE_RELEASES.md#55g-r41) uses the intervening window repaint
to draw the current slide position. At the two recorded times the host
replay moved 16 pixels before the first timer tick. This depends on a
repaint arriving while the slide is active. The user reported a substantial
improvement with r41. The report did not distinguish the pause before
the slide from the smoothness of the animation. The user subsequently
reported uneven animation across the interface.

The d21 log also recorded three Back transitions. From the slide request
to the animation clock starting, they took 190, 176 and 163 ms. Only
the middle one recorded completion. Its two window paints took 44 and
73 ms. Of the next 337 ms, 91 ms fell inside the frame copies and 187 ms
between those copies and the return to the timed slide handler. The
remaining 59 ms includes a window repaint finishing and gaps between
steps. These are elapsed times including interruptions.

During the two song openings, earlier UI handlers overlapped 99.5% and
98.5% of the recorded slide timer lateness. A shorter timer period
would still leave those handlers running. The slide timer rearms from
the actual dispatch time. Moving messages out of the way can change
input order or delay completion for a waiting sender.

The display callbacks collect both halves of a moving frame into one
range of rows. On the host the 320 × 216 slide still requests a 138,240-byte
transfer and can wait for an outstanding update. The recording cannot
separate that wait from transfer time or time spent in other tasks.
The native driver signals completion when the channel drains. In a host
experiment that submitted three chunks with a single wait, the channel
could drain between submissions and signal before the last chunk ran.
r42 retains the three waits.

The display worker holds the same lock as the UI while waiting for an
update reply. In host tests the next draw could stall on that lock or
reach the separate channel wait first. With double buffering, a 48-row
update immediately after a 216-row redraw still sent 216 rows. Repeating
the same small update sent 48 rows. How often this happens on the iPod
remains unknown.

Wheel input accumulates while one UI event is pending. In a host replay
of 96 wheel counts over 480 ms, handling input every 20 ms produced 23
highlight moves. At 80 ms there were six moves, including one eight-row
jump. Both runs finished on the same song. Stock and r42 matched on
this single-disc list. The intervals were supplied by the test. They
do not measure the iPod's frame rate.

The [d22 device log](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics) captured
88 wheel events before song selection. Of these, 57 requested movement.
Each was followed by a window update within 2.1 ms of the handler
returning. The median time from posting the wheel event to queuing
the display update was 164 ms. This excludes initial touch detection
and physical LCD refresh. Queueing intervals can overlap.

| Display range after a nonzero request | Updates | Median drawing time | Median post to display queue |
| --- | ---: | ---: | ---: |
| 48 or 72 pixel lines | 8 | 25 ms | 45 ms |
| 216 pixel lines | 49 | 60 ms | 171 ms |

Across all 88 events, 93% of the time waiting for UI dispatch overlapped
window updates. Drawing alone accounted for 71% and synchronous output
for 18%. Display ownership took at most 0.051 ms during these updates.
The separate busy-channel wait never ran in the retained trace.
The list's popup update took a median 8.1 ms even though Quick Scroll
was inactive. In a host test, omitting the hide after rebinding left
the old popup visible despite a hidden model and correct aliases.

[r43](FIRMWARE_RELEASES.md#55g-r43) keeps the hide notifications and
reduces the work of visiting each listener. It also speeds up common
text draws without retaining screen pixels between updates. The d22
timings above predate both changes.

The d22 opening spent 1,325 ms in the song selection routine. The first
engine event arrived at 1,184 ms. The log cannot separate queue work
from player preparation or identify when audio became audible.

| Milestone in d22 | Elapsed from selection |
| --- | ---: |
| Slide requested | 1,341 ms |
| First window paint begins | 1,520 ms |
| Slide clock starts | 1,641 ms |
| Initial stationary frame queued | 1,670 ms |
| Intervening repaint queued | 1,744 ms |
| First timer frame queued | 1,801 ms |
| Final slide frame queued | 1,972 ms |

Replaying those times on r43 with supplied surfaces moved the image by
12, 82 and 320 pixels from its starting position. The device log recorded
the repaint but omitted its coordinates. The two animation callbacks
arrived 74 and 174 ms late. Two intervening message handlers occupied
140 ms. These times include preemption and diagnostic overhead.

In a host test of the native player, a cold selection missed the initial
cache probe at `0xeb8b0`, missed the second lookup at `0xeb954`, requested
disk power and called the loader at `0x92804`. A subsequent preparation
reused the loaded entry. Warm selections skipped the load and failed
loads could retry. The test supplied the lookup and loader results.

The [d23 diagnostic](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics)
recorded two song selections on December 16. Each scanned 11,013 rows.
Both missed twice, loaded once and then hit the cache twice. Durations
below include interruptions. Queue copy is part of queue construction,
and the loader runs inside player preparation.

| Stage or milestone | Album, 20 matches | Songs, 11,013 matches |
| --- | ---: | ---: |
| Queue construction | 21 ms | 991 ms |
| Queue copy alone | 19 ms | 923 ms |
| Player preparation | 10 ms | 292 ms |
| Loader call alone | 0.3 ms | 19 ms |
| Now Playing refresh | 139 ms | 188 ms |
| Selection to slide request | 205 ms | 1,499 ms |
| Selection to first moving frame queued | 475 ms | 2,032 ms |
| Selection to end of slide | 857 ms | 2,372 ms |

After the slide request, the UI took 206 ms in Album and 411 ms in Songs
to start the animation clock. During those waits it ran three and five
more Music refreshes respectively, totaling 68 ms and 175 ms. These took
the unchanged-song branch at `0x1ea760`. That branch skips the labels
but still sends two bitmap notifications and checks which lists to update.
The five Songs refreshes spent 135 ms between `0x1ea98c` and `0x1eaa0c`,
which includes the bitmap calls, a queue check and a conditional list
update. The trace cannot separate listener time from interruptions.

One way to reproduce this sequence is through the player observer at
`0x110110`. A `plsp` notice invokes callback 0. The Music bridge at
`0x1e93b4` maps it to event `0x63800026`. When the UI receives the event,
`0x1ecfcc` calls the refresh routine. Five such deliveries on the host
sent 15 or 20 property updates depending on the queue state. The d23
message class alone cannot identify the event. Other messages share
that class. [d24](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics) records
the Music event and the refresh caller separately.

In Songs, 271 ms elapsed between the first successful cache lookup and
player notification. That interval includes metadata reconciliation and
possible database callbacks. The trace cannot assign it to a single call.
The first moving repaint advanced 16 pixels. A timer-driven copy then
took 203 ms between probes. The next timer ran 269 ms late and went
straight to the final frame. Replaying those timestamps on supplied
surfaces in r43 and r44 produced the same 16, 114 and 320 pixel offsets.
The 114-pixel step used 12,496 ARM instructions with a 24-pixel header,
up from 11,731 for the preceding repaint. This small difference leaves
the 203 ms interval unexplained. The probes do not measure physical
display updates or audible playback. These are individual openings on a
diagnostic build. [r46](FIRMWARE_RELEASES.md#55g-r46) reduces work in the
host's large Songs queue and first next-song lookup. The diagnostic
does not time that lookup separately. Both the pause and frame spacing
still need a device comparison.

Replaying the Songs timer deliveries on r46 put the first timed step at
122 ms and the last at 421 ms. Even subtracting both intervening message
handlers (about 70 ms) leaves the second tick past the 300 ms deadline.
With the same periods of UI work, a 15 ms timer also produced only two
timed steps. The display channel wait followed both bitmap copies in the
host replay, even with the channel occupied. The earlier 203 ms interval
includes acquiring the drawing surface and copying both images. The log
cannot tell whether the UI was executing or preempted during that time.

The [d24 diagnostic](FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics) on
r46 recorded two further openings. Both scanned 11,013 rows. The album
had 93 matching tracks. The numbers include interruptions and tracing.

| Stage or milestone | Album | Songs |
| --- | ---: | ---: |
| Queue construction | 17 ms | 819 ms |
| Of which queue copy | 15 ms | 793 ms |
| Player preparation | 10 ms | 495 ms |
| Selection to slide request | 179 ms | 1,489 ms |
| Slide request to animation clock | 210 ms | 367 ms |
| Selection to first moving frame queued | 453 ms | 1,950 ms |
| Selection to end of slide | 1,070 ms | 2,328 ms |

All five extra Songs refreshes came from event `0x63800026` through
`0x1ecfcc`. They took 131.6 ms. A 500 ms timer and unrelated messages
separated the first pair from the final three. The bitmap calls in
refreshes 2, 4 and 5 occupied 62.0 ms in total. In Album the corresponding
calls in refreshes 2 and 3 occupied 31.0 ms. These are the intervals
[r47](FIRMWARE_RELEASES.md#55g-r47) targets. The recording cannot establish
the time saved or show whether every guard matched on hardware.

In Songs the queue copy fell from 923 ms in d23 to 793 ms in d24, while
the file prefix request took 464 ms. Different tracks and cache states
limit the comparison. The trace does not identify which queue entries
used the fast path.

The Songs slide moved through 0, 16, 72 and 320 pixels. The timed
steps arrived 64.7 and 208.6 ms late. Copying the two halves together
took about 6–7 ms per step. Neither step waited at the channel check.
The send calls lasted 97 and 123 ms. Only the first of these preceded
the final tick. Music events `0x63800027` and `0x63800026` then took
108 and 25 ms between ticks. The first updates progress limits and can
also update text, controls and bitmaps. It is distinct from the five
earlier refreshes. In Album the same pair occupied 249 and 29 ms.

In Album another 108 ms passed before those two events with the next tick
overdue and no interface message running. Frame copies of the same size took
about 6 ms when undisturbed and 36, 82 and 203 ms in d24, d21 and d23. Both
show the interface waiting for the processor. The logs did not record which
task was running. On both models audio decoding outranks the interface, and
on the 5.5G so does the artwork loader.

Replaying the timer delays on r46 and r47 produced identical frames.
With the same periods of UI work, a 15 ms timer still produced just
two timed steps at 94.7 and 333.3 ms. The display submission interval
includes the driver and any preemption. The probes cannot measure the
panel refresh rate or distinguish those costs.

The display and storage transfer paths can also wait for each other
through an optional lock at `0x10831968`. The only initializer found
belongs to the USB interface. With the lock absent, the host test
showed neither path waiting for the other. There is no evidence that
this lock delays playback while disconnected.

Window updates can also clear a region before redrawing it. In a
synthetic window with a full slide clip, four separated dirty rows
caused four full slide copies inside one display transaction. Adjacent
rows merged. Restricting the copies to the damaged rows left stale
pixels when the slide advanced. The d21 song openings each recorded
only one such repair before the first tick. The frequency of separate
dirty regions on hardware is unknown.

On a host with a simulated empty track cache, the first preparation at
`0xacd80` can reach the file loader at `0x87cec`. Once that load succeeds
the second preparation can reuse the entry. With a warm cache neither
needs a load. The d21 log cannot say which path either opening took.
The two preparations still run, with the original notifications and disk
power requests. The long intervals after pixel copies also remain open.

On device, select a track halfway down Songs and another from an album.
Compare the pause before the slide and the smoothness of the slide separately.
Check artwork and the playing marker after rapid changes, including two
tracks on the same album. Check the song and its neighbors in Playing Next, then use Menu
to go back. Look for blank rows, a damaged title bar or a jump backwards
during the slide. Check ordinary menu navigation in both directions too.

Hardware checks still need to cover opening Now Playing from a long list,
switching between tracks with different artwork and opening the large
artwork view after the drive has idled.

The [4G](../navigation_qol/README.md#queue-and-script-performance) and
[5.5G](../targets/ipod55g/README.md#playback-queue-creation) instruction counts
for queue creation, scripts and disc scrolling leave physical frame rate,
storage latency and battery use unmeasured.

On 5.5G r23 and r24, restarting an art-heavy track during its first minute
loads it from the disk again; stock restarts it from memory until its cache
range first moves. r25 restores that: see
[the start gate](../targets/ipod55g/README.md#r25-keeps-an-mp4-head).

4G highlighted-name scrolling was reported as blurry. r51 uses 8 pixels per
140 ms. The local r52–r68 previews try 4 pixels at the same interval on highlighted
music rows. Panel response and concurrent playback load remain unmeasured. See the
[scrolling limits](../navigation_qol/README.md#verification-and-operating-limits).

4G exact ALAC output coverage is limited to the tested packet geometry, sample
rate, channel count and sample depth. Format changes and arbitrary storage
stalls do not inherit a gapless guarantee. The
[playback reference](../comparisons/iPod_4G_Mono_vs_5_5G_Gapless.md#known-limits)
owns codec-specific boundaries and reproduction details.

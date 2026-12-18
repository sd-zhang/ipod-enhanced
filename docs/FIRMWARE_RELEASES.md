# Firmware release status

[Download patches and checksums](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r68-r51) ·
[Compatibility](../README.md#tested-compatibility) · [Controls](USER_GUIDE.md) ·
[Build instructions](BUILDING.md) · [Device reports](KNOWN_ISSUES.md)

| Target | Current | Previous | Host validation | Device report |
| --- | --- | --- | --- | --- |
| Monochrome 4G | [3.1.1 / r68](#monochrome-4g-r68) | [r51](#monochrome-4g-r51) | 640 tests across 91 suites including 11 parent checks | r68 in use. Rev A has host checks only. |
| Late-2006 5.5G | [1.3 / r51](#55g-r51) | [r25](#55g-r25) | 452 tests, one legacy test skipped | r51 in use. |

Both builds matched their frozen rebuilds byte for byte. Settings → About
shows the revision. Apple's updater identifiers remain unchanged.
Native tests supply the OS and hardware services. The maintainer's use of
both builds leaves specific [device checks](KNOWN_ISSUES.md) open.

The user reported that 4G r50 and r51 and 5.5G r19 worked after flashing.
5.5G r25 booted. Both earlier releases remain available.
**5.5G r21 is withdrawn.** It passed 233 release checks, but the reported
playback gap persisted on the device.

**4G r44 and r45 remain withdrawn.** The r45 boot loop came from a boot-time
Thumb call whose Apple ARM return could not switch back on ARMv4T. r44 shared
the defect. r46 corrected it, and the user confirmed r46 boots. Earlier tests
using a newer emulator CPU model did not establish compatibility. Keep those
archives as evidence, not installation candidates.

## Recently Added and Main Menu performance

4G r62 and 5.5G r31 put [Recently Added](USER_GUIDE.md#recently-added)
first in Music. Both use the same native album selection path as Albums.
The optional Home shortcut defaults to Off. Opening Recently Added ranks
albums by the newest dated song in each group. The result takes 728 bytes
per device. Back, ordinary Albums, wheel input and playback do no ranking.

Both builds shorten the script that refreshes Main Menu. The comparison
uses the same ARM fixtures before and after the change. Counts include
the native menu model on 5.5G. The 4G fixture supplies renderer calls.
Compare each device against its own previous revision.

| ARM instructions | 4G r61 | 4G r62 | 5.5G r30 | 5.5G r31 |
| --- | ---: | ---: | ---: | ---: |
| Main Menu, first refresh | 396,490 | 287,913 | 849,400 | 741,400 |
| Main Menu, repeated refresh | 396,631 | 288,054 | 476,264 | 342,306 |
| Visibility check outside Main Menu | 6,045 | 6,045 | 5,842 | 5,842 |
| Music activation | 37,555 | 37,555 | 33,504 | 33,504 |
| Ordinary Albums | 106,220 | 106,220 | 454,224 | 454,224 |
| Album → Songs | 110,178 | 110,178 | 395,140 | 395,120 |
| Back to Albums | 71,329 | 71,329 | 59,860 | 59,860 |

The 4G album test uses three tracks. The 5.5G album test uses 1,200
tracks in 120 albums with separate storage IDs and a materialized sort
order. Opening Recently Added on that 5.5G fixture took 590,777 instructions.
The r30 measurements below use different titles.

The two `efficiency-review.json` receipts cover 26 comparisons on 4G and
23 on 5.5G. Fourteen counts fell and 35 stayed the same. The unchanged
paths include the sampled wheel movements, playlist cleanup and idle and
running timer callbacks. Host counts exclude physical drive, display and
input latency. Both builds still need [hardware checks](KNOWN_ISSUES.md).

## Monochrome 4G r68

```text
build/ipod4g-r68-attempt-05/iPod_4.3.1.1-gapless-navigation-complete-r68.ipsw
SHA-256 9af7fcba994e35c74e365484c8a887d951c126936d9156b41d1d7d863d47eabd
OSOS SHA-256 6d60dc68464b0cf4f04026762e3a92bda1a77b803f0fced85a86c8311bbe5f04
```

r68 lets a moving slide share the processor with audio decoding, ahead of file
and disk work, while enough decoded audio is waiting. The
[slide loan](../navigation_qol/README.md#slide-priority-and-decoded-audio)
ends at the next message in the last four seconds of a song, with fewer than 12
decoded slots or when the level falls. Only MP3 and AAC use it. The PCM queue
stays ahead, and no other task's priority changes. A paused song borrows
without these checks because nothing is draining. The 20 new tests run Apple's
kernel, slide start and slide stop. They include a decoder that gets no time at
all during the loan. They cannot show how the slide looks on a device.

r68 also marks the shuffle keys of a queue restored after USB eject. In r65
to r67 that queue refused Play Next, Remove and the other Playing Next edits.

All 91 suites passed, including the 12 gapless suites. The 262-file frozen
rebuild matched, and r64 to r67 still rebuild to their recorded hashes.
Three installer tests passed on disposable images. The [regular and Rev A patches](#offline-patch-previews)
reconstruct their pinned r68 archives.

Use attempt 05. Attempts 01 to 04 are superseded. Independent review found that
attempt 03 passed its checks but could leave the interface at the raised
priority after another task cancelled a slide. It could also change the wrong
decoder task and lend with an almost empty eight-slot ring. Attempts 01 and 02
share that design and keep their failed receipts. Attempt 04 fixed those faults,
but a slide cancelled while it started could still borrow for up to 600 ms.
Attempt 05 reads Apple's own active byte instead of a separate flag. The new
cancellation tests fail on attempt 04.

### 4G r67

```text
build/ipod4g-r67-attempt-03/iPod_4.3.1.1-gapless-navigation-complete-r67.ipsw
SHA-256 a16d8ad96cf5082563a6291940dfa4542d0f02572d46417c80288986f4b09588
OSOS SHA-256 990070fd79fa37c8c290c5618a32a7cd7e3745d40622c410cb42deda0252e52b
```

r67 keeps the slide into Now Playing when a queued playback update asks
to show the currently selected panel. The [song selection replay](../navigation_qol/README.md#opening-a-song-from-a-settled-list)
reproduced the immediate cut on stock and r66 from a settled Songs list.
The host controlled when the native playback message arrived. On r67
both panels retained all 11 positions along the 300 ms curve across
24 delivery schedules. Separate checks with the packaged Now Playing
widgets confirmed that an actual panel change still cancels the slide.
The reported device has yet to confirm the cause.

Attempt 03 supersedes the first two local r67 builds. Both panels can
have visible flags on first reveal. The final build uses Apple's selection
to resolve that case and skips a second search for a hidden panel.
The independent comparison with r66 found one 44-byte dispatch block, a
124-byte routine, the About revision and the firmware checksum. The
OS image size and startup RAM allocation stayed fixed. The 258-file
frozen rebuild matched. Both local patch variants passed reconstruction
and wrong-input checks. Three installer tests passed on disposable images.
Additional simulated upgrades from r65, r66 and both earlier r67 attempts
preserved the partition map, music area and updater marks. A second
install left each image byte-identical.

### 4G r66

```text
build/ipod4g-r66-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r66.ipsw
SHA-256 8fc18fd08e4974fc75eaa5c5f902b478ba18c2b292ef6b91643cca36bbb0337b
OSOS SHA-256 b3d2e9701a482ee54535b94f33cc45335324476997765f49e326e4cf197eda74
```

r66 passed 612 tests across 89 suites including 11 parent checks.
It restores a full slide when reversing a transition whose final timer
event is overdue. In a native replay at 301 ms, stock and r65 finished
on the first frame. r66 followed the normal 300 ms curve. Across all four
directions, the controller matched stock at all 1,204 reversal times from
0 through 300 ms and restored the full slide at all 240 overdue times
from 301 through 360 ms. The host supplied the clock, timer delivery and
display services. An independent comparison with r65 found only two
changed ARM instructions, the About
revision and the firmware checksum. No added code space or RAM is needed.

The 256-file frozen rebuild matched. Both local patch profiles passed
reconstruction and wrong-input checks. Three installer tests used disposable
disk images. [Device confirmation](KNOWN_ISSUES.md) is pending.

### 4G r65

```text
build/ipod4g-r65-attempt-05/iPod_4.3.1.1-gapless-navigation-complete-r65.ipsw
SHA-256 3e7d8b6c5c27b7248956d69d24a8b4946c4b37f66f3dd93fdeb33a7d5f812020
OSOS SHA-256 ec0522abf06f54d3a2e216843109cc242651e5875f1463dd7a832ba6a312e0c0
```

r65 passed 608 tests across 88 suites including 11 parent checks.
It restores [Now Playing after USB eject](USER_GUIDE.md#after-usb-eject).
Native tests followed a saved 2:37 position to the Play request and restored
900 of 1,000 queued songs after the library changed. They also covered
duplicate songs, shuffle exclusions, failed imports and a newer selection.

Building a 1,000-row ordered entry-ID index took 7,075 emulated ARM
instructions, down from 410,575. This measures the index step alone.
USB return time and song-opening latency need device measurements.

Attempt 05 supersedes attempt 02. It stops copying at the first failed
append and leaves a newer selection alone if the player changes during
restore. The comparison below uses the same simulated library and native
playlist listeners on both builds. Counts exclude physical disk access.

| 4G ARM instructions | Attempt 02 | Attempt 05 |
| --- | ---: | ---: |
| Copy 256 visible songs, 1 playlist listener | 194,694 | 141,954 |
| Same queue, 3 playlist listeners | 262,278 | 152,706 |
| Same queue, 32 playlist listeners | 1,242,246 | 308,610 |
| USB capture and return, 1,000 songs, 3 listeners | 1,263,975 | 864,033 |

A separate comparison matched Apple's callback order and memory changes
across 96 listener configurations with 275 custom callback invocations.
The 255-file frozen rebuild matched the candidate. Both local patch
profiles passed reconstruction and wrong-input checks. Three installer
tests ran on disposable disk images. The independent r64 comparison
accounted for the revision, seven new calls, the queue code, relocated
calls and constants, and the OS checksum.

### 4G r64

```text
build/ipod4g-r64-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r64.ipsw
SHA-256 c686b31966f53fc311fd6c42afa47b05ef42f2a2d55880b8c048b388c65c3a59
OSOS SHA-256 a62dea51b994f5311ed22f09f31154bdbe22896c55734e62bcbc30e7d242aee9
```

r64 adds [End of Disc](USER_GUIDE.md#sleep-timer) to
the shared Sleep Timer picker. Native tests follow a handoff within a
disc, the final audio drain and the stopped selection on the next disc.
Both local patch profiles passed reconstruction and wrong-input checks.
Three offline installer tests passed.

The owner reported slower album browsing. On the same 1,200-song fixture,
r61 and r63 had identical costs for Albums and Album → Songs. r64 avoids
repeated comparisons of identical titles. The table uses 120 albums with
separate title IDs for each song. These are ARM instruction counts with
storage and display services supplied. Device timings remain unmeasured.

| 4G transition | r63 | r64 |
| --- | ---: | ---: |
| Open Albums | 1,271,656 | 436,819 |
| Open Recently Added | 1,403,311 | 562,727 |
| Albums → Songs | 909,400 | 477,389 |
| Recently Added → Songs | 873,845 | 474,936 |
| Back to Albums | 71,329 | 71,329 |
| Back to Recently Added | 76,218 | 76,218 |

Recently Added made 1,320 title lookups, down from 2,280. With shared
title IDs, both builds made 1,200. A separate 120-song singles test
showed little change. Album rows, date ordering and song selections
matched r63 across 48 paired synthetic libraries.

### Earlier 4G preview checks

The [navigation reference](../navigation_qol/README.md#4g-r52r68-previews)
covers the implementation. Each build retained the 3,735,552-byte r51 OS
size. Counts include 11 package suites for the pinned r51 parent. Frozen
rebuilds matched the archive and 65 artifacts. Both regular and Rev A
patches passed local reconstruction checks from r55 onward.

| Revision | Suites | Tests | Frozen files | Coverage and changes |
| --- | ---: | ---: | ---: | --- |
| r64 | 87 | 597 | 251 | End of Disc and faster album browsing. |
| r63 | 87 | 593 | 251 | Full Track and Album labels. Album leaves three pixels before the next icon. Playback and timer code match r62. |
| r62 | 87 | 593 | 251 | Recently Added selection, ordering, shortcut, Play, Hold and return position. Existing menu rows unchanged. |
| r61 | 87 | 590 | 250 | Sleep Timer indicator and stopped selection after expiry. Sorted forward queues qualify for End of Album after validation. |
| r60 | 87 | 588 | 250 | Fixed Playing Next title removes the time scan and saves 336 bytes. Menus and scripts match r59. |
| r59 | 87 | 588 | 250 | Playing Next first, speaker icon, duplicate titles and last-row scrolling. [Partial installation reported](KNOWN_ISSUES.md#remaining-hardware-acceptance). |
| r58 | 87 | 586 | 250 | Six result types, five bitmaps, 39 keys and 97 query prefixes. Independent comparison of 144 edits against 649 library entries. |
| r57 | 86 | 565 | 248 | First Search paint, query field and ribbon at 38 positions and 97 prefixes. Startup RAM unchanged from r56. |
| r56 | 85 | 557 | 246 | Horizontal keyboard and live results. With 4,096 matches typing read five titles instead of 512. Blank first screen reported. |
| r55 | 84 | 545 | 244 | On-The-Go in all three artist sort orders, stale additions, nested shortcuts, allocation failure and return to Home. |
| r54 | 83 | 539 | 243 | Saved sort order, queue shortcut, Clear Upcoming confirmation and stale Search index rejection. |
| r53 | 82 | 531 | 242 | Search shortcut defaults off. Menu toggle, reload, reset, caption and Home checks. Startup RAM unchanged from r52. |
| r52 | 82 | 529 | 242 | Queue copy integrity, playback timing, overlay bounds and USB routines. The final build fixes a queue edit race, highlight placement and stale Search results. |

Startup clearing grew by 4,344 bytes over r51 in r52 and 4,864 bytes
over r51 in r54. Subsequent increases were 32 bytes in r55, 1,444 in
r56 and 552 in r58. In the r52 host fixture, copying 2,048 songs using
the visible index took 1,011,846 ARM instructions. Cached predicates
took 1,050,646 and cold predicates took 1,107,990. The host supplied
storage and audio services.

<details>
<summary>Local archives and checksums, r52–r63</summary>

```text
build/ipod4g-r63-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r63.ipsw
SHA-256 14e101c9957e841c681ddf7cd2903d11fd04e460da20d0589d69ccc196ae1fe4
OSOS SHA-256 56d7547b6761a3a29fc6666e340c2f12fe2d13d168a1b11226d9f3d6564dc27a

build/ipod4g-r62-attempt-09/iPod_4.3.1.1-gapless-navigation-complete-r62.ipsw
SHA-256 6731b4e2a52d125a18fa23c6d84eb2e10d8c7b8215cf744a6eac261591372f11
OSOS SHA-256 be32279ccbf316fccaf460ab24f8fb676b8b19ada3753accb020615d7dbad5f4

build/ipod4g-r61-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r61.ipsw
SHA-256 502678d449224f4662b07e3ba2fab030ec28aa230ebe94626d8d17bd14d18428
OSOS SHA-256 b7ef92d1f8bb04b5ab53dc33e99a23c0613189094a2dfad234da52d656c4aa8d

build/ipod4g-r60-attempt-02/iPod_4.3.1.1-gapless-navigation-complete-r60.ipsw
SHA-256 eaeadce83e531f331e79eedeed1f954e89b367bade10d9c29362c17a1a7189de
OSOS SHA-256 e2302c1cb384b8ce1e66ca9a1a75d8fe38376cefbca5c572cb504ad421fcf696

build/ipod4g-r59-attempt-03/iPod_4.3.1.1-gapless-navigation-complete-r59.ipsw
SHA-256 affd5592fd9673b24128206e2ac1fcc6a450853ff3e2af8bbb974a7e35affff5
OSOS SHA-256 84ee8c60206dd7f63b50f3bf616cc26a2334aecf9a8e756be713a89f6b534deb

build/ipod4g-r58-attempt-03/iPod_4.3.1.1-gapless-navigation-complete-r58.ipsw
SHA-256 25a72990a5c317cff88f7e84a9b7a26d46a35f527b6942a78aef7e33bf8aade2
OSOS SHA-256 b151e086fae7fa338e755ba13208373781c568d2e7766ccf7de339366a3ccf79

build/ipod4g-r57-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r57.ipsw
SHA-256 97c04bfc4d7c7ba2983645f732d4f5e5b28dda7e9980ca2f89cc6f5abc2db282
OSOS SHA-256 d3adcc894ca96e38f21a5d1b0c97af1c87a1291e0235df2e3a60a287c98c4694

build/ipod4g-r56-attempt-02/iPod_4.3.1.1-gapless-navigation-complete-r56.ipsw
SHA-256 3e703fcea1c3fd5890d1e2a82225b06eb8c51b95a5cda55f70e6013ea6143156
OSOS SHA-256 639961df9b54db97970ba5b41adc02fb9098685c9ea04e214582800efea888c9

build/ipod4g-r55-attempt-02/iPod_4.3.1.1-gapless-navigation-complete-r55.ipsw
SHA-256 eca50741d8f78246938c6a9763d830a5c643d996435eac153d684d3d241a4345
OSOS SHA-256 f12e39d5c24bb04361f2472d963207b20b918a6314696a399c59e2fdc3b2f66a

build/ipod4g-r54-attempt-02/iPod_4.3.1.1-gapless-navigation-complete-r54.ipsw
SHA-256 1a818fe1984b8c4610a99af8b7e447fc3ab0cc42fe7b3195b990ae6e64e72b77
OSOS SHA-256 efb08a52a113fb4871af0ecb77cf709be095776f3eedef109b696bf4c1e5a045

build/ipod4g-r53-attempt-02/iPod_4.3.1.1-gapless-navigation-complete-r53.ipsw
SHA-256 281ffeae967d60b499784285ab1d5a467b116ab3e8b092dac9db8ed9d283aeea
OSOS SHA-256 43812615bb84780f5a6cc7a51df038d916c7bfcce920aca6540b6980639cc929

build/ipod4g-r52-attempt-05/iPod_4.3.1.1-gapless-navigation-complete-r52.ipsw
SHA-256 3918d76f4076804a934bf7cce6361204d050687fe7a2151ad51fe84765ddcc26
OSOS SHA-256 e900c89ba11f2dccc478507412a2d90bd8e9a83f58d659d7985f9bf100a611a6
```

</details>

### Monochrome 4G r51

```text
build/ipod4g-r51-attempt-05/iPod_4.3.1.1-gapless-navigation-complete-r51.ipsw
SHA-256 076d2dbddaaa930bc2c0b13f654a5322e251626efbb3710b3e6e9c1101a04d26
OSOS SHA-256 d07829c545c7efb1b0d238aadb51d4a0f3b0f70727ae18e9f2b9c14e9d83ac6a
```

The user flashed r51 on 2026-12-02 and reports on 2026-12-04 that it is
good, with no per-feature observation. It keeps every r50 feature and changes two native paths. Queue construction returns early from cache cleanup when all 156 owned
cache words are empty, and Artists, Genres, Composers and playlist-entry
names reuse the Albums shortcut for host initials and ASCII letters. In the
native fixtures a 2,048-song queue copy falls from 1,865,750 to 1,107,990
instructions, about 41%, and a 128-name index build for those lists falls
15–17%.
A fully populated cache cleanup costs 194 more instructions, and names that
need the complete grouping helper cost 3 to 25 more per row. These are host
instruction counts, not device timing. See the
[4G engineering notes](../navigation_qol/README.md#queue-construction).

The 904 code bytes replace the start of a 47,562-byte script copy at
`0x3609e8` that r13 published and later packages left unreferenced. The image
stays 3,735,552 bytes with no added state. Compared with r50, 904 OSOS bytes
differ, all within the code extent, the two re-pointed hooks and one About
digit. The queue check falls back to the r36 routine and the index check to
the r32 helper; r33's Albums routine remains in the image, bypassed.
Resources, scripts, carried ELFs and updater identity match r50.

The frozen-source release run passed 75 suites and 459 counted tests. All 220
frozen source files were checked; the rebuild matches the firmware and 47
artifacts. Three private installer tests passed without device access. The
adjacent `.artifacts` directory contains `verification.json`,
`source-rebuild.json`, `independent-review.json` and
`installer-offline-audit.json`. Firmware bytes are identical across all five
attempts; the later ones adjust host tests only. `build/ipod4g-r51-attempt-01/`
has a failed receipt: one package validator did not yet list the new ELF.
`build/ipod4g-r51-attempt-02/` passed before review replaced one test that
exercised nothing and added the playlist-entry selector, and
`build/ipod4g-r51-attempt-03/` before a second review added two cases that
reject a live resource inside the reused region.
`build/ipod4g-r51-attempt-04/` passed before a third review made the
host-initial test write track initials for selectors that have none. The
rebuild and comparison scripts are under `build/ipod4g-r51-review-04/`. No
r51 patch has been built or published.

### Published 4G r50

```text
build/ipod4g-r50-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r50.ipsw
SHA-256 6fc37ae7747831b543b57a2b08ea0bd9dc7a4431db003d308e7c3bf8a3f26a28
OSOS SHA-256 55f98984e50f9c81254e88e0cefd13dccdc606e25feee509ede7a9c2a0e8bce4
```

The About change replaces 34 bytes in its dedicated version formatter, reusing
the native string conversion, localized label and fonts. It adds no code extent
or persistent state. Native property reads, preserved registers, output guards
and stock font sizing are covered. The English value measures 69 pixels and
fits the existing row. OSOS remains 3,735,552 bytes, exactly within its image
limit; the navigation overlay remains 6,976 bytes.

This retains r49's shared top-reveal path for Songs, host sort-title priority
for articles/custom names, ARMv4T boot correction and ordinary forward scrolling
inside the final disc. Real disc jumps still select the first song and align
the heading within Apple's bottom limit. Native performance measurements and
input contracts remain in the [4G engineering notes](../navigation_qol/README.md).

The full frozen-source release run passed 74 suites and 450 counted tests.
All 218 frozen source files were checked; the rebuild matches the firmware and
44 artifacts. Three private installer tests passed without device access.
Independent comparison confirms that resources, scripts, carried ELFs and
updater identity are unchanged from r49. The adjacent `.artifacts` directory
contains `verification.json`, `source-rebuild.json`, `independent-review.json`,
`source-integrity-audit.json` and `installer-offline-audit.json`.

## 5.5G releases and diagnostics

### 5.5G r51

```text
build/ipod55g-oemplus-r51-attempt-06/iPod_25.1.3-oemplus-r51.ipsw
SHA-256 6a017206f2b45e907320ffb945fb2e6363f147ff4223a99c937541def9273126
OSOS SHA-256 ca19b2001fe838adc5b4fb46c151654d987b427562622bb3555dfbb23b652e70
```

r51 lets a moving slide share the processor with audio decoding under the same
[audio limits](../targets/ipod55g/README.md#r51-slide-priority-and-decoded-audio)
as 4G r68. It also holds the two Music events that interrupted both d24
openings until the slide ends or the first message after 600 ms. Replaying
the d24 times without those two events ended the Album slide at 376 ms instead
of 654 ms. Songs still drew only three steps, so that change alone does not
make it smooth.

Two queue errors are corrected. Starting all Songs with a cold filter cache
could add movies and TV shows, because the r45 block copy skipped Apple's
media masks. A queue playing in list order was lost after USB eject if
Shuffle was set in Settings. The new tests fail on r50 in both cases.

Seven native instruction words differ from r50. The packaged OS grew by 2,048
bytes and its frozen rebuild matched. Simulated installation and rollback passed
on disposable images. The [r51 patch](#offline-patch-previews) reconstructs this archive.

Use attempt 06. Attempts 01 to 04 are superseded for the scheduling faults
described under 4G r68. Attempts 01 to 03 could also keep Now Playing updates
waiting without a limit. In attempt 04 the limit could be missed while slide
timers kept arriving, and an update could wait for an unrelated message if
another task cancelled the slide as it arrived. Attempt 05 fixed both, but its
wake-up used Apple's event constructor, which writes through address 0 when
memory runs out. Attempt 06 wakes the interface without allocating anything.

### 5.5G r50

```text
build/ipod55g-oemplus-r50-attempt-02/iPod_25.1.3-oemplus-r50.ipsw
SHA-256 f206fd53f92b842af0bc3092efb2c94eba778c670a101238c622acbc4362fbae
OSOS SHA-256 f7dc7452c0f2524f85a95669cad8f43a219f54336183c09b7d54bf03f659cf05
```

After a successful import, Apple marks the library ready. In r49 this
disabled the bulk copy and every inserted track notified every playlist.
Earlier Songs tests left the flag clear. r50 lets Apple set any pending
playlist flags, then skips redundant notifications while all active
listeners have the expected callbacks and state. A changed listener or
pending update sends the event through Apple’s dispatcher.

The native Songs queue test counts emulated ARM instructions through
selection, including playlist creation and pool refills. The library was
ready in all six cases.

| Songs | Playlist listeners | r49 | r50 | Playlist callbacks, r49 → r50 |
| ---: | ---: | ---: | ---: | ---: |
| 40 | 1 | 42,131 | 12,479 | 40 → 0 |
| 40 | 3 | 51,882 | 13,146 | 120 → 3 |
| 40 | 32 | 193,286 | 20,113 | 1,280 → 32 |
| 1,000 | 1 | 981,076 | 224,622 | 1,000 → 0 |
| 1,000 | 3 | 1,223,147 | 229,579 | 3,000 → 3 |
| 1,000 | 32 | 4,733,191 | 298,634 | 32,000 → 32 |

With the flag clear and one listener, the 40-song case rose from 11,925
to 11,935 instructions and the 1,000-song case from 212,340 to 212,686.
These tests exclude the slide and device I/O. The packaged OS remains
8,034,304 bytes and retains r49's USB resume and paused artwork request.

Three cached filters selected 33, 333 and 370 of the 1,000 songs. Every
queue entry matched r49. A custom append callback reversed the remaining
source order on the first insert. Both versions delivered all 1,000 appends
and selected the same entry. Across 256 listener configurations, 768
track notifications matched stock in return values, callback logs and
resulting memory, including 627 calls to custom listeners.

Offline installation, repeat installation and rollback passed from stock,
r25, r41, r47, r48, r49 and d24.

### 5.5G r49

```text
build/ipod55g-oemplus-r49-attempt-02/iPod_25.1.3-oemplus-r49.ipsw
SHA-256 b8887db82bafcc4ceb38dd388ed126f4a8dca4a9d49c56a24c76ad4966145e0c
OSOS SHA-256 1b8329d4220c44b37f2fd795a8173941f2eb98714b7b53d9b93716854b993f1f
```

r49 waits for Apple's artwork providers to restart before restoring the
USB queue. It requests the selected song's cover while playback stays
paused. The native host tests followed the request to the artwork worker
and checked the selected ID after deletion and shuffle. A separate replay
supplied late artwork handles and observed both sizes redraw at the same
elapsed time. Actual cover loading after eject still needs a device test.

### 5.5G r48

```text
build/ipod55g-oemplus-r48-attempt-02/iPod_25.1.3-oemplus-r48.ipsw
SHA-256 4b1153f4a8667f3fea8244240ced9d3bdb6ad4e06fd88dcfaa721d46910fddda
OSOS SHA-256 de9fa6ce14f4a35d36a451fa8ba23532a5c8d90d49afc7da8289b40d2efda2ba
```

r48 adds [USB queue restoration](../targets/ipod55g/README.md#usb-queue-restoration)
after the unchanged r47 extension. Four native calls handle capture, disk
mode, successful database import and return to Music. The snapshot stays
in RAM and adds no files to the iPod.

The host replay checked the whole queue, the active occurrence in Shuffle,
the position passed to Play, and the next surviving song after a deletion.
Failure cases included a partial import, damaged snapshot and failed
insertion. The installer simulation preserved the firmware suffix across
upgrade and rollback. On hardware, USB resume appeared to work but the
Now Playing cover was missing after eject.

### 5.5G r47

```text
build/ipod55g-oemplus-r47-attempt-03/iPod_25.1.3-oemplus-r47.ipsw
SHA-256 7eb2f3a5cd702366f60aa44e6e8c39881a59f00f80bcfa9722b6c62867c0ff85
OSOS SHA-256 5590b0000355951fe71b5f7100e89a0b87a3cdb5317e33ce9d1c43d54c3e5ece
```

r47 includes r46 and [combines repeated bitmap updates](../targets/ipod55g/README.md#r47-music-refreshes-during-song-selection)
while opening a song. It retains each Music event, the first pair of
bitmap updates in each group, every list update and every timer reset.
The 30 ms slide timer, display transfers and audio path are unchanged.

| Replay with nine listeners | r46 property updates | r47 property updates | r46 ARM instructions | r47 ARM instructions |
| --- | ---: | ---: | ---: | ---: |
| Songs, five refreshes | 15 | 9 | 11,966 | 8,356 |
| Album, three refreshes | 9 | 5 | 7,180 | 4,725 |

The host supplied the queue contents, clock and listeners. Counts cover
dispatch hooks and the refresh burst, excluding the initial screen and
unrelated handler bodies. The empty and alternate queue fixtures retained
all notifications and added up to 520 instructions across five events.
A second replay through the native task loop included the selection call,
a window update and two subsequent refreshes. Both later refreshes ran
in full. Across 1,024 dispatch comparisons, the ARM registers and flags
matched r46. The dispatch hook took 11 to 29 instructions including the
branch, replacing one load. The [d24 device timings](KNOWN_ISSUES.md#performance-and-playback-limits)
predate this change.

The loaded extent grew by 604 bytes within the same allocation. Only About
changed among 2,257 resources. The frozen IPSW and ELF matched. A local
patch rebuilt the IPSW and rejected r46 as input. The offline d24 upgrade
and rollback preserved the other images and restored the original bytes.

### 5.5G r46

```text
build/ipod55g-oemplus-r46-attempt-03/iPod_25.1.3-oemplus-r46.ipsw
SHA-256 368bf74f207d22b379e7d05df5526da232535a9c6f78e421f7bfd750181520aa
OSOS SHA-256 7fcec1c96b834df584219ad8c7f9c15acb8b88c4eac53fb7e01115ba003192e3
```

r46 includes r45 and shortens the [first next-song lookup](../targets/ipod55g/README.md#r46-first-successor-lookup).
Apple builds a table of queue entries by ID. When the IDs already increase
strictly, one pass proves the table is in order. Other orders, duplicate
IDs and other sort modes still use Apple's sort.

| Songs, 11,013 rows, selected row 6,709 | r44 ARM instructions | r45 | r46 |
| --- | ---: | ---: | ---: |
| Select song through the player handoff | 8,519,937 | 2,776,095 | 2,776,095 |
| First next-song lookup | 7,145,910 | 7,311,166 | 560,255 |
| Combined | 15,665,847 | 10,087,261 | 3,336,350 |
| Repeat the lookup | 1,057 | 1,057 | 1,057 |

The host invoked the lookup explicitly after selection. The combined
count includes the reverse index work deferred in r45. The fixture
supplies storage, locks, the old queue release and the audio boundary.
The [d23 recording](KNOWN_ISSUES.md#performance-and-playback-limits)
does not establish when that lookup ran on the iPod.

All 330 queue comparisons with r44 matched, including allocation failures,
changed listeners and missing entries. The ID checks matched r45 on 168
arrays and preserved the fallback inputs at the 65,535-entry limit,
across inversions and for 12 other selectors. The logical OS grew by
112 bytes within the existing allocation. Only About changed among
2,257 resources. The frozen IPSW and ELF matched. A local patch rebuilt
the IPSW exactly and rejected r45 as input. An offline d23 installation
and rollback preserved the other images and restored the original bytes.

### 5.5G r45

```text
build/ipod55g-oemplus-r45-attempt-01/iPod_25.1.3-oemplus-r45.ipsw
SHA-256 7dd6d9efb78eef9f09f9e70b31bffe0f6f2f21077b10304c401aec5229d2cafc
OSOS SHA-256 0cb5563bad55613b6236c2de763e4fb31f93c66a2b59ba78f84fea19c8d0374b
```

r45 [copies ordinary Songs entries in small groups](../targets/ipod55g/README.md#r45-songs-queue-and-selected-row)
within Apple's existing allocation blocks. It checks the two stock
listeners, query and empty indexes before each group. Refills and live
callbacks still run through the native loop. The entire queue is ready
before playback. Selecting an unshuffled song can use its forward position
and leave reverse indexing until a caller requests it.

| Queue copy and selected position | r44 ARM instructions | r45 and r46 |
| --- | ---: | ---: |
| Songs, 11,013 rows, warm cache, ordered allocation | 8,516,461 | 2,772,799 |
| Songs, 11,013 rows, cold cache, mixed allocation | 11,171,390 | 2,816,899 |
| Album, 20 of 11,013 rows, warm cache | 289,476 | 289,127 |

This narrower test uses a live database owner on both sides, correcting
the placeholder in the earlier r44 fixture. Mixed allocation can move
2.27 million instructions of reverse indexing to a later request.
Neither comparison measures device time.

### 5.5G r44

```text
build/ipod55g-oemplus-r44-attempt-01/iPod_25.1.3-oemplus-r44.ipsw
SHA-256 67f9ddf81a6dc87d72b5560f77a7b87acbbda60881c488cbc28e3e1dfb3b441c
OSOS SHA-256 29db9d71166156f79e91961cb22d70a8b675eca579a9352f6de6f0a137ae7d0f
```

r44 reduces work during [queue construction](../targets/ipod55g/README.md#r44-song-opening)
and [listener delivery](../targets/ipod55g/README.md#shared-drawing-routines).
It keeps the full queue, selected entry and notifications. It has no d23
logging. Slide timing, display waits and playback controls are unchanged.

| Queue copy and selected entry lookup on the host | r43 ARM instructions | r44 ARM instructions |
| --- | ---: | ---: |
| Songs, 11,013 rows, cold cache and mixed allocation order | 11,762,099 | 11,193,412 |
| Songs, 11,013 rows, warm cache and ordered allocation | 9,107,170 | 8,538,483 |
| Album, 20 of 11,013 rows, warm cache | 609,192 | 289,512 |
| Album, 20 of 1,024 rows, cold cache | 336,574 | 335,771 |

These synthetic libraries match the row counts of the two [d23 openings](KNOWN_ISSUES.md#performance-and-playback-limits)
in the first three cases. The cache state and allocation order on the iPod
are unknown. The album shortcut helps when the query has already marked
excluded tracks. A cold query still evaluates each track.

All 192 queue comparisons preserved the selected entry, order, query
state and listener arguments. A callback that replaced the source order
and populated a destination index affected the next row as expected.
Another 150 cases covered sparse tables, metadata checks, shrinking lists
and cache resets. All 5,223 listener visits matched stock and r43 in 526
cases with live edits and nested notifications.

Only About changed among 2,257 resources. The logical OS grew by 560 bytes
within the existing allocation. The frozen IPSW and ELF matched. The
local patch reproduced the IPSW and rejected r43 as input. A simulated
d23 upgrade preserved the remaining firmware images, wrote nothing on
repeat installation and restored the entire test partition on rollback.

### 5.5G r43

```text
build/ipod55g-oemplus-r43-attempt-01/iPod_25.1.3-oemplus-r43.ipsw
SHA-256 854cbc25ba39ca97bcd5e17bc74662562629902de9a63f1735ee1cd2f7150923
OSOS SHA-256 84be702e85636a12c0d68294e9be786272d515f1ab7d608495b7971dca8757a4
```

r43 speeds up [text drawing and list notifications](../targets/ipod55g/README.md#shared-drawing-routines).
It uses precomputed shades for black text on white and checks the current
background before applying them. Wheel thresholds, popup behavior, slide
timing and display waits are unchanged. This build has no d22 logging.

| Host comparison | r42 ARM instructions | r43 ARM instructions |
| --- | ---: | ---: |
| Nine song titles | 443,079 | 314,949 |
| Six menu labels | 197,979 | 140,186 |
| Nine titles with highlight and overlay | 493,808 | 423,746 |
| Text across 57 simulated list updates | 21,480,503 | 16,213,077 |
| Repeated popup hide, 36 listener visits | 9,825 | 8,469 |

The list replay used the 57 movement requests from the [d22 trace](KNOWN_ISSUES.md#performance-and-playback-limits)
with sample titles and a simulated highlight. Measuring and drawing text
took 24.5% fewer instructions in total. Widths and pixels matched r42 in
all 67 examples, including seven partial redraws. This measures only the
text portion of a redraw. Device latency and frame rate remain unmeasured
on r43.

Additional comparisons covered 1,572 glyph masks, 480 memory boundary
cases, 411 listener groups, 20 wheel schedules and 144 display updates.
Frame pixels, transfer ranges
and wait counts matched r42. In 526 tests of callbacks that added or
removed listeners, including nested broadcasts, all 5,223 visits matched
stock and r42. The glyph, boundary, callback and popup hide tests also
passed on Unicorn's ARMv4T model.

Only About changed among 2,257 resources.
The logical OS grew by 1,488 bytes and its allocation by 2,048 bytes.
The frozen IPSW and ELF matched. The local patch reproduced the IPSW and
rejected r42 as input. A simulated upgrade from d22 required no write on
repeat installation and restored d22 exactly on rollback.

### 5.5G r42

```text
build/ipod55g-oemplus-r42-attempt-01/iPod_25.1.3-oemplus-r42.ipsw
SHA-256 e49af6adfcac257690581c04cb6bec6c6d9b4e75244a5402c64afea88706e8a9
OSOS SHA-256 6b20b8c9209ee53a010fb356a1f08b521450a6f9617de19d0bcc39bc349a76ae
```

r42 [reduces the work per row](../targets/ipod55g/README.md#shared-drawing-routines)
when a slide splits the screen unevenly. It also avoids entering the
disc gesture handler on ordinary list events. Display synchronization,
animation timing, queue creation and playback are unchanged.

| Host comparison | r41 ARM instructions | r42 ARM instructions |
| --- | ---: | ---: |
| Median forward slide step, 320 × 216 | 15,940 | 12,457 |
| Most expensive forward step, 320 × 216 | 21,326 | 12,563 |
| Album replay, including display callbacks | 53,642 | 48,494 |
| Songs replay, including display callbacks | 70,575 | 61,983 |
| 33 broadcasts to nine lists, one matching ID each | 34,749 | 31,779 |

The first two rows sample each millisecond from 0 through 300 with
display services supplied. Across both directions and both clip heights,
all 1,204 frames matched r41 and every sample executed fewer instructions.
The two replays use [r41's sample times](#55g-r41) and an idle display.
The host supplies I/O. These counts exclude the work before the slide
and cannot predict panel frame rate. See the
[timing analysis](KNOWN_ISSUES.md#performance-and-playback-limits).

The checks also compared 1,204 repaints, 1,333 copy cases, 144 simulated
display updates and 411 listener groups. The logical OS grew by 240 bytes
within the existing allocation. Only About changed among 2,257 resources.
The frozen IPSW and ELF matched. The local patch reproduced the IPSW
and rejected r41 as input. A simulated upgrade from r41 preserved the
firmware suffix, a repeat required no write and rollback restored r41.

### 5.5G r41

```text
build/ipod55g-oemplus-r41-attempt-02/iPod_25.1.3-oemplus-r41.ipsw
SHA-256 bc3c4398107ca5a951638ca105fd1cb2dcea66653c1d0d7ab0b8b90d24508ed0
OSOS SHA-256 d3cebfaf3231799984dc5af6340ec2729939d8268c5ade49ecd57011ad3bd417
```

r41 keeps r40's queue changes. During a normal horizontal slide, an
intervening window update now [draws the current position](../targets/ipod55g/README.md#shared-drawing-routines)
on Apple's easing curve. The animation timer still handles progress and
completion. The shared RAM copy routine also does less work per row.

The user reported a substantial improvement with r41. Device timings for
the pause before the slide and the slide itself remain unmeasured on r41.

The host replay used the times of the draws in the [d21 recording](KNOWN_ISSUES.md#performance-and-playback-limits).
Each opening gained an early 16-pixel step at an existing repaint. Later
frames matched r40. Counts cover the sampled draws and native display
callbacks with an idle display. They exclude playback setup and physical
transfer time. The host supplied synchronization and hardware services.

| Replay | r40 → r41 slide positions in pixels | r40 ARM instructions | r41 ARM instructions |
| --- | --- | ---: | ---: |
| Album | 0, 0, 82, 320 → 0, 16, 82, 320 | 90,417 | 53,642 |
| Songs | 0, 0, 82, 138, 320 → 0, 16, 82, 138, 320 | 115,118 | 70,575 |

Across 144 simulated updates, transfer ranges and wait counts matched
r40. The pixel checks covered 1,204 timer frames, 1,204 repaints and 918
copy layouts. Interleaving 3,684 screen repairs with 375 timer events
preserved progress and completion across clock rollover.
The first build advanced the slide but increased the work
of that repaint. Use attempt 02 with the faster row copy.

Only About changed among 2,257 resources. The logical OS grew by 592
bytes, requiring one more 2,048-byte sector. The frozen IPSW and ELF
matched. The local web patch reproduced the IPSW and rejected r40 as
input. All 83 offline installer tests passed. Simulated upgrades from
r38, r40 and d21 preserved the firmware suffix, recognized a repeat
installation and rolled back successfully.

### 5.5G r40

```text
build/ipod55g-oemplus-r40-attempt-03/iPod_25.1.3-oemplus-r40.ipsw
SHA-256 1cfbb64643c991c5035461a09332fbfca0fc23b2a91a791806536fe2fa762701
OSOS SHA-256 8fe3c3e21b6b7ac4f7e7c9fc4343766f8a3e7417908bcaa9a82f9982d161dbce
```

r40 includes r39 and reduces [queue construction and lookup work](../targets/ipod55g/README.md#r40-queue-copying-and-selection).
The host comparison runs the filtered copy and selected-row lookup together.
It includes the fixed-slot allocator, both queue listeners and the reverse
index. The heap, locks and library data are supplied. Cold and warm refer
to the query results on the entries. Mixed blocks model a fragmented pool.
The same comparison against r38 gave identical baseline counts.

| Copy and locate | r39 ARM instructions | r40 ARM instructions | Reduction |
| --- | ---: | ---: | ---: |
| 4,096 songs, cold, mixed blocks | 4,784,516 | 4,172,428 | 12.8% |
| 1,024 songs, cold, ordered blocks | 1,020,488 | 849,393 | 16.8% |
| 1,024 songs, warm, mixed blocks | 1,099,189 | 952,221 | 13.4% |
| 16 album tracks from 1,024 entries, cold | 338,913 | 336,574 | 0.7% |
| Same album, warm | 73,377 | 66,942 | 8.8% |

Queue contents, selection, listener arguments and both index tables matched.
The reverse index also mapped every row in a 65,535-entry shuffle.
All 1,204 slide samples matched r39 at the same animation times. Only
the About string changed among 2,257 resources. The logical image grew
800 bytes and fits the same disk allocation. The frozen archive and ELF
matched. The local web patch reproduced the IPSW and rejected r38 as input.
All 82 offline installer tests passed. Disposable disks covered installation,
repeat detection and rollback from r38 and d21.

Attempt 01 added work to a cold album filter. Attempt 02 corrected it,
but the staged tests looked for stock images under the staging directory.
Attempt 03 reproduced the same IPSW and ELF from the repository. Use its
receipts. See [the d21 recording](KNOWN_ISSUES.md#performance-and-playback-limits)
for the separate playback and slide delays that still need device timing.

### 5.5G r39

```text
build/ipod55g-oemplus-r39-attempt-01/iPod_25.1.3-oemplus-r39.ipsw
SHA-256 40f30cd631ec84bf922b1f976891434e178bbeb78dddf6663ed88731c245ed38
OSOS SHA-256 6d7e4b3ea41ebb5051cf8004f23dd6f99619d05d144fb11e6a66f9c010c24480
```

The [d21 capture](KNOWN_ISSUES.md#performance-and-playback-limits) counted
1,775 and 2,210 list property deliveries during the two selection handlers.
Further bursts of 297 and 372 occurred before animation. r39 keeps r38's
queue and playback code and shortens the [list handler](../targets/ipod55g/README.md#shared-drawing-routines)
when neither the primary nor the visibility binding can match the event.
There is no recorder in r39.

| Synthetic delivery, no matching IDs | r38 instructions | r39 instructions |
| --- | ---: | ---: |
| 33 broadcasts to 9 lists | 43,758 | 33,066 |
| 31 broadcasts to 12 lists | 51,429 | 38,037 |

With one matching ID per broadcast the same fixtures used 20.9% and
23.2% fewer instructions. Matching IDs pay for the check before native
delivery. With all 12 IDs matching, a synthetic broadcast took 6.2% more
instructions. The log does not identify the device's actual mix of IDs.
Device latency remains unverified.

Across 69,376 cases covering all 16-bit IDs, r39 and r38 agreed on rejection
or the first native action. Delivery matched across 242 combinations of
local and remote tasks up to the task-send boundary. Popup pixels and
1,204 sampled slide frames matched. The 72-byte helper fits within the
existing OS allocation. Only the About string changed among 2,257 resources.
The frozen rebuild reproduced the archive and ELF. The local web patch
reproduced r39 from stock and rejected r38 as input. All 81 offline
installer tests passed. Disposable disk tests verified installation,
repeat detection and rollback from r38 and d21.

### 5.5G r38

```text
build/ipod55g-oemplus-r38-attempt-01/iPod_25.1.3-oemplus-r38.ipsw
SHA-256 69a4ebd60fdbe22af23b1ede64edb664bdcc2999118194a193899c8be87f7e38
OSOS SHA-256 9a9eb92345a70d7180a293d834e154b3c65c66b596de7cf487c8e50e125355ce
```

r38 keeps r37's drawing changes and speeds up [playback queue creation](../targets/ipod55g/README.md#r38-playback-queue-construction)
before Now Playing opens. It reads an existing sort table directly, skips a
redundant position check on append and shortens listener dispatch. Each
insertion still invalidates the sort indexes and sends the native event.

| Native queue copy | r37 instructions | r38 instructions | Reduction |
| --- | ---: | ---: | ---: |
| 16 songs | 12,673 | 11,137 | 12.1% |
| 256 songs, cached query results | 190,497 | 165,921 | 12.9% |
| 2,048 songs | 1,617,953 | 1,421,345 | 12.2% |
| 16-track album filtered from 2,048 songs | 725,569 | 661,041 | 8.9% |
| Same album, cached query results | 194,817 | 130,289 | 33.1% |

Both the database and query listeners ran. The album fixture selected track
nine. Source selectors 1 and 6 gave identical counts. The cached runs
evaluated the query once before measurement. The earlier query-only fixture
fell from 1,482,785 to 1,327,137 instructions for 2,048 songs. The host
supplied allocation, storage and database publication. These counts exclude
decoding, rendering and device scheduling.

Order, selected entry, records and callback arguments matched r37 across
144 combinations of sort order, filters, allocation failure and query cache
state. When a callback replaced the source order and populated a destination
index, the next iteration used the new order and released the index once.
All 1,204 sampled slide frames matched r37. The helpers add 432 bytes within
the existing OS allocation. Only About changed among 2,257 resources.

The frozen rebuild reproduced the archive and ELF exactly. The local web
patch produced the same archive from stock and rejected r37 as input.
All 79 offline installer tests passed. Disposable disk images verified
backup, installation, readback, a read-only repeat and rollback from r37,
d19 and d20. The installer verified r38 on the device. The user reported
faster navigation in some lists and a persistent pause and choppy slide
when opening a song.

### 5.5G r37

```text
build/ipod55g-oemplus-r37-attempt-01/iPod_25.1.3-oemplus-r37.ipsw
SHA-256 275895096d8dde6c8055887e04734a623cd583e69060465162e815eb65d34154
OSOS SHA-256 e321cba8e9981e9ef7bbeab6ab2f1d94609ce49ae10fd5fdc6f6abc6e364df8b
```

r37 combines the listener lookup tested in d20 with
[batched background fills](../targets/ipod55g/README.md#shared-drawing-routines).
It has no recorder. A window update clears its dirty area before drawing
the transition again. Suppressing that second draw in a host test left
the cleared area blank, so r37 keeps both operations.

| Work in a native ARM fixture | r36 instructions | r37 instructions |
| --- | ---: | ---: |
| Clear the 320 × 216 area below the title | 141,142 | 17,391 |
| Clear and redraw that area at the start of a slide | 162,604 | 38,853 |
| Deliver 71 property changes to six list widgets | 117,221 | 70,503 |

The redraw includes the clear. The widget count and keys are synthetic.
The host supplies the dirty region, surrounding widget hierarchy and
hardware boundaries. The [device trace](KNOWN_ISSUES.md#performance-and-playback-limits)
does not establish the speedup when opening a song.

All 1,278 fill cases matched r36 in pixels and framebuffer access order.
All 1,204 sampled slide frames matched in both directions. Delivery matched
in 242 local and cross-task cases through the task-send boundary. Only
the About revision changed among 2,257 resources. The two routines added
336 bytes without increasing the allocated OS size. The archive and ELF
rebuilt exactly. The local web patch test reproduced r37 from stock and
rejected r36 as input. All 78 offline installer tests passed. Disposable
disk tests verified installs from r36, d19 and d20, a repeat without a
write and rollback to each.

### 5.5G r36

```text
build/ipod55g-oemplus-r36-attempt-01/iPod_25.1.3-oemplus-r36.ipsw
SHA-256 cc14214b6b6ae07be5ea8c1e039428ef8985c6a981d44c6625a74a5f4647a3ad
OSOS SHA-256 e0aca07aeb82c0f6fcb79259c0ccd02090d44ea51a95c9702f745998e4786038
```

r36 speeds up [cached artwork and bitmap drawing](../targets/ipod55g/README.md#shared-drawing-routines).
The native artwork loader, cache and playback logic are unchanged. The
following measurements include the cached lookup and the native Draw widget
with synthetic artwork at two horizontal positions.

| Artwork view | X | r35 ARM instructions | r36 ARM instructions |
| --- | ---: | ---: | ---: |
| 100 × 100, combined with background | 8 | 37,608 | 12,943 |
| 100 × 100, combined with background | 9 | 179,190 | 25,127 |
| 200 × 200, combined with background | 60 | 144,112 | 48,147 |
| 200 × 200, combined with background | 61 | 697,294 | 95,931 |
| 200 × 200, direct copy | 60 | 115,303 | 13,764 |
| 200 × 200, direct copy | 61 | 654,881 | 142,940 |

All 450 artwork widget draws, 520 direct draws, 372 embedded bitmap
placements and 1,204 transition frames matched r35 pixel for pixel.
Of the embedded placements, 166 used fewer instructions and 206 were
unchanged. The three label batches and three Quick Scroll samples retained
their instruction counts. Some small or overlapping transfers needed up
to 15 additional instructions to select the original loop. These host
tests exclude disk latency, LCD transfer and device scheduling.

The frozen rebuild reproduced the archive and ELF exactly. The web patcher
recreated the candidate from stock and rejected r35 as input. The OSOS
grew by one 2,048-byte sector. Only the About version string changed
among the 2,257 resources.

All 75 offline installer tests passed. Upgrades from stock, r19 and
r25–r35 preserved the native firmware suffix. The private installer
upgraded a disposable disk image from r35 to r36,
verified the backup and readback, skipped a repeat write and restored the
allocated r35 firmware on rollback. The partition map and sample music
data stayed intact. A later device install verified r36. The user still
reported [choppy transitions into Now Playing](KNOWN_ISSUES.md#performance-and-playback-limits).

### 5.5G UI timing diagnostics

d19 adds timing markers to r36. Its first device capture retained three
Back transitions and lost the song selections when the UI buffer wrapped.
d20 counts repeated list property events, doubles the UI buffer and tests
a faster lookup in the shared widget dispatcher. Both builds are local
diagnostics. The release package check rejects their extra hooks.

The d20 frozen rebuild reproduced the archive and ELF. On the host, 268
packaged feature tests and 24 alarm tests passed, one legacy test was
skipped and the native memory arena matched stock. Disposable disk tests
verified upgrades from d19 and r36, repeat detection and rollback to each.
The effect on device timing is unverified.

d21 is a local timing build based on r38. It caps incidental events per
selection so later list activity cannot erase the last four song starts.
It separates queue setup and copying, the playback call, the view request
and slide progress. The recorder saves after three seconds paused. It
stores no track names, song identifiers or media paths.

The installer verified d21 on the device. Two identical reads of the log
contained both [song openings](KNOWN_ISSUES.md#performance-and-playback-limits),
with 474 UI records, six engine events and eight artwork events. None of
the three buffers wrapped.

The d21 archive and ELF rebuilt exactly. The host ran 274 feature tests
and 24 alarm tests successfully, with one legacy skip and an unchanged
native heap. A synthetic load retained all four song starts. At the same
supplied deadlines, r38 and d21 drew identical frames. Recording added
2.3–2.4% to the isolated animation instruction count. Physical display
timing and overhead on the device remain unmeasured.

d22 is a local diagnostic based on r42. It times wheel
delivery, list movement, painting, display locks, pixel transfers and
the update worker. The rolling log saves after three seconds paused.
It cannot observe the physical panel refresh. The [host tests](KNOWN_ISSUES.md#performance-and-playback-limits)
matched r42 on 20 wheel input schedules and 144 frames. The archive
and ELF rebuilt exactly. The host passed 284 feature tests, 24 alarm
tests and the memory arena check, with one legacy skip. The production
verifier rejects the diagnostic hooks. Recording added 11–12% to ARM
instruction counts for simulated slides with display callbacks. This
does not predict elapsed time on the device.

Two identical reads of the [d22 device log](KNOWN_ISSUES.md#performance-and-playback-limits)
retained 4,096 UI records, 256 display worker records and two engine
events. Both rolling buffers wrapped. The surviving UI trace includes
one song selection and the preceding 88 wheel events. Device timing
for the production r42 image remains unverified.

d23 is a local diagnostic based on r43. It separates queue construction,
cache probes, loading, player notifications and Now Playing refresh.
It also records directed message handlers and slide displacement before
display submission. This lets the reader distinguish the first moving
repaint from the first timer step.

The frozen archive and ELF matched. The host passed 288 packaged feature
tests with one legacy skip, 24 alarm tests and the memory arena check.
All 93 timing hooks preserved the tested register and stack state.
Frames, transfers and wait counts matched r43 on 144 updates. Tracing
added 4.7–4.9% to the isolated slide instruction count. Two matching reads
of the [d23 device log](KNOWN_ISSUES.md#performance-and-playback-limits)
retained 781 UI records, four engine events and eight display worker
records without wrapping. Device tracing overhead remains unmeasured.

d24 is a private diagnostic based on r46. It records the Music event
and refresh caller, times each of the two bitmap notifications and
distinguishes the two list updates. It also separates drawing setup,
each half of the slide, waiting for the display channel and submitting
the transfer. It retains Apple's 30 ms timer and every notification.
See the [d23 and d24 timings](KNOWN_ISSUES.md#performance-and-playback-limits).

The frozen archive and ELF matched. The host passed 291 feature tests
with one legacy skip, 24 alarm tests and the memory arena check. All
118 hooks preserved the tested registers, flags and stack. Frame data,
transfers and wait counts matched r46 on 144 simulated updates. The
reader identified a 200 ms delay injected separately into each of six
stages. Tracing the 114-pixel step with a busy display channel added
1,471 instructions to 13,539 on the host. Device overhead is unknown.

### 5.5G r35

```text
build/ipod55g-oemplus-r35-attempt-01/iPod_25.1.3-oemplus-r35.ipsw
SHA-256 966596debcca7b1794a7a94d83c973c2862db2a3fe4ce5e9333865734593afe7
OSOS SHA-256 2e40a64bbafa425c8a52322add35d265952e9452fa93256417db19b17d8323ac
```

r35 accelerates [bitmap drawing and text](../targets/ipod55g/README.md#shared-drawing-routines).
The native menu transition keeps its 300 ms curve. Its 11 sampled instruction
counts and all 1,204 sampled framebuffers matched r34.

| Emulated drawing sample | r34 ARM instructions | r35 ARM instructions |
| --- | ---: | ---: |
| Six main menu labels | 267,375 | 197,979 |
| Six Settings labels | 231,958 | 170,128 |
| Nine song titles | 594,848 | 443,079 |
| Quick Scroll popup showing 10 | 1,461,704 | 309,949 |
| Embedded 320 × 24 RGB565 bitmap | 21,312 | 2,720 |
| Embedded 142 × 142 RGB565 bitmap | 60,892 | 7,106 |

The text samples use cached black glyphs on a white background. The popup
sample includes its translucent background and number. Across the 250 RGB565
and 117 ARGB4444 resource IDs, all 372 tested draws matched r34 pixel for
pixel. The wider images required a second placement. Of those draws, 204
used fewer instructions and 168 were unchanged. Additional tests covered
262,144 blended pixels, 400 clipped bitmap placements and 1,800 randomized
glyph samples. These measurements exclude LCD transfer and scheduling.

The local patch reproduced the candidate from stock and rejected r34 as
an input. All 74 offline installer tests passed. Upgrades from stock, r19
and r25–r34 preserved the native firmware suffix. A repeat install required
no writes and each rollback restored the previous firmware content.

### 5.5G r34

```text
build/ipod55g-oemplus-r34-attempt-01/iPod_25.1.3-oemplus-r34.ipsw
SHA-256 15f6a1a83b91cdb23f401d52ea4cb22608baa9216a7ca53d207307e261770938
OSOS SHA-256 a71ad3e5abf3cd136ef291fb8e6ab97e88afd54dbd2d762ac4dfa552f3aeb4cb
```

r34 speeds up [shared drawing routines](../targets/ipod55g/README.md#shared-drawing-routines).
The only resource content change from r33 is the About version. The native
timer, easing and compositor are unchanged.

| Emulated drawing sample | r33 ARM instructions | r34 ARM instructions |
| --- | ---: | ---: |
| Slide midpoint below the title bar | 204,601 | 24,533 |
| Six main menu labels | 389,567 | 267,375 |
| Six Settings labels | 339,994 | 231,958 |
| Nine song titles | 872,971 | 594,848 |
| Quick Scroll popup showing 10 | 1,765,406 | 1,461,704 |

Label samples measure cached text with the same stock font and style.
The slide comparison sampled each millisecond of the 300 ms curve in
both directions, with and without the title bar. All 1,204 framebuffers
matched r33. Checks also matched 6,750 row copies, 1,600 clipped rectangle
copies, 1,500 randomized two-row glyph samples, all RGB565 inputs and all
65,536 combinations of alpha and opacity. Physical frame rate remains
unmeasured.

The local patch reproduced the IPSW and rejected a different stock model.
All 73 offline installer tests passed. Upgrades from stock, r19 and r25–r33
preserved the native firmware suffix. Repeating the install made no writes,
and each downgrade restored the original firmware content.

### Earlier 5.5G preview checks

All r26–r40 archives rebuilt exactly. Counts exclude one legacy read-ahead
test per build. Each run includes 24 alarm tests and a memory arena check.
The [timing diagnostics](#55g-ui-timing-diagnostics) have separate receipts.

| Revision | Passed | Coverage and observations |
| --- | ---: | --- |
| [r40](#55g-r40) | 389 | Queue copying and selected-entry lookup |
| [r39](#55g-r39) | 383 | List property dispatch |
| [r38](#55g-r38) | 379 | Installation verified. Some lists felt faster but song selection still stuttered. |
| [r37](#55g-r37) | 375 | Background clearing and widget notifications |
| [r36](#55g-r36) | 370 | Installation verified. Cached cover drawing and shifted copies. |
| [r35](#55g-r35) | 364 | Glyphs and bitmap blending. Improved responsiveness reported. |
| [r34](#55g-r34) | 356 | Screen copies and glyph drawing. Faster navigation reported. |
| r33 | 348 | End of Disc, multi-digit and missing disc numbers, album changes, skips, Shuffle, queue end and stopped selection. The eight earlier picker rows and scripts match r32. |
| r32 | 345 | Full Track and Album labels, timed minutes restored. Scripts match r31. About is the only changed resource. |
| r31 | 344 | Recently Added first and last rows, stale IDs, Music and Home entry points, Play, On-The-Go, Back and persistence. |
| [r30](#55g-r30) | 337 | Opening Albums and selecting an album |
| r29 | 331 | Sleep indicator and stopped selection of the next song. A finished queue clears with Repeat off. |
| r28 | 328 | Playing Next refreshes the row count and uses a fixed title. Both timer pickers gain End of Track and End of Album. Indicator and wake problems reported. |
| r27 | 320 | [Playing Next](../targets/ipod55g/README.md#playing-next-and-shortcut-selection), Browse Album selection, backlight and Pomodoro. Playing Next opened blank on hardware. |
| r26 | 308 | [On-The-Go edits](../targets/ipod55g/README.md#actual-queue-on-the-go-contracts) recheck the playing entry after an index rebuild, including duplicate tracks. Cached Actions entry fell from 210 to 170 host instructions. |

The r25 read-ahead and disk hold logic stayed in place. The OS grew by
6,144 bytes in r27 and 4,096 in r28. Local patches reproduced the r26–r33
archives. Offline upgrade and rollback tests for r31–r33 covered stock,
r19 and every build from r25 to the preceding revision.

<details>
<summary>Local archives and checksums, r31–r33</summary>

```text
build/ipod55g-oemplus-r33-attempt-01/iPod_25.1.3-oemplus-r33.ipsw
SHA-256 5acbc921bd6f33beb9e6be114e45073677243267c8ab2a5891b9f74ccba8db61
OSOS SHA-256 0690263193d9923a6b515935a48a47c4e00b27b27a7f72d6c50fe0223934a81b

build/ipod55g-oemplus-r32-attempt-01/iPod_25.1.3-oemplus-r32.ipsw
SHA-256 a610f70848adfce492b1147169ea7783ae42439f31a24a48dcc0f72f010995ca
OSOS SHA-256 67f274179fd00d9d1e7f19ef745c87373c688369240ca62b58240ef9d5d20bfb

build/ipod55g-oemplus-r31-attempt-09/iPod_25.1.3-oemplus-r31.ipsw
SHA-256 f74938592612fe8da4813da4c8106afa0283e22c7dcb0b33f82a475d1201ed57
OSOS SHA-256 391e3e90c35d09a2c1c9380d629bd49c0de4bef9ef42b47f94d7b4d0dca7a023
```

</details>

<details>
<summary>Local archives and checksums, r26–r29</summary>

```text
build/ipod55g-oemplus-r29-attempt-02/iPod_25.1.3-oemplus-r29.ipsw
SHA-256 2ebe8d4655cba69805437a9459368edb4eb142b78adcaba65d6a960028a4a9cb
OSOS SHA-256 8ba7325bee1c2e6a763c66bb6f2e67a8d2af09a0a678be4fe91bfe1f5abed701

build/ipod55g-oemplus-r28-attempt-01/iPod_25.1.3-oemplus-r28.ipsw
SHA-256 478f3fc13c41d76733ede50a3dcd8da3b9615fc4b45e06d4081ec364670dca43
OSOS SHA-256 75dc1344f20b17f7d5bbe878e60656b376e5ad096598cfe3c26bae5b13898d4d

build/ipod55g-oemplus-r27-attempt-01/iPod_25.1.3-oemplus-r27.ipsw
SHA-256 8d3b732a2b68f01add29f1f006d57f76555b71cdc6d3becc828758e16fe3320d
OSOS SHA-256 4c60c0253b4b300a163d19def67a45454c1b65ae477390ce2a5cab2aebf4313a

build/ipod55g-oemplus-r26-attempt-03/iPod_25.1.3-oemplus-r26.ipsw
SHA-256 62c1b389b0b6f98266721e9756665067acd47daeb3d59f57ec609ef97ea4d6b7
OSOS SHA-256 bb70ee4328756156846f891f28c621f74f9adb76a68e589a5e9e73959508d165
```

</details>

### 5.5G r30

```text
build/ipod55g-oemplus-r30-attempt-02/iPod_25.1.3-oemplus-r30.ipsw
SHA-256 59f6764c3c3e0bdf2481acabd5270ddb58b9c7f4fe7286d91ea3baf6ed2bacfb
OSOS SHA-256 6ae1fb347b0f6bdaee8bb48deb075e4327852bca07589943cc6804abdbf8974f
```

r30 reduces repeated title comparisons when opening Albums and when
selecting an album. Use attempt 02 for both changes. Attempt 01 tested
only the second transition. The published patch remains r25.

The same 1,200-track fixture with 120 mixed-language album titles ran
the native menu scripts on both packages. The figures count ARM
instructions through activation. The playlist was already sorted and
storage and display services were supplied.

| Transition | r29 | r30 |
| --- | ---: | ---: |
| Music → Albums | 1,139,320 | 468,725 |
| Album → Songs, separate storage IDs | 557,813 | 379,283 |
| Album → Songs, shared storage IDs | 557,813 | 217,391 |

The selected tracks and order matched stock. The OS grew by 2,048 bytes.
Local checks cover patch reconstruction, wrong-input rejection and offline
installer round trips including r29. Hardware timing remains unmeasured.

### 5.5G r25

```text
build/ipod55g-oemplus-r25-attempt-10/iPod_25.1.3-oemplus-r25.ipsw
SHA-256 5b63710d728d5bd34648e66f5ed859a0b60f4ad38b1c93d809187b15ea87f41f
OSOS SHA-256 6b92848c728a68b361367f55b55a70399e48faad492021046e08a9f063e106ef
```

The user flashed r25 on 2026-12-04 and reports that it boots; playback and
features on it are not yet reported. It is r24 with three changes to the read-ahead and
one to the stock slide, in `read_ahead_skip.c`, and two in
`handover_hold.c`: one to the disk hold and a new answer to the native
start gate.

It keeps the head of an MP4 that was started from a head and a window. The
d09 and d11 logs show a read of about half a second from a stopped disk in
the middle of every such track, followed by a reload of the whole cache.
The stock parser asks the cache to keep `moov`, which holds the sample
tables; that works for one range from byte 0 and fails for a head and a
window, and r23 and r24 then removed the head. r25 turns the head into the
node the stock code leaves for a kept `moov`, so the tables stay in memory
for the track at the cost of one cache block. See
[r25 keeps an MP4 head](../targets/ipod55g/README.md#r25-keeps-an-mp4-head).

It applies the art skip to a track the user starts, not only to a following
track. Stock loads such a track from byte 0 and the parser then keeps
`moov`, art included, for the track's life: six of the twelve cache blocks
for the reported album's files, which left the d11 log's first track
refilling every 48 s and its successor with one block. The hook moved from
native `0x1153d4`'s request for the whole file to its prefix request, which
both kinds of load pass through. See
[r25 skips the art for a track about to play](../targets/ipod55g/README.md#r25-skips-the-art-for-a-track-about-to-play).

It applies the art skip to a file that starts with an ID3v2 tag, which is
where an MP3 carries its art. The native MP3 start reads the tag's ten-byte
header and then the audio, so the head is 256 KiB and the window starts
just before the audio. 79 of the reporting unit's 2,575 MP3 files qualify.
See
[r25 read-ahead skips an ID3 tag](../targets/ipod55g/README.md#r25-read-ahead-skips-an-id3-tag).

The hold casts no vote when the cache already holds what the next start
reads: the first 256 KiB and 512 KiB from the audio offset, which it takes
from those cached bytes for an MP4 with `moov` first and for an ID3v2 tag.
r22 to r24 voted unless the whole file was loaded, which powered the disk
for about seven seconds around nearly every change; in the d11 log two of
the three voted changes then read nothing from the disk. Other layouts and
anything not loaded keep the vote, and so does an entry the native start
routine will not reuse, such as a track about to follow itself. See
[r25 votes only when the start is not cached](../targets/ipod55g/README.md#r25-votes-only-when-the-start-is-not-cached).

The native start routine reuses a cached entry only while its first range
starts at byte 0, which the art skip ends a moment after a start; r23 and
r24 therefore reloaded an art-heavy track from the disk when it was started
again in its first minute, where stock plays it from memory. r25 answers
that gate's lookup with the kept head while the cache still holds what a
start reads, and keeps an ID3 head for the same purpose. See the start gate
under
[r25 keeps an MP4 head](../targets/ipod55g/README.md#r25-keeps-an-mp4-head).

The stock slide reads a register on one path before setting it: with the
wanted position inside a fully loaded range and no block to free, it moves
the range to whatever its caller left there and reloads it. The d11 log has
one case. The hook that already hands that routine its range now also sets
the register to the range's offset, so that pass changes nothing. See
[r25 gives the slide its missing value](../targets/ipod55g/README.md#r25-gives-the-slide-its-missing-value).

The run passed 301 native/package checks and all frozen sources reproduce
the archive and ELF exactly. They include stock `0xb08d4` sliding a window
past a kept head in its three cases, the stock cache read `0x2038b0`
serving a table read from the kept head, native `0x1153d4` loading a track
about to play through the hook, the stock MP3 header routine executing on
tagged files, and the hold and read-ahead suites, which still pass on the
retained r22, r23 and r24 packages
(`build/ipod55g-r25-slide-fix-01/suites-on-retained-packages.log`).
`verify_package.py` accepts each revision's hold and read-ahead only under
its own label. Earlier attempts were never flashed: `attempt-01` has r24's
hold (286 checks, with diagnostic d12), `attempt-02` has the hook at the
request for the whole file (290 checks, with d13), and `attempt-03` and
`attempt-04` are one archive (293 checks, with d14) from before a second
review. That review found two native routines that read an entry's first
range without the hook, the start gate `0x87b94` and the reclaim
`0x112a5c`; both are now traced, pinned and tested, the hold follows the
gate, and a head the reclaim has altered is removed. See
[r25 keeps an MP4 head](../targets/ipod55g/README.md#r25-keeps-an-mp4-head).
`attempt-05` is that form without the reuse gate (296 checks, with d15).
`attempt-06` to `attempt-08` are one archive: 06 was built before a test
was added, and 07's release run failed one tooling test that expected an
older rejection message for a mislabelled build
(`build/ipod55g-oemplus-r25-attempt-07/`); `attempt-09` is the same
archive again after a third review, which found only the two recorder
faults fixed in d17. They lack the slide's register (298 checks, with d16
and d17). The private installer refuses attempts 01 to 09 and d12 to d17
as sources and recognizes them if installed. r25 boots on the reporting
unit; none of its changes has been observed there, since the release
writes no log. Diagnostic d18 is r25 with the recorder. The private
installer accepts r25 and d18 over stock, r19, r24 and d11, with a return
to r24, r23, r20 or r19. No r25 patch has been built or published.

### 5.5G r24

```text
build/ipod55g-oemplus-r24-attempt-03/iPod_25.1.3-oemplus-r24.ipsw
SHA-256 79c8b5235a333de99bdb3a596deb4ef33f129976d870ab76f0b231709dfc731d
OSOS SHA-256 0ae4c346b0c2769752956815251642b7a9bc7a5c4af749a9a384ca919867609f
```

r24 has been flashed only as diagnostic d11. It is r23 with one change to the disk hold and one
to the read-ahead. The
receiver of the hold's two power messages has now been traced: a task that
keeps one held flag and one release time per client, where a later timed
message replaces an earlier one. The native loader uses the same client, so
a loader pass in a track's last seconds would replace r22's five-second
release with its own 500 ms. r24 therefore casts the vote on every position
check inside the last three seconds, about twice a second, where r22 and r23
cast it once per track. The routine is 48 bytes shorter and keeps no state.
The open exception recorded for r22 is closed; see
[the power vote](../targets/ipod55g/README.md#the-power-vote).

The read-ahead now asks the cache for its free count before it opens the
next file. r23 opened the file and read its box headers first, with the
cache lock held, even when no block was free and nothing could be requested;
the d09 log shows ten such passes in its first 440 s. With nothing free r24
makes the stock request at once. Everything else in the read-ahead is r23's.

The run passed 277 native/package checks and all frozen sources reproduce
the archive and ELF exactly. Those now include the native power task
executing on the hold's messages. `attempt-01` and `attempt-02` are an
earlier r24 with only the hold change (272 and 276 checks); a second review
asked for the pool check, and found that the hold and read-ahead suites as
then written failed on the retained r22 and r23 packages. Those suites now
pass on r22, r23 and r24, and `verify_package.py` accepts each revision only
in its own form. Neither earlier attempt was flashed; the private installer
refuses them and diagnostic d10 built from them as sources, and recognizes
them if installed. r23's device evidence is diagnostic d09's log. r24's is
diagnostic d11's: four clean changes, the vote repeated before each change
that needed it, and no file opened on a pass without a free block; see the
[seventh device log](../targets/ipod55g/README.md#seventh-device-log). The
r24 release archive itself has not been flashed. The
private installer accepts r24 and d11 over stock, r19, r20, r23 and d09,
with a return to r23, r20 or r19. No r24 patch has been built or published.

### 5.5G r23

```text
build/ipod55g-oemplus-r23-attempt-04/iPod_25.1.3-oemplus-r23.ipsw
SHA-256 ac587fd7193cb60a838c732ab7725c77c76cd8849b997eed1b63128cf79d1be5
OSOS SHA-256 2fe00726b2283d3596e65cf3bc60912385f45a89098458c3c2f022e8d4bd7b4d
```

r23 has not been flashed as a release; diagnostic d09 is r23 with the
recorder and has run on the device. It is r22 plus a read-ahead that does not spend
the cache on embedded cover art. The cache on the reporting unit is twelve
512 KiB blocks, the read-ahead for the next track gets the blocks free at
that moment, and the stock request fills them from byte 0: with 2.75 MB of
art ahead of the audio and five blocks free, none of the audio is in memory
when the track starts. For an MP4 with its metadata first and at least 1 MiB
of `udta` to skip, r23 requests the head of the file and a window that
starts at the audio. It replaces two native calls and adds 1,472 code bytes
and no state; other files and the playing track's own requests are stock.
See
[r23 read-ahead skips embedded art](../targets/ipod55g/README.md#r23-read-ahead-skips-embedded-art).

The run passed 269 native/package checks and all frozen sources reproduce
the archive and ELF exactly. Those include the native allocator and range
list executing on a twelve-block pool, where the stock request holds no
audio and r23's does. `attempt-01` to `attempt-03` are an earlier,
different r23: a review against the stock code found that it freed the head
range under one of the two locks the loader needs, let the stock slide act
on the head, and skipped a stock refusal rule. It was never flashed and the
private installer refuses it, along with diagnostic d08 built from it.
How the stock loader, parser and window slide behave with the two ranges is
not shown by any host test; diagnostic d09, which is r23 plus the recorder,
ran on the device and its log shows them working
([sixth device log](../targets/ipod55g/README.md#sixth-device-log)). The private installer accepts r23 over stock,
r19, r20, r22 and the diagnostic builds, with a return to r20 or r19.

### 5.5G r22

```text
build/ipod55g-oemplus-r22-attempt-03/iPod_25.1.3-oemplus-r22.ipsw
SHA-256 ea8c98a8040f2d908054db6895d98f313a4607fedf2cf3d4afaa41136aaf5c8b
OSOS SHA-256 bc8b8668a85ae33f24ac5ed331df7577f955b51eb53d9322f1444863237fe683
```

r22 has not been flashed. It is r20 plus one change for the gaps between
tracks of continuous albums. The fifth device log shows a late start is one
458 ms read from a switched-off disk: the read-ahead had loaded only a prefix
of the next file, and the first audio lay beyond it. In the last three
seconds of a track whose successor is not completely in memory, r22 sends
the loader client's native disk-power message with a five-second release, so
the disk is powered across the change. It replaces one native call with a
wrapper that still makes that call, and adds 392 code bytes and one word of
state. Its reading of those power messages was untraced when it was built;
the receiver has since been traced and matches it, see
[r22 disk hold](../targets/ipod55g/README.md#r22-disk-hold). r23 carries the
same hold and r24 casts it on every check.

The run passed 251 native/package checks and all frozen sources reproduce the
archive and ELF exactly. `attempt-01` and `attempt-02` are a different,
withdrawn r22 that only woke the disk inside the native 20 s lead; those two
release archives were never flashed and the private installer refuses them. No r22 or r23 patch
has been built or published.

### 5.5G handover diagnostics d01 to d18

```text
build/ipod55g-diag-d18-attempt-01/iPod_25.1.3-diag-d18.ipsw
SHA-256 ed04487161bba92a0c3670cc1aa884e971f8002320cf327edc2df4f75454bd33
OSOS SHA-256 5b3a60cba3c7f0e371fbdbcb80efea28652e48fd31376b2d6a1556263f861b63

build/ipod55g-diag-d11-attempt-01/iPod_25.1.3-diag-d11.ipsw
SHA-256 85e9e02def90327bcbeb16cebc2cd7c56408eaa858822d0319ea79e96bbb8cff
OSOS SHA-256 51d621c7523121a1b0ed007908d3358fe3e2e63a6dc65876939795b69d65e724

build/ipod55g-diag-d09-attempt-01/iPod_25.1.3-diag-d09.ipsw
SHA-256 6d9f41e2837a4aea7fa3e852b410efd4305a8d664c8f1ba0f4437a169fa0fe95
OSOS SHA-256 297a8efb961b54aa2ebfcfafe02ff9695ca265c4bff44f6321b5a8726736dfbf

build/ipod55g-diag-d07-attempt-01/iPod_25.1.3-diag-d07.ipsw
SHA-256 aab88f04f1e8e7e80e8471706622ed8339ad2da0a74c41941fac39dcd77ee360
OSOS SHA-256 bf82aaa3ddcda86055cfd94d5e0328ec7d444903a4adb095b11c191cf98d2f46

build/ipod55g-diag-d05-attempt-01/iPod_25.1.3-diag-d05.ipsw
SHA-256 25fa3ef695dbdeddf70f397046b8a919f9c97198b41e94dfab4deb58a976543d
OSOS SHA-256 b1df914f3c4f1d7a5332153bda9d27ff976c72caa1b1f3102e00fa8e8644c049

build/ipod55g-diag-d04-attempt-01/iPod_25.1.3-diag-d04.ipsw
SHA-256 6f281837fdb0d7de0d76eabe5dc4cbf5f58338e6631cbb5eb44890716425201e
OSOS SHA-256 6458351fc2975269973bd42e2227155fc1caac8a45474a420c2c089b041e26df

build/ipod55g-diag-d03-attempt-01/iPod_25.1.3-diag-d03.ipsw
SHA-256 c2d704485520ba19aee6b8908a53d62de13b56aa9eeb2b362aca0841baf5210e
OSOS SHA-256 2f221b9871337860a221045f5718adf91e7fe20b485d867d34c8493c2a638d5d

build/ipod55g-diag-d02-attempt-01/iPod_25.1.3-diag-d02.ipsw
SHA-256 84877c487d53bd735c8f9402f5887e83afa5402bd954ef05d98cd4f1e72d1f5d
OSOS SHA-256 3c4f2a6a18de9486c62ecb9263d7c205546ee6c4fa76cdccf658f1881e77fab7

build/ipod55g-diag-d01-attempt-01/iPod_25.1.3-diag-d01.ipsw
SHA-256 e079a6c9fe44f8685c6cf26ed96b4be8c94c5ed7cf071705e8cfba570d4a7b1c
OSOS SHA-256 f969416bc4280cc312e9bbfb9dd859f5584c19516a6a3342527a00fb704dfcf0
```

These are not releases. Each is its base revision (r20 for d01 to d05, then
as named below) plus recording hooks on the stock track-change path and a
log written to `iPod_Control\handover.log`; About
shows `1.3 / d01` to `1.3 / d18` and `verify_package.py` rejects them all.
d01 to d05 are built on r20. d08 carried the earlier r23 and was never
flashed. d09 is the current r23 with the recorder, which now also
keeps every cache range requested and removed, so one run can show what the
read-ahead loads and whether the late starts stop; the feature and alarm
suites pass against it (`build/ipod55g-diag-d09-review-01/`). The user
flashed d09: all six recorded changes of the reported album are clean, four
through r23's ranges and two through the r22 hold; see the
[sixth device log](../targets/ipod55g/README.md#sixth-device-log). The r23
release archive itself has not been flashed. d11 is the current r24 with
the recorder; the user flashed it, and the feature, alarm, hold and
read-ahead suites pass against it (`build/ipod55g-diag-d11-review-01/`; the
three native-cache tests need the timer register mapped, because the
recorder reads it). Its log is version 3: a power event's caller field is
four bits wider, since version 2 cut the address of a vote cast from
extension code, which is why the d09 log shows the hold's votes at
`0x33b3dc` and `0x33b42c` where the code is at `0x73b3dc` and `0x73b42c`.
The reader decodes both versions. The recorder also no longer clears a
file's seek state when an unrelated open fails. d10 carried the earlier r24
and was never flashed. d12 to d17 carried earlier forms of r25 and were
never flashed; d16 would also have rewritten its log on every tick of a
pause, because the write's own open is itself recorded, which d17 fixed.
d18 is the current r25 with the recorder and has not been
flashed; the feature and alarm suites pass against it, and the hold and
read-ahead suites pass once the timer register is mapped for the eleven
native-cache tests that need it (`build/ipod55g-diag-d18-review-01/`). Its
recorder counts the bytes a read stored for its caller, not the bytes asked
for, and writes the log again only when an event other than the write's own
open and receipt has been recorded since.
Its log is version 4, as d13's was: a read
event now tells an absolute seek from no seek since the open, which
versions 2 and 3 wrote as the same value. The reader also rejects a short
file as not a log and prints an unknown event by number. d07 is r22 with the d05 recorder and
has not been flashed either; the feature and alarm suites pass against it, and its recorder
keeps the two power messages r22 sends (`build/ipod55g-diag-d07-review-01/`).
d06 carried the withdrawn first r22. It was flashed before the withdrawal and
its one-change log is described under
[Withdrawn r22 wake](../targets/ipod55g/README.md#withdrawn-r22-wake); the
private installer no longer installs it but recognizes it when installed.

The user flashed d01 and its log was read from the device. It shows the Music
UI requesting the next track within a millisecond of the engine's report, and
both recorded changes of the reported album as a stop followed by an ordinary
start about 1.2 s later. See
[First device log](../targets/ipod55g/README.md#first-device-log).

The user flashed d02 and its log was read from the device: 22 uninterrupted
track changes on two albums, 20 on time within about 50 ms including all
three on the reported album, and two about 0.1 s late at a sample-rate
change. See
[Second device log](../targets/ipod55g/README.md#second-device-log). d02 adds
one hook for the stock early-handover gates, keeps about four times as many events, no longer lets position
messages fill the log, and writes only while paused or stopped. Computed
from the logged positions, the reported album's three uninterrupted changes
in the d02 log have no gap beyond the method's 50 ms scatter, and its two
changes in the d01 log have gaps of about 0.55 s.

The user flashed d03 and its log was read from the device: eleven of twenty
uninterrupted changes on a third album gap by about 0.36 s, each after a late
start of the next track, although the read-ahead ran every time. The albums
that gap carry 1.3 to 2.7 MB of cover art ahead of the audio in every file
and the clean one 0.07 MB. See
[Third device log](../targets/ipod55g/README.md#third-device-log). d03 adds
twelve hooks that record each decision of the stock next-track read-ahead.

The user flashed d04; it booted and played, and its log was read from the
device. It recorded six on-time changes of an album with small cover art and
no late start. See
[Fourth device log](../targets/ipod55g/README.md#fourth-device-log). The
user then flashed d05, whose log identified the slow read; see
[Fifth device log](../targets/ipod55g/README.md#fifth-device-log). d05
corrects d04's read-position table, keeps short reads only
around a track change and adds two hooks on the power-client messages;
fourteen diagnostic tests and the same feature and alarm suites pass against
it (`build/ipod55g-diag-d05-review-01/`). d04 wraps the native file open and
read and notes seeks, to record which disk read a late start waits on. These wrappers sit
on every file read the firmware makes, including at boot, which the earlier
diagnostic builds did not touch. Thirteen diagnostic tests pass, the 160
packaged feature tests and 24 alarm tests pass against the d04 image
(`build/ipod55g-diag-d04-review-01/`), and the private installer accepts d04
over stock, r19, r20, r21 and d03 with a return to r20 or r19. Eleven diagnostic tests pass, the 160
packaged feature tests and 24 alarm tests pass against the d03 image
(`build/ipod55g-diag-d03-review-01/`), and 53 private installer tests pass
without device access, including d03 over stock, r19, r20, r21 and d02 and a
return to r20 or r19. See
[Handover diagnostics](../targets/ipod55g/README.md#handover-diagnostics).

### 5.5G r20

```text
build/ipod55g-oemplus-r20-attempt-02/iPod_25.1.3-oemplus-r20.ipsw
SHA-256 a50feca18587851f4d96f6884ca1d47bd4c270fc517a90a437690c4a289e4458
OSOS SHA-256 13724d8af7147fdd4341543b24770dcd6278c8f6571ddf1a0e926c26c1f1fb43
```

r20 has not been flashed. After r21 was withdrawn the source rebuilds this
archive exactly; `build/ipod55g-oemplus-r20-attempt-06/` holds the latest
rebuild and its 240-check receipt, thirteen checks more than attempt-02
because the diagnostic tests run with the release suite. `attempt-03` to
`attempt-05` are the same archive verified with earlier diagnostic versions,
236 to 238 checks. It keeps every r19 feature and changes one native
path: queue construction returns early from cache cleanup when all 244 owned
cache words are empty. In the native fixture a 2,048-song queue build falls
from 2,441,249 to 1,482,785 instructions, 39.3% below r19 and 67.2% below
stock; a fully populated cache cleanup costs 296 more instructions. These are
host instruction counts, not device timing. The earlier report of choppy
song-opening transitions was made on r8, before the r9 queue change, and
whether it persists on r19 has not been reported. See the
[5.5G queue notes](../targets/ipod55g/README.md#r20-empty-cache-scan).

The scan adds 1,192 code bytes and no state. Because this target links one
extension image, the added code moves the extension's working memory by 1,184
bytes: 26 words in Apple's region and 82 literal words in existing extension
code differ from r19 to carry the new addresses, the image length and the
re-pointed hook. No existing function moved, and every resource except the
About string is byte-identical. The loaded extent is 7,718,852 bytes; disk
OSOS stays 7,718,912 bytes.

The r20 run passed 227 native/package checks, and all frozen sources reproduce
the archive and ELF exactly. The attempt-01 verifier also passed on a fresh
copy of published r19, where the three r20-only scan tests skip. Forty-nine
private installer tests passed without device access, including r20 installs
over stock, r18 and r19 and a return to r19; the installer's no-prompt default
remains r19. Firmware bytes are identical in both attempts; attempt 02 follows
a review that added a mislabelled-package test and a full-length placement
bound to the builder. Review scripts and the r19 recheck are under
`build/ipod55g-r20-review-01/`. No r20 patch has been built or published.

### Published 5.5G r19

```text
build/ipod55g-oemplus-r19-attempt-03/iPod_25.1.3-oemplus-r19.ipsw
SHA-256 dabe75b6eccbb460b34f7e6080c3915eccae1f1879e2f2d66dddc61457fe334b
OSOS SHA-256 7184e27eb8daaaa3727f63d3859dde52c4bc804ea105b9ced03cb7f84c3deb44
```

The About change binds only the Version value to a new native string resource.
The stock version getter still returns `1.3`; the localized label, fonts,
controls, scripts and compatibility identifiers remain unchanged. Native widget
construction and layout run in the host fixture. FreeType measures the exact
stock Podium Sans 18 font: the new value occupies 64 pixels. This checks fit,
not Apple's glyph rasterizer or a physical LCD.

This retains r18's suppression of inactive forward disc-jump entry in the final
disc, normal reverse-entry thresholds, active-mode endpoint clamp and four
saved Clicker choices. Playback remains stock. See the independent
[5.5G contracts](../targets/ipod55g/README.md).

The image's loaded extent is 7,717,668 bytes; disk OSOS is 7,718,912 bytes.
The final r19 run passed 222 native/package checks, and all frozen sources
reproduce the archive and ELF exactly. The current verifier also passed 215
checks on a fresh copy of r18, selecting About tests only for packages with
the new resource. Firmware bytes are identical across all three attempts;
the later attempts adjust host tests only. Forty-eight private installer tests passed,
including r18 upgrades, suffix preservation and repeat-install no-op. No device
was accessed. Current evidence is under `build/release-prep-01/about-55g/` and
in the candidate's adjacent `.artifacts` directory; earlier attempts stay immutable.

## Offline patch previews

[4G r68 and 5.5G r51](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r68-r51) ·
[4G r51 and 5.5G r25](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r51-r25) ·
[4G r50 and 5.5G r19](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r50-r19)

These data-only `.ipepatch` files reconstruct the candidates above from the
matching stock IPSWs. Each ZIP contains exactly `manifest.json` and
`firmware.bsdiff`, using `ipod-enhanced-bsdiff-v1`. Complete firmware, private
installers and device data are excluded. See
[patch instructions](BUILDING.md#apply-a-release-patch).

| Target | Download filename | Bundle size | Delta size |
| --- | --- | ---: | ---: |
| 4G r68 | `iPod_4.3.1.1-r68.ipepatch` | 66,513 bytes | 65,952 bytes |
| 4G Rev A r68 | `iPod_10.3.1.1-r68.ipepatch` | 66,522 bytes | 65,952 bytes |
| 5.5G r51 | `iPod_25.1.3-r51.ipepatch` | 39,125 bytes | 38,623 bytes |
| 4G r51 | `iPod_4.3.1.1-r51.ipepatch` | 36,390 bytes | 35,878 bytes |
| 4G Rev A r51 | `iPod_10.3.1.1-r51.ipepatch` | 36,398 bytes | 35,878 bytes |
| 5.5G r25 | `iPod_25.1.3-r25.ipepatch` | 18,509 bytes | 17,989 bytes |
| 4G r50 | `iPod_4.3.1.1-r50.ipepatch` | 36,270 bytes | 35,754 bytes |
| 4G Rev A r50 | `iPod_10.3.1.1-r50.ipepatch` | 36,279 bytes | 35,754 bytes |
| 5.5G r19 | `iPod_25.1.3-r19.ipepatch` | 16,499 bytes | 15,990 bytes |

The filename identifies the required stock IPSW and Enhanced revision. The
original local fixtures below retain their immutable paths; published files
have identical bytes and SHA-256 hashes.

```text
build/release-prep-04/patches-01/iPod_4.3.1.1-r68.ipepatch
SHA-256 fd976e5a5859c641d7ea5d7745e9ed24e761eb9b447fc15edd6353641034caf5

build/release-prep-04/patches-01/iPod_10.3.1.1-r68.ipepatch
SHA-256 355bfeef348f7135f333bc57403c60ed5551eb573815b9ed49693a07cc2d576b
Rebuilt Rev A IPSW SHA-256 743cff68cd8998f3ac8d30682df5ba707c21d4be1aefcd306c81c1b683ae25ab

build/release-prep-04/patches-01/iPod_25.1.3-r51.ipepatch
SHA-256 c46e59f016f56d22057a855467d3c98179fef185b23091ce97080d5f6c5f74a2

build/release-prep-02/patches-01/iPod_4.3.1.1-r51.ipepatch
SHA-256 51123b6acf4419e143b1d48180c4b3d64e6f4333f4902c5d78c01bc6bde132c1

build/release-prep-02/patches-01/iPod_10.3.1.1-r51.ipepatch
SHA-256 1da75e73061287f3f174e3ae4bf0e5115853907d6314a25b19e9e63da301fa80
Rebuilt Rev A IPSW SHA-256 f095855f41f207a9fadeafa4c7b289c7c56e656e704589d6f8a4291477aace57

build/release-prep-02/patches-01/iPod_25.1.3-r25.ipepatch
SHA-256 d6275ec2a90f33b6ba42b9ec591c2907cf7ae4cd0a97151da12f567e2a8a0a8e

build/release-prep-01/patches-01/ipod4g-r50.ipepatch
SHA-256 959685bf6fd87607d9c4a92fb1bbd0df1cd91a616d33fb655634cfbb0946b033

build/reva-4g-patch-01/iPod_10.3.1.1-r50.ipepatch
SHA-256 0176dba1c28a33e6dbbd22878ce4e9ba1d6a047c52185827e73de389bdbc6a99
Rebuilt Rev A IPSW SHA-256 5a94b7b6f7134a9dffacfd6ca178975755f869e6eea742562407c65cf7b24a1d

build/release-prep-01/patches-01/ipod55g-r19.ipepatch
SHA-256 1e1d39895f68abac0cb622cdfc70a305c48abca69976971bb4acae0398445502
```

The Rev A Apple IPSW has the exact same uncompressed firmware member as the
regular 4G IPSW (SHA-256 `5b5ce4e560ce03859a2ec30ca7f36ada01dd68e15ce0ca62b3bf847158378d58`).
Its member name and updater manifest differ. Each Rev A patch preserves that
manifest and uses the validated firmware member of the same revision,
r50, r51 or r68. The browser and Python helper reconstruct the pinned archives; no
Rev A device flash has been reported. Brave and WebKit page checks for r50
are under `build/reva-4g-patch-01/`.

For 4G r68 and 5.5G r51, the Python helper reconstructed all three
archives byte for byte and rejected all six mismatched IPSW and patch
pairs without creating an output. The same three inputs passed 30 JavaScript
checks and 18 page checks in each of Brave and WebKit. Receipts are under
`build/release-prep-04/`.

The r51 and r25 patches were built by `build_patch.py`, which reconstructs
each release archive through the public helper before it writes a bundle.
They pass the 30 JavaScript core checks with the real-fixture and Rev A
cases enabled and 18 page checks each in Brave and Playwright WebKit, where
the unchanged page downloads the exact r51, Rev A r51 and r25 archives.
Receipts are under `build/release-prep-02/`. They were published on
2026-12-04, and fresh GitHub downloads of all three match `SHA256SUMS` and
reconstruct the exact r51, Rev A r51 and r25 archives with the Python helper
(`build/release-prep-02/live-verification-01/`). The statements below about
the earlier published bytes describe r50 and r19.
The published patches reconstruct the exact archive through the public Python helper, native
`bspatch` plus independent ZIP reconstruction, and both tested browser engines.
Checksums verify consistency; an unsigned patch does not authenticate its author.
No public installation method has been validated. These checks do not establish
Finder/iTunes, iPodWizard, iPodFirm or other third-party installer compatibility.

The final patcher review added bounded decompression and control-count checks
to the optional Python helper. Fresh GitHub downloads of both patches reconstruct
the exact archives above with that helper. Regression coverage checks bounded
ZIP reads, unsupported compression, control limits and trailing bzip data;
evidence is under `build/patcher-final-review-01/`. Published patch bytes and the
browser app are unchanged.

## Browser patcher preview

[Open iPod Firmware Patcher](https://sd-zhang.github.io/ipod-enhanced/).

Choose an original Apple IPSW and a downloaded `.ipepatch`, then save the verified
result. Files are processed locally in browser memory. The app contains no
firmware payloads or release catalog; future compatible patches do not require
a site rebuild. It runs as local HTML or on static HTTPS hosting.

```text
build/license-cleanup-01/site-01/index.html
Size: 106,401 bytes
SHA-256: 7948be1612758256e6fc32f87d38fc012043ee933d724f955d233e9c3c78f29e
```

The page has two file inputs, an Apply button and a footer with download,
repository and license links. Progress and errors appear during use; successful
patching reveals the download and collapsed checksums. Patching behavior and the
security policy are unchanged. Source, delta, firmware member and final archive
hashes must all match. Uploaded metadata is text, not executable code.
Strict ZIP/BSDIFF/bzip validation bounds allocation
and work; the page policy blocks injected scripts, frames and runtime network
requests. Vendor provenance and corrections are in
[sources.json](../release_tools/web/vendor/sources.json), with licenses retained.

Validation covers 30 JavaScript core checks and 18 browser checks per engine. The current
page passed Brave and Playwright WebKit on macOS.
Both downloaded the exact 4G r68, Rev A r68 and 5.5G r51 archives
and covered wrong inputs, corruption, cancellation, stale downloads, mobile-width
layout and enforced browser security policy. No HTTP requests or application
errors occurred; deliberate policy violations have separate expected diagnostics.
This is browser-engine coverage on macOS, not Windows/Linux/mobile device testing.
Latest receipts are under `build/release-prep-04/browser-brave-01/` and
`build/release-prep-04/browser-webkit-01/`. The consolidated MIT and zlib panel
fits at 320, 375 and 1000 pixels. A frozen-source rebuild is byte-identical;
comparison with the previous page confirms only the license panel changed.
Runtime code, CSS, security policy and vendored source bytes are unchanged.

The original hardening evidence under `build/patcher-hardening-01/` includes
51 independently generated bzip cases, 1,500 bounded deterministic mutations,
regressions for malformed Huffman tables and signed BSDIFF movement, and exact
source rebuilds. The source-only Pages build produces the page
without Apple files or patches. [Publishing instructions](BUILDING.md#publishing-patches-and-the-web-app)
cover the manual workflow and separate patch assets.

Earlier firmware releases, `.ipepatch` bundles, helper ZIPs, embedded-patch pages
and their receipts remain immutable in local `build/` evidence. Reproduce them
from their frozen sources, not the current working documentation.

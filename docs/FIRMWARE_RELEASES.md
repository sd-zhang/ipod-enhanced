# Firmware release status

These are developer-preview releases. Use the [user guide](USER_GUIDE.md)
for controls and [build guide](BUILDING.md) for reproduction and installation.
Native ARM tests supply OS and hardware boundaries; they do not establish
full-device reliability, rendering or timing. The user reports 4G r50 and
5.5G r19 work after flashing; this is not an exhaustive hardware checklist.
5.5G r20 has local validation only. The user flashed r21 and reports that it
does not remove the gap it targeted; r21 is withdrawn.
The user flashed 4G r51 and reports that it is good, again as an overall
report. The user flashed 5.5G r25 and reports that it boots.
Patches for 4G r51 and 5.5G r25 are published as release `r51-r25`; r50 and
r19 remain published as `r50-r19`.

| Target | Current candidate | About → Version | Local validation |
| --- | --- | --- | --- |
| Monochrome 4G, Apple 3.1.1 | r51, published; reported working | `3.1.1 / r51` | 75 suites, 459 counted tests; exact frozen rebuild. |
| Monochrome 4G, Apple 3.1.1 | r50, published | `3.1.1 / r50` | 74 suites, 450 counted tests; exact frozen rebuild. |
| Late-2006 5.5G, Apple 1.3 | r25, published; flashed, boots | `1.3 / r25` | 301 release checks; exact frozen rebuild. |
| Late-2006 5.5G, Apple 1.3 | r24, flashed only as diagnostic d11 | `1.3 / r24` | 277 release checks; exact frozen rebuild; four clean changes of the reported album in the d11 log. |
| Late-2006 5.5G, Apple 1.3 | r23, flashed only as diagnostic d09 | `1.3 / r23` | 269 release checks; exact frozen rebuild; six clean changes of the reported album in the d09 log. |
| Late-2006 5.5G, Apple 1.3 | r22, not flashed | `1.3 / r22` | 251 release checks; exact frozen rebuild. |
| Late-2006 5.5G, Apple 1.3 | r20, not flashed | `1.3 / r20` | 240 release checks; exact frozen rebuild. |
| Late-2006 5.5G, Apple 1.3 | r21, withdrawn after flashing | `1.3 / r21` | 233 release checks; no effect on the reported gap. |
| Late-2006 5.5G, Apple 1.3 | r19, published | `1.3 / r19` | 222 release checks; exact frozen rebuild. |

These candidates retain the existing feature set and show the Enhanced revision
inside the native About Version row. r51 adds two 4G performance shortcuts and
r20 adds one for 5.5G queue building, and r22 keeps the 5.5G disk powered across a track's end when the next one is only partly in memory, and r23 stops the 5.5G read-ahead spending the cache on embedded cover art. Apple's firmware compatibility identifiers
are unchanged. Hardware acceptance and outstanding observations are maintained
in [Known issues](KNOWN_ISSUES.md).

**4G r44 and r45 remain withdrawn.** The r45 boot loop came from a boot-time
Thumb call whose Apple ARM return could not switch back on ARMv4T. r44 shared
the defect. r46 corrected it, and the user confirmed r46 boots. Earlier tests
using a newer emulator CPU model did not establish compatibility. Keep those
archives as evidence, not installation candidates.

## Current monochrome 4G candidate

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

## 5.5G candidate and diagnostics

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

[Download 4G r51 and 5.5G r25 patches and checksums](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r51-r25).
The previous release,
[4G r50 and 5.5G r19](https://github.com/sd-zhang/ipod-enhanced/releases/tag/r50-r19),
stays available; it is the one reported working on devices.

These data-only `.ipepatch` files reconstruct the candidates above from the
matching stock IPSWs. Each ZIP contains exactly `manifest.json` and
`firmware.bsdiff`, using `ipod-enhanced-bsdiff-v1`. Complete firmware, private
installers and device data are excluded. See
[patch instructions](BUILDING.md#apply-a-release-patch).

| Target | Download filename | Bundle size | Delta size |
| --- | --- | ---: | ---: |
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
manifest and uses the validated firmware member of the same revision, r50
or r51. The browser and Python helper reconstruct the pinned archives; no
Rev A device flash has been reported. Brave and WebKit page checks for r50
are under `build/reva-4g-patch-01/`.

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

Validation covers 29 JavaScript core checks and 17 browser checks. The current
page passed Brave and Playwright WebKit on macOS.
Both downloaded the exact r50/r19 archives
and covered wrong inputs, corruption, cancellation, stale downloads, mobile-width
layout and enforced browser security policy. No HTTP requests or application
errors occurred; deliberate policy violations have separate expected diagnostics.
This is browser-engine coverage on macOS, not Windows/Linux/mobile device testing.
Latest receipts are under `build/patcher-final-review-01/browser-brave-01/` and
`build/patcher-final-review-01/browser-webkit-01/`. The consolidated MIT and zlib panel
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

# 5.5G navigation and performance

This target starts from late-2006 iPod software 1.3, archive `iPod_25.1.3.ipsw`,
member `Firmware-25.6.3`. Native addresses, metadata, display and input contracts
were traced independently from the 4G. This reference describes the implemented
patches, their ownership rules and host verification limits. Decoder and audio
output remain stock; release readiness and device reports belong to the linked
status documents.

[Controls](../../docs/USER_GUIDE.md) · [Build and install](../../docs/BUILDING.md) ·
[Release status](../../docs/FIRMWARE_RELEASES.md) · [Known issues](../../docs/KNOWN_ISSUES.md)

- [Now Playing actions](#now-playing-actions)
- [Disc headings and numeric scrolling](#disc-headings-and-numeric-scrolling)
- [Playback queue creation](#playback-queue-creation)
- [USB queue restoration](#usb-queue-restoration)
- [Script-global lookup](#script-global-lookup)
- [Shared drawing routines](#shared-drawing-routines)
- [Clicker output choices](#clicker-output-choices)
- [End-of-track handover](#end-of-track-handover)
- [Stock media-type filtering](#stock-media-type-filtering)
- [Stock platform boundary](#stock-platform-boundary)

[Clock, Pomodoro, Main Menu integration and alarms](CLOCK_NATIVE.md) share a
separate reference because their timers, widgets and backlight ownership interact.

## Shared drawing routines

r44 combines the four-byte listener lookup and delivery at `0x14a370`.
It reloads the live vector on each iteration, updates the linked iterator
and uses Apple's callback site. The existing path still handles sentinels,
other vector types and out-of-range positions. No refresh is suppressed.

r43 handles black text on white RGB565 pixels at `0x109840`. The
mode 0x21 caller has already converted the ink and clipped the glyph.
A read-only table maps each packed coverage byte to a pair of native
shades. The loop handles both nibble alignments and single pixels at
the edges. A transparent pair leaves the destination untouched.
The first nonwhite destination returns to the original loop at the
current pixel. Other inks, converters, pitches and unsupported bounds
use the existing renderer. No framebuffer rows survive between draws.

At `0x14a2f8` the UI dispatcher always requests the initial position
of a linked iterator. [ui_fast.S](ui_fast.S) links it to the live
vector and sets the previous, current and next indices directly. At
the end marker it reads the current count again. Nested broadcasts,
removals and callbacks keep their native order. In particular the
four popup notifications still run when the model is already hidden.
An alias change can leave a visible widget bound to a hidden model.
See the [r43 comparison](../../docs/FIRMWARE_RELEASES.md#55g-r43) and
[d22 capture](../../docs/KNOWN_ISSUES.md#performance-and-playback-limits).

r42 moves the choice of how to copy a partial eight-word block out of
the row loop. For two to 160 aligned words at equal 640-byte RAM pitches,
each row starts with zero to seven words and continues through whole
blocks. The existing clipping, mask and overlap checks still apply.
The separate single-word entry keeps Apple's source read, destination
read and store in order, including for overlapping rows. A full mask
lets the two byte reversals cancel. Other masks use the native loop.

The list event entry in [disc_fast_scroll.S](disc_fast_scroll.S) checks
the Songs view ID and high byte of the gesture marker before entering
the C handler. All other deliveries go directly to the same list handler
at `0x23b704`. The dispatcher still visits each listener in order.
The timer, snapshot sequence, transfer sizes and completion waits are
unchanged. [Performance limits](../../docs/KNOWN_ISSUES.md#performance-and-playback-limits)
distinguishes the host instruction counts from elapsed time.

During an active horizontal slide, a window update can arrive before the
next animation timer. At `0x202f80` stock redraws the previous positions.
In r41 [slide_repaint.S](slide_repaint.S) samples the animation clock on
that redraw. It uses Apple's native millisecond rounding, easing table
and even-pixel alignment. Only the four horizontal edges of the two
destinations can advance. The compositor still draws once, including
when a damaged screen needs the same frame again.

The hook requires two live views, a complete snapshot, an output clip
covering the slide, the normal 320-pixel travel and 300 ms duration, and
two contiguous frames. Other modes and expired, stationary or backward
samples use the existing positions. The timer owns progress messages,
completion and teardown. See [r41](../../docs/FIRMWARE_RELEASES.md#55g-r41)
for the timing replay and its limits.

The r41 aligned RAM copy in [render_fast.S](render_fast.S) selects its
starting pair of loads and stores once per rectangle. Each pair copies
eight words. A row can use at most 20 pairs and seven trailing words.
The 640-byte pitch, RAM bounds, alias, mask and size checks still precede
that selection. Embedded bitmaps keep their separate pitch handling.
At both recorded redraw times the 320 × 216 host replay used 12,583
ARM instructions, down from 21,207 in r40. The number of pixels
written to the display buffer is unchanged.

r39 shortens type 13 property delivery after the disc gesture handler.
The list at `0x23b704` and base view at `0x21ae14` require an ID match
at `+0x1c`, even for a wildcard property. The intervening visibility
handler at `0x17e974` can also match `+0x9c` when bit 1 of `+0x74` is
set. [list_event.S](list_event.S) returns zero only if neither binding can
match. All possible matches and all other event types execute the original
handler. Registration, dispatch order, gesture cancellation, drawing and
timers stay unchanged. See [r39](../../docs/FIRMWARE_RELEASES.md#55g-r39)
for synthetic costs and [d21](../../docs/FIRMWARE_RELEASES.md#55g-ui-timing-diagnostics)
for the observed song openings.

r37 adds a faster background fill and listener lookup to the r36 renderer.
The menu transition still uses the native timer, easing curve, two
snapshots and clipped compositor. Static views use the same drawing routines.

| Site | Work removed |
| --- | --- |
| `0x121200` | Fill 16 interior words per iteration for opaque mode 0 on a 640-byte pitch. Keep both masked edge operations and use the original loop outside the checked RAM span, height or width. |
| `0x14a378` | Read one element of the four-byte listener vector directly. Recheck the class, index, count and storage on every call so a callback can move or edit the list. Preserve the linked iterator and fall back to Apple for sentinels and other classes. |
| `0x11d990` | Copy a single aligned full word per row without byte reversals on 640-byte RAM pitches. |
| `0x11db34` | Copy up to eight words at a time on a 640-byte destination pitch. A RAM source can use a different pitch. Embedded bitmap reads must fit in the pinned resource region. Partial 16-bit edges are handled separately. |
| `0x11db30` | When source and destination differ by one 16-bit pixel within a word, carry that pixel across word boundaries. Preserve the original nonzero-shift branch and use Apple's loop for unsupported shifts. |
| `0xc5884`, `0xc5abc` | Combine 100- or 200-pixel packed rows with the background using native bitwise AND. The shifted case preserves the untouched half of each outer word. |
| `0x116768` | Blend ARGB4444 directly into RGB565. Red and blue share a multiply in separate 16-bit lanes. Each weighted sum fits in 16 bits. Transparent pixels leave the destination untouched, and opaque pixels need no background read. |
| `0x109e2c` | Blend pairs of 4-bit glyph pixels directly for the identity RGB565 converter. This fallback uses 16 native shades for black ink on white. Other colors retain the channel arithmetic, signed truncation and coverage values. |
| `0x11e0cc`, `0x11e0d4` | Send the converted color directly to the native four-byte writer. |
| `0x21f0d8`, `0x21f0dc` | Let the native alpha blender write the result in place. It reads both colors first. The zero-opacity path copies the destination onto itself. |

The native artwork provider selects formats 1028 and 1029, with row pitches
of 200 and 400 bytes. Views 25525 and 25528 combine pixels with the background.
View 24556 copies them directly. Both paths reject possible overlap through
the 32 MiB RAM alias and retain the original loops for other layouts.
The artwork cache, disk reads and playback tasks are unchanged.

`render_patch.py` checks the original loops, conversion functions and coverage
table before writing. The package audit checks the destinations, linked ARM
bytes and four in-place edits independently. `test_render_native.py` compares
the packaged code with stock through the original exits, including both slide
directions, row tails, address aliases, clipped glyphs and overlapping color
buffers. `test_bitmap_native.py` exercises native bitmap dispatch, clipping,
alpha rounding, black and colored text, cached covers, touching and overlapping
buffers, and instruction budgets. `test_ui_fast_native.py` checks fill masks,
row tails, bank boundaries, native callback order and iterator edits. The
LCD, task scheduling and storage remain outside the host tests.

## Clicker output choices

`clicker.py` restores the existing Settings → Clicker cycle to **On, Off,
Speaker, Headphones**. On requests both outputs, subject to Apple's existing
video guard. The native row, localized strings, script 4320, preference format
and default remain unchanged. No extension code, allocation or state is added.

Settings property `0x6088`, group `0x6000`, uses choice IDs `0x6089..0x608c`
and cycle sentinel `0x60be`. The native getter reads enum byte `Settings+0x4a`.
Preference `query+0xca0 → preferences+0xb04` mirrors to `0x1081d9c4` through
`0xb2e1c`; bit0 selects piezo and bit1 selects PCM. Stock limits cycling to
two entries despite retaining all four cases. The dormant Speaker/Headphones
cases also reverse their physical outputs. Nine checked instruction edits
expand the cycle and fix both setting and refresh mappings:

| Native offsets | Change |
| --- | --- |
| `0x192368` | Cycle maximum enum 1 → 3. |
| `0x192394`, `0x192398` | Speaker clears bit1 and sets bit0. |
| `0x1923a4`, `0x1923a8` | Headphones clears bit0 and sets bit1. |
| `0x193804`, `0x19381c` | Initial refresh maps single-output flags to matching labels. |
| `0x193e3c`, `0x193e4c` | Live refresh uses the same mapping. |

Output stays native: `0x1c2428 → 0xbbdf4 → 0xa69dc` dispatches the click.
Piezo requests `0xcd430(85, 3000)`. PCM uses `0x1b9168` and the native
four-voice mixer, reached through audio-filter callback `0x1d603c → 0x217cb8`.
The click table supplies 166 mono signed16 samples at 11025 Hz, gain 519;
it adds the cue to existing PCM. On's video predicate follows
`0x246158 → 0x1f700c → 0x1f91b0`, reading the video-control active byte.
Active video makes On use piezo only. Filter bypass also remains stock.

`test_clicker_native.py` executes actual setting wrappers, cycle script, initial
and live refresh, Preferences save/reload and Reset Settings. The audio suite
executes the public wheel-click path, cue setup and native mixing for all four
flags, including video and filter bypass. Allocator, file, OS registration,
sound-message and piezo-queue boundaries are supplied. These checks do not
establish physical audibility, DMA behavior or battery impact. Hardware
acceptance remains listening to each mode, including while music plays, and
checking selection after reboot. Research evidence: `build/ipod55g-clicker-01/`.

## Now Playing actions

Hold-Center opens actions for the live playing track and queue. Browse operations
reuse or rebuild safe parents, then open the native Songs or Albums screen;
On-The-Go operations preserve exact playlist-entry identity. Addresses refer to
the [pinned stock image](#stock-interface-evidence).

### Implementation and checked edits

`actions.py` checks both native method pointers and the MusicUI property
bindings before changing them. The optional Home shortcut uses the existing
[Main Menu preferences](CLOCK_NATIVE.md#native-consumers).
Nonnegative native selector calls fall through.

| OSOS offset | Expected little-endian bytes | Replacement |
| --- | --- | --- |
| `0x4fcd68` | `9c 96 1e 00` | linked `actions_artist` |
| `0x4fcd78` | `04 8e 1e 00` | linked `actions_album` |
| `0x670fa8` | `7c f3 21 00` | linked `actions_notify` |
| `0x670fb0` | `4c 80 1e 00` | linked `actions_property` |
| `0x670fc8` | `14 c6 1e 00` | linked `actions_row` |

The first two are source member-pointer records. Native initializer
`0x25aea0` reconstructs the runtime table at `0x10821690`, including discontinuities
in the source records. For class 33, artist selector `0x10f` resolves to runtime
`0x10821b70`; album selector `0x111` resolves to `0x10821b80`. Original targets are
`0x1e969c` and `0x1e8e04`, both `(music_ui, selected_row)`.

Stock scripts 4244 (Now Playing activation) and 4239 (shared suspend/leave cleanup)
receive only a prefix: register and unregister hold-Center `(2,0x6f)` respectively.
Their original instruction streams remain intact. Added atoms 5093–5099 follow
the stock global/atom range (stock maximum header is 5093, exclusive):

| Atom | Role |
| --- | --- |
| 5093 | Normalize transient NP controls with 4252(false), set title, push 5094, consume pending Center release with 4008 |
| 5094 | Stock menu keys 4012, playback keys 4073, stock background, show live OTG-context view |
| 5095 / 5096 | Check album/artist metadata, reuse or rebuild safe parents, reread/apply filter, open stock Songs/Albums |
| 5097 | Reconstruct Home 3969, normal Now Playing 4246, then actions screen when the caller rejects parent reuse |
| 5098 / 5099 | Add/remove the live exact playlist entry; flash row on success |
| 5101 / 5102 | Open Playing Next and show the queue at its playing position |
| 5103 / 5104 | Play the selected entry or open the queue from Home |
| 5105 / 5106 | Arm End of Track or End of Album in the shared Sleep Timer picker |

Bytecode uses stock `3b` symbol, `35` member, `39` call frame, `3a` argument count,
`58` integer, `22` negate, `07/08` branch on false/true, `02` discard, `43 05` true/return.
Function records use the native five-halfword header, even declared code length,
and a halfword extension trailer. `scripts.merge_scripts` preserves physical
ordinals and the stock global initializer tail; no 4G table offsets are reused.

Views `0x7100/0x7107/0x710a` represent Add, Remove and unavailable OTG contexts.
Their child lists are `0x7101/0x7108/0x710b`; menu and row-template View resources
are `0x7102/0x7109/0x710c`. All are registered as children of root View `0x5e15`.
Strings occupy `0x7100`, `0x7103..0x7106`, `0x710d..0x710e`.

The native Settings screen template is View `0x6017`, list `0xfffffe85`, row
View `0x6016`. Scrollbar/list references occur at record-relative `0x64`, `0x0c`
and `0x14`. Every new Menu needs a corresponding View(Menu ID), otherwise the
native menu model can load while its visible row widget is absent.

Menu records include their four-byte length. The caption key is the halfword at
record `+24`, confirmed by native item getter `0x1bf740`; changing only `+20/+32`
leaves the original caption. Action rows set `+24` to the new key and clear `+26`.
Shuffle/Repeat rows retain native property/group `0x6057/0x6000` and
`0x605b/0x6000`; command 4320 performs in-place cycling using sentinel `0x60be`.
Sleep Timer retains command 4326 and its stock localized caption.
Its row must also retain the native setting/group `0x6081/0x6000` and duration
choice metadata: the native picker reads these from the selected row. The action
clones that row and removes only its Clock menu visibility condition. Native
selected-row getters, picker scripts 4326/4327 and selection script 4330 then
read/write the global Sleep Timer setting.

In r28, Menu `0xffffff04` preserves all six Apple choices and appends End
of Track and End of Album. The new commands close the picker only after
binding the playing or paused entry and its active decoder request.
Settings selectors `0x198` and `0x199` still write and read Apple durations.
Choosing an ending sets the minute timer to Off. Only the picker
reads the temporary choice. A skip, queue replacement or duration change
cancels the stop. Album mode requires forward order and compares just the
next entry by album and artist, allowing a change of artist on compilations.

r33 inserts End of Disc between End of Track and End of Album. Script
5118 selects temporary value `0x711a`. It follows the same forward order
as End of Album and stops at a disc change within that album. The native
disc number is the halfword at track `+0x84`, with zero treated as disc 1.
The comparison runs when binding a song, outside the position poll.

`sleep_timer.h` checks both automatic advances in `0xd19d0`. The final
track ignores the early gapless advance until its end position or the
decoder stop event. Intermediate tracks use Apple's advance. After
`0xa13e8` releases the request iterator, r28 calls native expiry directly.
This leaves the ended entry selected.

From r29, the poll first calls Apple's Next core `0xac4c4` with flags
`0x11`. Bit 0 selects the stopped path at `0xac5c8`. The native selector
`0xeb610` resets elapsed time, selects the successor or clears an exhausted
queue. Native expiry `0x1d8cd0` still decides whether the system can sleep.
The host tests run the selection and position reset with storage, playlist
lookup, decoder and power boundaries supplied. Actual sleep and resume
need device checks.

Events `0x60000007/08` use Apple's show and hide scripts 4382/4383.
While an ending is armed, the minute field `Str 0x641d` shows `Track` or
`Album` from r32 and `Disc` from r33. Earlier builds used `Trk` and `Alb`.
View `0x63b2` places it beside the clock in the Now Playing content
pane `0x5e15`, below the separate 24-pixel title bar `0x5e05`.
A timed selection returns this field to the stock provider. The temporary
labels require no countdown or extra periodic wake.

### Playing Next and shortcut selection

From r27, Playing Next is the first row in each live queue context. The
unavailable context keeps the five original actions. View `0x7110` uses
the stock Songs container and a separate list (`0x7112`). Both the regular
and scrolling title rows request the native speaker from MusicUI's bitmap
provider with key `0x63e0`, as in `0x1ea324` and `0x1eba54`. Only the current
position gets that bitmap, including when the same recording occurs twice.

`playing_next.h` reads the existing order vector using the same shuffle and
reverse fields as `0x235a54`. Each row resolves its live entry. Sixteen
recent row identities cover the visible rows. Selecting a song requires the
same manager, playlist, order, count, entry, ID and track as the painted row.
MusicUI `0x1ede14` then calls `0xabaec` to play an existing position. A
selection of the current position goes back to Now Playing without restarting.
The native tests follow the selected entry to the audio service boundary.
The viewer has no queue edit commands.

r28 uses the static Playing Next title in both entry scripts. It removes
the remaining-time scan. A list constructed before the queue opened
could retain a row count of zero. After activating the view, the screen
updates the list count and extent using `0x2395c8` and `0x23a2ec` when
stale, then invalidates the list and selects the playing row. The ARM
test starts with a retained empty widget and follows the native paint
loop to the row labels. Hardware redraw timing is untested.

Browse Album looks up the playing track in the filtered Songs index after
4162 opens the list. The disc footer supplies its displayed row. Renderer
selector `0xbc` at `0x19d4bc` selects it or defaults to the first song.
Long Menu script 3970 retains both native vetoes. From Home it calls
Backlight command 4215. All other screens follow the original path.

### Script, key, Renderer and history contracts

Script globals: App `0x1392` (class 2), Renderer `0x1393` (class 3), Music UI
`0x13a4` (class 33), Settings `0x13b3` (class 35). Class descriptors begin at
`0x4fee68` with 34-byte records. The actual iPod Renderer vtable is `0x66fa6c`;
`0x66cedc` is its base, not the final object table.

| Operation | Selector / native target |
| --- | --- |
| Register/unregister key | App `0x7c/0x7d`, `0x1d27f8/0x1d22b4` |
| Push script history | App `0x88`, `0x1d27e8` |
| Pop / unwind to callback | App `0x8d/0x8e`, `0x1d1f7c/0x1d29ac` |
| Select background | Renderer `0x9d`, `0x19e790` |
| Show resource | Renderer `0xb6`, `0x19e524` |
| Selected row property / group | Renderer `0xc4/0xc5`, `0x19edf0/0x19e844` |
| Flash selected action row | Renderer `0xcc`, `0x19d148` |

Short Center `(3,0x6f)` remains stock menu dispatch 4017. Short Menu `(3,0x6e)`
remains stock back 3973. Hold Menu `(2,0x6e)` is never changed by these edits.
Release consumer 4008 restores the normal Center callback without activating a
menu row. Stock 4252(false) normalizes transient seek/rating keys before the
native history snapshot.

App `+0xe0` owns the history manager, whose native singleton is `0x108840c4`;
constructor `0x13ca24` installs vtable `0x6670b4`. Push `0x13c90c` allocates a
48-byte script node via constructor `0x1ae5ac`; manager `+4` is its head, node
`+0x10` its previous node, `+0x24` its activation callback. Pop/unwind run native
lifecycle methods and free removed nodes. Rebuilding parents removes older
library screens before replacing their shared query. Native tests produce:

- Album Songs 4164 → Actions 5094 → Now Playing 4244 → Home 4002.
- Artist Albums 4184 → Actions 5094 → Now Playing 4244 → Home 4002.
- Stock Menu 3973 returns one level; Home 3969 unwinds to 4002.

Parent reconstruction must suppress intermediate screens. Script helper 3986
temporarily sets global `0x1394`; **true suppresses drawing**, while false permits drawing.
Native conversion `0xe5ac8` maps true to mode 8, skipped by the draw gate at
`0x24b8e8`. The action calls 3986(PARENTS, true), then restores the caller's
mode before opening the destination. A regression executes actual history callbacks,
native drawing-mode conversion/locking and the final draw gate. It changes six
draw requests to one, with renderer nesting and the script global restored.
The final framebuffer draw remains supplied; physical appearance needs testing.

Artist's stock entry 4180 automatically enters Songs when exactly one album
matches. Browse Artist refreshes the native album count (`0x127`) and opens
Albums 4184 directly, retaining its stock key and cleanup setup. Native query/index tests
cover one/two albums, unrelated artists with the same album title, subsequent
album selection into Songs, and Menu/Home return.

### Bounded parent reuse

Album selector operation `-4` performs a read-only history check. Native
`0x1d30d8()` supplies App; its `+0xe0` must have history vtable `0x6670b4` and
must not be unwinding (`+8`). Exactly three nodes must have script vtable
`0x66dbf0`, callbacks `5094/4244/4002`, clear `+0x1c/+0x1d` flags and no further
ancestor. Browse scripts run that guard before the draw-suppression wrapper.
A matching chain skips both reconstruction and the wrapper; any mismatch runs
3986(PARENTS, true), including every stock unwind/activation/cleanup callback.
Private helper 5097 contains the normalization sequence and is referenced only
by the two Browse commands. Native opcode `08` (`0x135f08`) branches on true.
No arbitrary ancestor callback is bypassed, and no history or metadata pointer
is retained.

Without reuse, an already safe Actions → Now Playing → Home chain runs native
callbacks `4244, 4241, 4002, 4244, 4240, 5094`, followed by the destination.
Avoiding that lifecycle work is the main saving. Both paths copy current-track
metadata twice and perform one predicate pass over the supplied library;
these traces do not show a redundant hidden query scan.

The isolated 32-track controls in
`build/ipod55g-r5-browse-latency-01/profile-control.json` compile the frozen
rebuild implementation and reuse implementation with the same actions-only
layout. Their modeled ARM instruction counts are:

| Path | Rebuild control | Reuse guard | Lifecycle callbacks |
| --- | ---: | ---: | --- |
| Repeat Browse Album | 740,252 | 113,216 | 7 → 1 |
| Repeat Browse Artist | 736,062 | 109,018 | 7 → 1 |
| First Album from library history | 793,248 | 796,149 | 8 → 8 |
| First Artist from library history | 789,058 | 791,951 | 8 → 8 |

Reuse removes about 85% of modeled instructions for repeated browsing. First
use with old library parents still pays normalization plus about 0.37% guard
overhead. Native stock Album/Artist row selections in the companion
`profile-comparison.json` cost 99,492/100,646, but start from prepared parents
and are not equivalent full shortcuts.

The separate matched 32-track fixture in
`build/ipod55g-r5-preflash-performance-01/wrapper-minimal-comparison.json`
isolates moving the guard ahead of drawing suppression:

| Path | Guard inside wrapper | Guard before wrapper | Reduction |
| --- | ---: | ---: | ---: |
| Repeat Browse Album | 113,216 | 104,194 | 7.97% |
| Repeat Browse Artist | 109,018 | 99,996 | 8.28% |
| First Album from library history | 796,149 | 796,134 | 15 instructions |
| First Artist from library history | 791,951 | 791,936 | 15 instructions |

These isolate the current history strategy; they are not instruction totals for
the complete current release or physical iPod latency. Tests cover guard
rejection, real initial Now Playing lifecycle setup, repeated Browse/Menu/Home,
missing metadata, second-read and source-selection failure, and initially
enabled or suppressed drawing. They verify parent identities, destination draw,
renderer nesting, script drawing mode, query and playback state. Query tests use
native Songs/Albums indexes, Unicode metadata and overlapping album names.

### Browse query and metadata ownership

Music UI `+0x1c` is the browse query. Its current track wrapper starts at `+0x28`,
vtable `0x676608`, with the record at `+0x2c`. Native `0x255c60(wrapper)` checks
record/query generation validity. Metadata getters `0x9f8a4(record,out)` (album)
and `0x9f8f0(record,out)` (artist) return zero on success and fill a bounded
length-prefixed UTF-16 buffer. Copy the name before changing the query. Empty,
unavailable or overlong metadata causes no action.

`0x9bc6c(query)` resolves its base query. `0xb29b0(query,0)` selects library
source zero and runs native filter/index disposal; `0xb2894(query,1,3)` and
`0x1e7628(ui,3)` restore the native browse context. Artist and album filters are
length-prefixed UTF-16 at query `+0x228/+0x628`. Cached UI counts at `+0xc0..+0xd0`
and selections `+0x3ec..+0x404` are invalidated; UI mode byte `+0x48d` becomes
5 (artist) or 9 (album). Playback has a separate SPlaylist owner at UI `+0x20`;
the browse helper never replaces it or starts playback.

The availability call (`-2`) is nonmutating. The apply call (`-3`) rereads valid
metadata after history cleanup. No metadata pointer survives either call.

### Actual-queue On-The-Go contracts

Music UI `+0x20` points to the native playing manager: `+4` is its raw playlist,
`+0x14` its current index. Base query `+0xce0` is the actual OTG playlist and
`+0xca0` its preferences owner. A valid playlist has tag `0x706c7374` at `+4`;
`0xad56c` validates it. The playlist database owner is at `+0x0c`, header at
`+0x28`, and header `+0x32` is its 16-bit count.

Apple's `0x9c838(playlist,order,reverse,index)` resolves the exact active entry. Order is
2 if playlist byte `+0xec` has shuffle bit 0, otherwise 1; reverse is bit 1 of
byte `+0xed`, matching the native SPlaylist accessors. Entry `+0` is its playlist,
`+0x10` its nonzero identity, `+0x20` its track, and bit 0 of byte `+0x1d` marks
non-track entries which are rejected. Two entries may share the same track.

- Add: `0x93504(entry,otg,0,0)` → native clone `0x104edc`; null is failure.
  Enforce the stock 1000-entry cap. Native clone preserves the exact source entry
  identity in new-entry `+0x18`; it does not collapse duplicate songs.
- Remove: `0x95958(entry)` sends `dpli` to playlist `+0x30` before unlink/free,
  then releases the entry. Never read it afterward. Follow with native reindex
  `0xad504(otg)` and query invalidation `0xa376c/0xa37a8`.
- Mark preferences byte `+0xb76` only after success. Refresh UI with native
  `0x1ea6f8(ui)` after Add or `0x1e7f08(ui)` after Remove.

These operations use the native `SDatabaseScope` constructor/destructor
`0x17ca6c/0x17ca8c`, matching the ordinary mode-zero UI playlist wrappers. This
scope does not itself acquire an exclusive lock. Device playback/USB concurrency
remains a hardware check.

Through r25, the screen selected Add or Remove when it opened, but choosing
that command could edit a different song if playback had advanced. In r26
operation `-5` records six identity values for the database, queue, On-The-Go
playlist, wrapper, entry ID and track. Operations `-6` and `-7` resolve the
live entry again and compare all six values. They never dereference a saved
address. A mismatch leaves the playlist and dirty flag alone, without a
success flash. Remove consumes the selection before the native notification. Reopening
Actions selects the new playing entry, including a duplicate of the same song.

The pre-flash review found that a missing index can make `0x9c838` call
`0x1120bc`, which allocates and traverses the playlist. The revised r26
rejects an invalid header, absent database, full destination or stale edit
before that work. On a miss Apple still builds the index. The caller then
checks the playing manager, row, order flags, count and owners again before
using the result. On a hit, `0xeae38` leaves explicit orders 1 and 2 alone.
The fast path reads the same live vector at `+0x2fc + 4 * order` using
Apple's reversal and bounds rules. Native tests compare this path with
`0x9c838` in both orders and both directions.

### Executable evidence and limits

Run with the existing `.venv` and Unicorn JIT permission:

```
.venv/bin/python targets/ipod55g/research_actions.py
.venv/bin/python targets/ipod55g/test_actions_native.py
```

`test_actions_native.py` and `test_actions_query_native.py` provide the executable
contracts. `verify_release.py` runs them against the packaged image.

The tests execute the stock ARM interpreter, complete modified NP activation and
cleanup scripts, added commands, native history nodes/pop/unwind, query index
invalidation, playlist lookup/clone/removal notification/track unlink, widget
factory recursion, menu item models, actual captions and native selected-row
property getters. The stock 4320 toggle script reaches the original setter ABI
with the exact property/group/cycle values and retains the selected row. The
Alarm Backlight record is independently constructed and its actual caption read
in an isolated stock Settings view.

Boundaries supplied by fixtures: allocator/storage pool insertion and final
entry free, kernel timers/event registration, display ancestor/framebuffer,
resource-file provider, metadata record reads, history activation callbacks and
UI refresh. The navigation regression executes history activation
callbacks and native drawing gates; query regressions execute metadata getters,
string comparison, predicate, album index and row-count refresh while supplying
the storage pools and playlist traversal. Tests do not execute a complete boot,
LCD rasterization, physical wheel timing, persistent OTG disk writes, or full
Shuffle/Repeat playback effects.
Device timing, visible transitions, persistent storage and playback concurrency
require hardware evidence; see [validation status](../../docs/FIRMWARE_RELEASES.md).

## Opening Albums and selecting an album

The Albums builder at `0xd080c` checks each track. From r30 the call at
`0xd0b04` uses the materialized album order when no folder entries are
present. Missing indexes stay on Apple's lazy path. The equal-length test
at `0xd0b94` skips collation for identical UTF-16 text after native setup.
Apple still handles different text, section offsets, artwork, title IDs,
the All row and index invalidation.

Song selection script 4185 activates Songs through 4164. In the ordinary
Albums path the player scans the library in album order. A 10-song album
in a 1,200-track test library took 1,200 native album comparisons on stock,
r25, r28 and r29. The disc headings run after that scan.

From r30, `album_scan_hook` at `0xcc894` borrows the existing selector 6
vector only while the native database lock is held. It requires an active
album filter, a primary query, forward order and no section table. Missing
indexes, reverse order, genre and composer filters use the original loop.
The scan always preserves the vector order, including separated matches.
Apple's allocation, disc footer, unlock and index publication are unchanged.

The artist and album comparisons each remember just the last name on the
stack. A different string ID always triggers a fresh read. Up to 48 UTF-16
units can be compared with the saved copy. Any difference uses Apple's
collation routine at `0x91c7c`. The native entry flags retain their original
meaning and the code at `0x11443c` applies the remaining per-song filters.
When the album count exceeds half the track count the scan uses the entire
native predicate for each entry to avoid copying mostly unique names.

### Recently Added

From r31, Music starts with Recently Added. The optional Main Menu item
uses the same entry script (5107). After the Music source reset, it opens
the native Albums index and ranks up to 60 album rows by their newest
nonzero Date Added. The 1.3 importer maps `mhit+0x68` to `track+0x54`.
Dates are unsigned. Equal dates keep native album order. Each group starts
at the next published album ID so later songs with equivalent names and
different string IDs can promote the same album.

The second pass borrows the sorted vector under the database lock when
available, with native traversal as the fallback. The 728-byte snapshot
stores dates, one-based source rows, IDs and two counts. It holds no
database pointers. Screen 5108 refreshes the retained list after display
and reuses the snapshot on Menu. Row labels and actions validate the index
before translating a selection. Center, Hold and Play follow 4185–4187,
including the native Songs view and On-The-Go flash on the visible row.
Normal Albums, list repaint and playback never build the snapshot.

## Disc headings and numeric scrolling

This implementation targets the pinned late-2006 5.5G stock 1.3 image. All native
addresses and contracts were traced independently from the monochrome 4G.

The extension adds display-only disc headings to eligible album lists and uses
native Quick Scroll to select the first song of a disc. Its footer, popup and
rendering rules preserve native index and widget ownership.

### Display and navigation

An explicit album query whose songs all carry nonzero disc numbers gains one
`Disc N` row per contiguous disc run. Disc 1 of 1 stays native; a partial album
tagged Disc 2 can show its heading. Missing tags or more than 256 runs fall back
to the ordinary list. Run order follows the native song index, including repeated
or nonmonotonic disc numbers; this layer does not sort the library.

The heading uses Contacts Type `0x6d43`: 14px bold Podium Sans in `#666666`.
The one-pixel side rules use Calendar gray RGB565 `0xd6ba`. Native font lookup,
measurement and RGB565 drawing run through a stack graphics context, intersecting
the row's dirty rectangle, list viewport and native surface clip. The renderer
owns no heap allocation or persistent state; first-use font caching stays native.

The heading first publishes its bounded row clip with native
`0x21ac60`, then binds its graphics context with `0x21aad0`. Ordinary row
containers leave their latest clip at display-owner `+0xa8`; it is active draw
state, not an ancestor boundary. Inheriting that stale clip can hide both the
label and rules after a song row has drawn. The native
layout's list `+0x88` remains the viewport boundary. The new draw updates only
the owner's active clip, as native row painting does; other shared state stays
unchanged.

Headings are display rows only. Selection, normal wheel movement, playback,
On-The-Go and retained focus map through the visual/logical boundary. Revealing
the first song of a disc includes its preceding heading without changing the
song's lower edge or global list geometry.

During active disc Quick Scroll, the reveal expands to a full viewport
beginning at the heading. It uses the parent frame height rounded down to whole
rows; native `0x23a6a8..0x23a6cc` adds the remaining partial-row pixels. Native
parent reveal `0x16c930` and scroll `0x16c6d8` retain their bottom clamp, so a
short final disc can remain below the top. No blank rows or content padding are
added. Ordinary selection keeps the two-row heading/song reveal. Already active
mode at a disc's first song can invoke native reveal without a selection
change; repeated input adds no click.

The stationary reveal is skipped only when live row geometry proves the entire
reveal rectangle is already inside the native scroll frame. It requires active
disc mode, no pending direction, nonpaged layout, the stock scroll-container
type, a heading exactly at the frame top and horizontal containment. Otherwise
Apple's reveal still runs, including bottom-clamp cases. There is no remembered
alignment flag; a translated or resized layout is evaluated again. Numeric
publication and timer refresh remain unchanged.

Quick Scroll requires at least two disc runs. A forward step selects the next
run's first song; a backward step first returns to the current run's first song,
then moves to the previous run. While inactive, forward input inside the final
run stays in native song scrolling without opening the popup or starting its
timer. This also applies after release or timeout. Reverse entry retains Apple's
normal magnitude and cadence requirements. Already active mode retains its
endpoint clamp: the current song and viewport stay put, with popup publication
and timer refresh intact. After a genuine disc jump, release or timeout leaves
that disc's first song selected. No new retained state or allocation is added.

### Index ownership and row mapping

The importer copies mhit `+0x5c/+0x60` into track halfwords `+0x84/+0x86`
(disc number/total), at `0xd7a58..0xd7a64`. Track `+0x76/+0x74` instead contain
year/bitrate from mhit `+0x34/+0x38`; using them as disc tags produces headings
such as `Disc 2023`. Native index builder `0xcc7a8` allocates song pointers at
`0xcc810`. The extension reserves an additional 1,032-byte footer in that same
allocation and fills it at `0xcc960`, before the native database unlock. The
footer contains a magic, run count and up to 256 `{u16 first_song,u16 number}`
records. Query `+0xc88/+0xc90` retain their original pointer/count meanings.
Native invalidation at `0xa376c` frees the whole block. No pointer to the query,
index or footer is retained by the extension.

Album filtering uses the native UTF-16 album name at query `+0x628`. Both stock
Songs views (`0x5fa2/0x5fa3`) own list key `0x6381`, vtable `0x677290`. Its model
at `+0xa4` has vtable `0x66b628` and owns the association with Music UI
`0x670f54`. Scope checks include the exact model, list, query count and visual
extent. Mapping uses binary search over the bounded footer.

Native count key `0x6381`, row title/icon properties, selection and row painting
receive the visual mapping. Alternate count key `0x6399` stays native. Renderer
script C7 converts selection to a logical song only at `0x19eccc`; the native
focus remains visual. Renderer CC converts back for On-The-Go blink. The wheel
hooks adjust proposed rows before native clamp/wrap and click decisions. The
reveal hook at `0x23a660` expands the visible rectangle above a disc's first song.

### Native Quick Scroll

The shared native Quick Scroll entry comparison at `0x23a534` changes
from 16 to 13 scaled movement units: 18.75% less. Four native list classes share this gate, including ordinary
alphabet lists and the album disc list. Fresh-accumulator event checks enter at
52 raw units instead of 64 in either direction. The native finger-contact flag,
previous-selection check, letter-boundary check, quantizer, acceleration and
cadence predicate `0x1c25c8` remain in place. The latter still uses strict
10,000/17,000 microsecond limits for the two board profiles. This is an entry
change, not a change to ordinary scrolling speed or active jump size.

For eligible album gestures, the letter comparison after those checks is
replaced by validation of the full disc-run index. The inactive gate also
requires a later run for positive movement; Disc 1 and Disc 10 remain distinct.
At `0x23a56c` native code has already taken the absolute step. The hook recovers
its signed value from the outer wheel handler's saved `r5`: native gate
`0x23a514` saves it at its stack offset 12, and the hook's 24-byte save makes
that offset 36. Caller instructions `0x239ea0`/`0x239ee0` and the prologue are
pinned by both installer and independent audit. Event validity checks pass
zero direction so a blocked forward entry does not prevent later reversal or
cancel an already active popup. A prepared gesture still follows the existing
key, release, hide, query invalidation and destruction cleanup.

The popup uses the existing view `0xfffffed4`, background `0x5f5d` and label Type
`0xfffffeaa` (28px bold white Podium Sans). Native centering places it in the
95×82 popup frame. All five digits of 65535 fit. Model method `0x17f6a4` copies
the temporary numeric string into its own native string before publishing the
existing visibility/text/bitmap properties. No new View, Type, bitmap or string
resource is added for this feature.

Numeric publication reuses the native model's owned string when its
complete caption is unchanged. Passing the model's NativeString at `+0x24` to
`0x17f6a4` takes Apple's pointer-equality branch and avoids copying it again.
All four typed notifications still run, including after hide, external rebind or
partial ownership. Alias registration sends wildcard notifications that do not
fully refresh retained widgets; model values alone cannot justify skipping
publication. The comparison reads at most six bytes and adds no cached state.
Binding behavior, wheel selection and timer refresh are unchanged.

The implementation uses the list's native mode at `+0x12c` and its existing
two-second timer at `+0x104`. Gesture ownership is encoded in the spare range
of the native starting-row field; no new static RAM or separate timer is added.
Lifecycle checks cover keys, ordinary-wheel exit, timeout, hidden views, query
invalidation and destruction. Popup bindings follow native provider ownership.
The App singleton is stored at `0x1081da80`; native model registration uses the
separate provider slot at `0x1081da94`. The stock model's bind(false) path is
unsafe here: it attempts observer registration through a null provider. Cleanup
instead removes only aliases still owned by this model from the provider's two
forward maps and reverse index, then removes its observer. A successor view's
binding survives cancellation of the old list. Native framebuffer tests verify
hide, cleanup, later publication, rebind and replacement ownership.

The App check accepts concrete vtable `0x66a510`, installed by UI constructor
`0x16b194`, as well as base class `0x66fe10`. Checking only the base class would
cancel disc mode on the live App. App presence and provider type checks remain.
The fixture runs the native concrete constructor, and a continuous-input regression
executes the wheel IRQ, position accumulator, timing average and lazy event
decoder. The decoded timing field is a mean sample interval in microseconds;
board profile, wheel packets, timer and event scheduling remain supplied.

### Verification scope

The comparison at `build/ipod55g-r14-preflash-opt-01/profile-comparison.json`
isolates the stationary reveal guard across 22 wheel events. Selection, logical song, frame position, popup, allocations, frees,
timers and clicks match. Repeated input at an already aligned final-disc heading
drops from 12,475 to 11,972 ARM instructions (4.03%) and removes one redundant
row invalidation. Native-clamped repeats retain the reveal and add 42 guard
instructions (about 0.32%); moving disc steps add one. Ordinary scrolling and
alphabet Quick Scroll counts are unchanged in these fixtures. This is a narrow
host-path optimization, not a measured whole-device speed or battery gain.

The probe at `build/ipod55g-r10-review-01/performance/comparison-02.json`
compares complete packaged images to isolate reuse of the native caption string.
Repeated publication drops from 10,945 to 10,896 ARM instructions. A small active
wheel pulse drops from 11,793 to 11,744; holding at the final disc drops from
11,969 to 11,920. Each saves one native allocation in the supplied heap fixture.
Changing a caption adds 14 instructions; initial entry adds four. Inactive
publication and ordinary exit counts are unchanged. Native widget tests verify
identical pixels and correct redraw after both internal and external rebind.
These are modest host-path gains, not whole-device frame rates or physical
allocation/timing observations.

The package audit also checks raw native resource directory order and bounds
before dictionary parsing. Reversing a valid Menu directory preserves its
records but breaks Apple's binary lookup; corruption tests ensure the audit
rejects that case, duplicate IDs and invalid directory extents.

Independent instruction-count probes found no behavioral change in ordinary
Songs or active native alphabet Quick Scroll. The added full-handler guard cost
was 0.15–4.41% across those fixtures; idle popup publication added 15 instructions.
Non-album index construction added 28 instructions at both 60 and 200 songs.
Eligible album metadata construction added about 2.8–2.9%, doing one linear pass;
later row mapping searches only the bounded run table. These are emulator counts,
not measurements of physical latency. The index allocation grows by 1,032 bytes
even for an ordinary query, so footer capacity never changes ownership or requires
a second allocation.

`test_disc_native.py` executes the native query builder, both stock Songs view
constructors, wheel dispatch, viewport reveal, row iteration and playback/OTG
scripts up to the operation boundary. Its shared library fixture starts
with serialized mhit metadata and executes Apple's header read, byte swapping,
short-header zero fill and scalar import. Only file I/O and the track constructor
are supplied at that boundary. Starting from imported metadata is essential:
fixtures that seed native fields directly cannot detect a wrong field mapping.
Regressions cover a 12-disc album sharing year 2023, unrelated year/bitrate
changes, single/missing disc tags, both endian formats, short headers and
numeric wheel navigation through Disc 12. `test_disc_render_native.py` executes
native fonts and RGB565 painting, including preceding-row clips, partial repaint
and scrolled list origins. `test_disc_fast_scroll_native.py` exercises
disc movement and lifecycle through native wheel handling.
Its viewport checks include nonzero origins, partial-row heights, the native
bottom clamp, entry at the final disc, and first-song selection after release.
`test_quick_scroll_native.py` checks signed entry boundaries, both native board
cadences and ordinary alphabet Quick Scroll through full wheel events.
`test_disc_popup_native.py` executes stock binding, notification, view creation,
layout and popup rasterization. Package verification runs these suites against
the exact packaged image and independently checks hooks and preserved stock
regions. Corruption tests cover branch targets, vtables, code and activation
contracts.

These are native-code tests with supplied kernel, heap, clock, disk and display
boundaries. They do not establish real wheel timing, physical display behavior,
audio continuity or full-device reliability. See [release receipts and hardware
status](../../docs/FIRMWARE_RELEASES.md).

## USB queue restoration

Four calls handle USB restoration in [usb_resume.c](usb_resume.c).
Capture at `0x1eda18` precedes Apple's stop and playlist teardown. The
conditional call at `0x1ec30c` confirms entry to disk mode. Both successful
database imports reach `0xb4c44`, while the empty fallback bypasses it.
In r49 the return hook moves from `0x1ed324` to `0x1ed32c`. Apple finishes
the UI refresh and re-enables the artwork providers before queue recovery.
An active player or populated queue takes priority. A successful restore
refreshes MusicUI and asks the native artwork manager at `0x1bfe84` for
the selected ID once. This is the request normally made by audio open at
`0x87dd4`. No decoder starts and no cover data crosses the USB session.

The snapshot keeps the 64-bit database ID from `mhit+0x70`, the playback
rank of each occurrence, the current row and elapsed milliseconds.
No track pointers survive the handoff. The 272 KiB workspace plus a
24-byte header lives beyond the r47 extension and below the native arena.
Queues over 16,384 entries, unsupported media and invalid snapshots
fall back to Apple’s normal behavior. A full restart loses the snapshot.

The matcher walks at most 65,535 reloaded records once. Missing or
ambiguous IDs drop out. Apple creates fresh entries in playlist order,
with shuffle ranks assigned before index creation. Selection and seek
leave the player paused. If the selected occurrence vanished, the first
surviving later occurrence starts at zero. The queue ends if none survives.
An insertion failure discards the incomplete queue. The native tests in
[test_usb_resume_native.py](test_usb_resume_native.py) supply the USB,
heap, file and notification boundaries. See the [release record](../../docs/FIRMWARE_RELEASES.md#55g-r49)
for device validation status.

## Playback queue creation

`playlist_cache.c` skips empty ordinary sort-index invalidations during native
queue creation. It preserves populated ownership, cleanup order and mutation
notifications. This reduces demonstrated queue-building work; rendering, decoder
startup and device song-opening latency are outside the measured path.

### Selection path and repeated work

Stock script 4166 passes the selected row to Music selector `0x115` at
`0x1e7620`, which enters `0x1ebdd0`. When the existing playback queue cannot
be reused, `0xabb98` / `0x1960b0` create a new queue. The filtered copy loop
at `0x9388c` enumerates source entries through `0x9c838`, checks the native
predicate at `0x1142a8`, and clones through `0x93504` / `0x104edc`.
Only after the selector returns does script 4166 enter Now Playing via 4246.

Each insertion at `0xd6614` calls `0x1137c4`, which invalidates all 48 sort
indexes through `0x110208`. A new queue has empty indexes, but stock still
executes the full per-index function 48 times per cloned song.

### Preserved ownership contract

For each index 1 through 48, native `0x110208..0x110308` checks and releases
five pointer fields at queue + `4*index` + these offsets:

| Array base | Native behavior |
| --- | --- |
| `0x174`, `0x238`, `0x2fc`, `0x3c0`, `0x494` | Release non-null ownership and clear its slot in native order. |

It also owns special representations at index 6 (`+0x488`), 7 (`+0x484`),
9 (`+0x48c`) and 24 (`+0x490`). Empty ordinary indexes perform no stores,
cleanup calls or synchronization. The helper skips only those empty indexes.
Every populated index, every special index and final index 48 still executes
the original function. Index 48 preserves the outer function's return value.

Ordinary runs are split around the special calls to avoid repeated special-ID
comparisons. Reads are volatile and happen anew as traversal advances. Native
destructors can change later slots; no whole-queue snapshot, suppression flag,
retained pointer or batch-invalidation state is introduced. Callee-saved
registers and stack balance are preserved. The three discovered direct callers
at `0x96460`, `0xd671c` and `0xe2578` do not depend on returned condition flags.

For invalidation the builder patches the entry word at `0x1137c4` after SHA-256 checks of
the complete original outer loop and leaf. The independent package audit pins
those same original contracts, validates the branch and extension bytes, and
rejects any unlisted original code change.

### Native notifier and limits of the fixture

The original benchmark includes one query listener. Native initialization uses
`0x941d8(queue+0x30)`, `0x94184(query+0xca4, 0x110110, query)` and registration
`0xa6b0c(queue+0x30, query+0xca4)`. Every clone emits `apli` (`0x61706c69`).
The actual query callback returns at `0x110144`, without changing the query or
writing nonstack memory for this event. The profile executes these native
initializers, registration, notifier and callbacks; omitting the valid notifier
would not model the native queue.

The two-listener fixture below also includes the database callback.
Historical one-listener measurements are retained in
`build/ipod55g-song-queue-review-01/listener-receipt.json` and
`build/ipod55g-song-selection-01/candidate-profile-02.json`.

| Songs copied | Native baseline instructions | Optimized instructions | Reduction |
| --- | ---: | ---: | ---: |
| 16 | 35,377 | 19,105 | 46.0% |
| 256 | 565,537 | 305,185 | 46.0% |
| 2,048 | 4,524,065 | 2,441,249 | 46.0% |

For 2,048 songs the native leaf calls fall from 98,304 to 10,240. The reduction
includes the helper's own execution, not just the avoided native calls. Entry
allocation, storage locking/access and database publication are supplied
boundaries. Rendering, decoder startup, storage latency and concurrent hardware
scheduling are not measured. Queue creation remains linear in list length.

The measured helper adds 644 code bytes and no data or BSS; it does not move
the native heap boundary. Populated indexes pay an additional precheck before
native cleanup; the benefit is strongest for the empty indexes in new queues.

### r20 empty-cache scan

In the queue-build profile every owned slot is empty on each of those calls,
yet the helper still spends 767 instructions confirming it index by index and
making its five unconditional native calls. r20 places
[playlist_cache_scan.S](playlist_cache_scan.S) at the native entry instead.
It reads all 244 owned words: indexes 1 through 48 of the five arrays and the
four special slots. When none is set it returns zero, the helper's own result
in that state. Any nonzero word branches to the unchanged helper from its
beginning, so ascending reads, destructor order, callbacks that populate
later slots and the final native return are retained. Index-zero words are
skipped, as the native leaf never owns them. Nothing is kept between calls.

| Native instruction fixture | Stock | r19 | r20 |
| --- | ---: | ---: | ---: |
| Empty-cache invalidation | 1,784 | 767 | 299 |
| Queue build, 16 songs | 35,377 | 19,105 | 11,617 |
| Queue build, 256 songs | 565,537 | 305,185 | 185,377 |
| Queue build, 2,048 songs | 4,524,065 | 2,441,249 | 1,482,785 |
| Fully populated invalidation | 3,368 | 3,855 | 4,151 |

Queue building executes 39.3% fewer instructions than r19 and 67.2% fewer
than stock, with no native leaf calls. A populated cache pays the 296
instruction scan before the unchanged cleanup, 7.7% in the fully populated
case. The scan adds 1,192 code bytes and no data or BSS. Whether a device's
queue caches are empty during a real queue build has not been observed on
hardware; a populated cache keeps r19 behavior. The profile script is
`build/ipod55g-r20-review-01/queue_profile.py`.

### r38 playback queue construction

`0x196790` creates a playlist via `0xa9348`. The database listener at
`db+0x7c` uses `0x102290`. The playlist is linked into the database before
`0x1967e4` registers the query listener. Either callback can see the new
queue. Through r44 every insertion checks all 244 cache slots. The
bounded exception in r45 is described below.

[queue_fast.S](queue_fast.S) changes three calls. It retains no array or sort table pointer across callbacks.

| Call | Behavior |
| --- | --- |
| `0x938d8` | Read the current count and sort table for a valid source playlist and selectors 1–48. Use native lookup for missing indexes, aliases or rows outside the list. |
| `0x939d8` | The accepted entry is non-null and its insertion position is zero. Check its owner and destination, then enter the original clone routine. |
| `0x105054` | Deliver the clone's `apli` event to one or two listeners in reverse registration order. Recheck the live array and receiver after each call. Resume native iteration at the current slot on mismatch. Apple handles other listener counts, dispatch depth on return and removal cleanup. |

The builder checks the original ARM routines before editing any call.
The package audit checks the three destinations and all 432 helper bytes.
See [release measurements](../../docs/FIRMWARE_RELEASES.md#55g-r38) for
the comparison with r37.

### r40 queue copying and selection

[start_fast.S](start_fast.S) changes two calls. At `0x93994`, the filtered
copy reads the per-entry result at `+0x1c` and accepts only one. Zero enters
the native predicate at `0x1142d8` with its original frame. A null source
sets the loop bound to zero and cannot reach this call.
At `0xa8f84` the fixed-pool allocator clears aligned
64-byte slots with four multiple stores. This applies to every user of that
pool routine. Apple still selects, allocates and links blocks, handles empty
pools and clears all other sizes. Cache invalidation still runs on each insert.

When locating the selected song requires a reverse index, `0xff280` creates
entry and row pairs. Only its conditional sort call at `0xff2dc` changes.
[reverse_index.c](reverse_index.c) skips sorting strictly increasing entries
within a signed span. It otherwise inlines the wrapping comparison and keeps
the native partition, tie handling and insertion cutoff. Nonstandard calls
and counts above 65,535 use Apple's general sort. The original index remains
available for later lookups. See [r40](../../docs/FIRMWARE_RELEASES.md#55g-r40)
for measurements and limits.

### r44 song opening

[song_open.S](song_open.S) handles three parts of queue copying.

- After a cached rejection at `0x93994`, advance the source cursor over
  consecutive entries marked 2. Check the live count and order pointer on
  every row. A possible match, missing result or changed bound returns to
  the original loop. Selectors outside 1–48 and lists with per-row metadata
  checks always take the ordinary path. Only Apple advances the match count.
- At `0xd1dfc`, take the first free aligned 64-byte cell in the native pool.
  Apple handles refill, other sizes, ID assignment and owner binding.
- At `0x104fcc`, link an ordinary song to a nonempty tail. Resume at
  `0xd6704` before index invalidation, database notification and parent
  traversal. The first insertion, explicit positions and groups stay native.

[playlist_cache_scan.S](playlist_cache_scan.S) reads the same 244 owned
words on every insertion, now in groups of twelve for the five arrays.
An empty scan takes 279 ARM instructions. Listeners can still create an
index between insertions. See the [r44 comparison](../../docs/FIRMWARE_RELEASES.md#55g-r44).

### r45 Songs queue and selected row

The reuse check at `0x9d568` compares the requested source ID against
the playing clone's source ID in player state 1. It cannot select a
different song in an existing queue. For a new selection `0x1960b0`
owns the queue manager lock through replacement, copy, rank lookup
and shuffle setup. Only then does `0x235a54` resolve the player entry.
The player needs a complete queue at that point.

[song_runs.S](song_runs.S) restricts the shortcut to ascending Songs
copies from `0x1961b0`. Two cells in the initial block belong to playlist
headers. The first insertion and each refill run normally. After them,
[song_runs.c](song_runs.c) can copy ordinary songs from the current block
without calling out. It checks the source, destination, dirty database,
storage flags, pool, list links, query and all index fields before a run.
It stops before any row that needs another service. Only an unfiltered
leaf can acquire a cold predicate result inline.

For `apli` the stock receivers at `0x110110` and `0x102290` return arithmetic
results that the sender discards. A run folds these calls only for that
exact active pair, in registration order with the expected contexts and
no nested dispatch. Another observer, metadata work, a populated index,
shuffle or a different pool layout takes the previous path. No run spans
a refill or observer call. Each clone still receives its ID, both links,
media flags and selection mapping in source order.

At `0x196218`, ordinary playback needs one rank. The new path asks Apple
for the forward table and checks the proposed row by clone pointer. If
the pointer differs, it searches that table. The first later reverse
lookup can still allocate and sort the reverse table. Existing reverse
tables and shuffle take Apple's original path. See the
[r45 comparison](../../docs/FIRMWARE_RELEASES.md#55g-r45).

### r50 playlist notifications

The import at `0xb4f8c` sets byte 3 of the library service. The database
and playlist keep that service at +8. With the library ready, insertion
at `0xd6770` sends a track change for each song. Every playlist registered
at `0xa9468` can receive it. The r45 block copy previously required this
flag to be clear, so its measurements missed the ready-library case.

For the `mtri` mask `(0, 0x1000)`, Apple's receiver at `0xfc790` can set
bit 1 of playlist +0x10c when bit 12 of +0x12c is set. Apple handles the
first required write. [song_runs.c](song_runs.c) checks the current
receiver list before each block and allows a copy only when every
receiver would leave the data unchanged. The block still stops before a
pool refill and requires an already dirty database, empty indexes and
the original queue listeners.

For individual clones, the calls at `0xa83e0` and `0x105054` check track
and append notifications separately. A different mask, pending write,
unknown callback, nested send or changed registration falls back to the
prior path. The shared dispatcher is unchanged. See the
[ready-library measurements](../../docs/FIRMWARE_RELEASES.md#55g-r50).

### r46 first successor lookup

Apple's first next-song query at `0x1968c0` can request the entry-ID
index even when the forward order already exists. The index builder at
`0x10feb0` calls the sorting wrapper at `0xddf94`. For selector 4 and
descriptor `0x2aa3e8`, the comparator at `0x115a7c` compares the
unsigned word at entry +16. At `0xddffc` r46 checks for strictly
increasing IDs under the wrapper's existing lock. This is independent
of titles, track IDs and the user's playback order.

Only a fully ordered array of 2–65,535 entries skips the general sort.
Equal IDs, wraparound, inversions and other selectors retain Apple's
sort with the input untouched. The wrapper still builds and publishes
the native index. See the [r46 comparison](../../docs/FIRMWARE_RELEASES.md#55g-r46).

### r47 Music refreshes during song selection

The [d24 recording](../../docs/KNOWN_ISSUES.md#performance-and-playback-limits)
shows bursts of Music event `0x63800026` before the first window update.
[music_refresh.S](music_refresh.S) tracks main-loop dispatches at `0x15174c`.
Only a successful key-up selection at `0x1ebe88` opens the window. The
initial refresh runs in full. A timer or unrelated message breaks the
streak. Window updates, input and other dispatch types close the window.

At `0x1ea760` Apple has already matched the selected rank and both ID
words. The first event from `0x1ecfcc` still sends both bitmap properties.
On consecutive matching deliveries within 60 ms, the hook can continue
at `0x1ea9c4` after the two bitmap calls. It compares the manager, live
queue, rank, ID, listener vector, count and storage. It holds no references
to individual listeners. The 500 ms limit from selection and the interval
check use unsigned differences on the native microsecond counter.

The observer, list updates, display check and timer rearm still run for
every event. No messages move in the queue. The checks cannot detect a
listener replaced in place with the same count and storage. Check artwork
and the playing marker after rapid song changes on hardware.

### r51 slide priority and decoded audio

The kernel ready list at `0x27e808` is in ascending priority order. The
interface task runs at 52. The MP3 and AAC tasks started at `0x1b1d6c` run at
7 and the PCM queue at 6. The second processor decodes the bitstream. These
tasks do the remaining work on the main processor, about 203,000 ARM
instructions for each AAC packet and 122,000 for each MP3 frame in the host
fixtures. The artwork loader runs at 49, also ahead of the interface.

[slide_priority.c](slide_priority.c) raises the interface to 7 from the slide
clock at `0x202cec` until `0x202100`, which ends every slide. It then shares
the processor with the decoder in arrival order and runs ahead of file, disk
and artwork work. A decoder that is already running still finishes its queued
packets first. The PCM queue stays ahead of both. No other task's priority is
written. The loan needs all of these at the start and at each message:

- The song is paused, or is playing with at least 4,000 ms left. The elapsed
  time can be a 500 ms tick old.
- The engine's format byte at `+0x2e34` is MP3 (0) or AAC (10). The file
  parsers at `0x25f968` and `0x278058` write it. Other formats keep Apple's
  order because their block length is not known here.
- At least 12 of the 16 decoded slots are published (8) or queued to the
  output (9). That is at least 0.25 s at any sample rate.
- The level has not dropped three slots below its highest value. A drop
  returns the loan for the rest of that slide.

While a song is paused nothing drains, so only its state is checked. Format,
level and time left count again at the first message after it resumes.

Apple's active byte at transition `+0xb0` is the only record of a running
slide. A stop from any task clears it, so a cancelled slide cannot borrow
again, including one cancelled while it starts. Only the interface task changes
its priority, using the same task test as Apple's Music bridge at `0x1e9470`.
It reads the byte after raising itself and before every message. If another
task cancels during a message, the interface can stay at 7 until the next one.
It is then finishing that message or blocked. Only the slide's own timer and
window redraws run on the loan, since some native code, such as the decoder
stop at `0x4001d1ec`, polls a flag that another task clears. A slide whose
timer never arrives ends at the first message after 600 ms.

The display worker at 49 shares a lock with the slide. The call at
`0x1651b8` gives that lock Apple's own priority inheritance, so file and disk
work cannot hold up the worker while the slide waits for it.

Music events `0x63800027` and `0x63800026` run on the interface task, where
priority cannot help. During a slide `0x1eebcc` records them and returns. The
moving frames are snapshots, so the update shows at the end of the slide.
`0x202180` and `0x203108` are the only stores that clear the active byte. Each
now also wakes the interface through `0x13d6d4` if anything is recorded. The
recorded events then run together at Apple's priority, each once, time limits
first. The first message 600 ms after the earliest recorded event posts the
same wake-up, even if another slide is moving.

The wake-up carries a static object and no event. Apple's handler at
`0x13d368` calls the object and skips a null event, so nothing is allocated,
constructed or freed. Apple's event constructor at `0x1300f4` does not check
its allocations and writes through address 0 when they fail. Only the fixed
message pool or the queue can refuse a wake-up. The events then stay recorded
and the next message tries again.

`test_slide_priority_native.py` creates the tasks with Apple's kernel
services and runs its slide start and stop. A second task cancels at 2,562
instruction boundaries, including Apple's own and those inside the drawing
lock, and at 8,002 more with Music events arriving or held. The reverse order,
where the interface preempts a stop in progress, is covered as well. 400
seeded random schedules check the same rules. Other tests cover the order of
ready tasks, each limit, the display lock and a decoder that gets no time
during the loan, with single messages of up to 200 ms. Posting, the message
pool, dispatch and event deletion are Apple's code. Any heap allocation in a
wake-up or write into the OS image fails the test. Drawing, timers, the kernel
queue and Music's two handlers are supplied. Device timing is not measured.

### Regression coverage

`test_playlist_cache_native.py` executes original and patched ARM and checks:

- All 240 ordinary pointer slots and four special representations, separately
  and in populated/sparse combinations, with unrelated-field sentinels.
- Native destructor order, callbacks populating later and already-passed slots,
  final return value, callee-saved registers and stack balance.
- Native queue cloning with filtering, reverse order, selected-song mapping,
  shuffle exclusions, empty results, allocation failure and actual notifications.
- Playback queue creation through refill, duplicate track references, observer
  changes to source order and subsequent reverse lookup.
- An empty-cache instruction budget and rejection of changed native contracts.
- For r20, the scan against the helper alone: empty queues with unowned
  neighbors set, each of the 244 owned words with three values, a fully
  populated cache and the mutating-destructor case, comparing return value,
  destructor calls, queue memory, callee-saved registers and cost.

The exact-package verifier runs these tests alongside the feature, alarm, arena
and preservation suites. Device song-opening, playback, Back navigation and
repeat selection remain separate checks; see
[current hardware status](../../docs/KNOWN_ISSUES.md).

## Script-global lookup

Native symbol resolver `0xd6220` scans explicit function IDs at
`0xd6308..0xd6344` before resolving globals. Stock has 15 explicit functions;
the extension adds 13. Without the fast path, ordinary Album row navigation
executes 351 extra loop iterations (2,457 ARM instructions) in the measured
fixture, despite using unchanged stock scripts.

The checked branch at `0xd62f0` replaces `0xe59f210c` with the linked
`ipod55g_script_globals` trampoline. Only decoded atoms 5010 through 5092
skip the function search and resume stock global resolution at `0xd6348`.
All other atoms reload the displaced literal `0x108317b0` into r2 and resume
at `0xd62f4`. The 40-byte trampoline has no writable data, retained pointers,
cache, allocation or resource mutation. It preserves r0, ip, lr, sp and all
callee-saved registers. Both native continuations overwrite its condition flags.

This optimization requires a disjoint native symbol layout. After resource
merging, `script_globals.apply` verifies native instructions/literals, implicit
function base 3961 and endpoint 5010, physical function ordinals, no explicit
function in `[5010,5093)`, and a footer declaring 83 implicit globals and zero
explicit globals. It also checks every trampoline word and branch target before
patching. The independent package auditor repeats the instruction and resource
contracts without importing the installer. Global/footer bytes remain unchanged.

Matched evidence is retained in `build/ipod55g-final-navigation-01/`:

- `resolver-receipt.json`: all 65,536 16-bit atom IDs plus nine malformed,
  negative or overwide values resolve identically; all 18 matched navigation
  profiles preserve UI/query/playback, history, keys, drawing and allocations.
- `resolver-edges-receipt.json`: 64 matched cases cover metadata/source/index
  allocation failures, blank and 255-unit metadata, Unicode/case/whitespace,
  non-track entries, suppression, old history, Back and Home.
- `navigation-receipt.json`: 32/256/2,048-track indexing scales linearly, with
  one predicate pass; 40 alternating Browse/Back cycles have no growth in
  equivalent live-allocation states while freed query indexes are poisoned.

In the matched prototype at 32 tracks, ordinary Album row navigation decreases
from 101,963 to 96,590 instructions; Artist decreases from 103,290 to 97,519.
First Browse Album decreases from 805,884 to 759,752. These are ARM instruction
counts with supplied allocator, storage, display and OS boundaries, not device
latency. `test_script_globals.py` verifies the production linked hook, and
`verify_release.py` reruns it against the exact packaged image. Quick Scroll has
a separate [entry-threshold contract](#native-quick-scroll).

## End-of-track handover

Decoding, trimming and output remain stock in every release. r22 changes
only when the disk is powered around a track's end; see
[r22 disk hold](#r22-disk-hold). The stock decision to request
the next track is made in the Music UI, not in the audio engine. Its event
handler at `0x1eeb54` owns a timer at UI `+0x490`, set to 500 ms at
`0x1ec51c`. Each tick, and event type `0x23`, calls `0xa13c4` → `0xa13e8` →
`0xd19d0`. While the engine reports playback, `0xd19d0` reads the position
through `0x10bee4` and calls Next Track (`0xac148`) once it reaches the
threshold at player `+0x29a0`. When the engine no longer reports playback it
calls Next Track without that comparison.

The threshold is the track's stop time or, when that is zero, the total at
`+0x2998`, and is never above the total (`0xad194..0xad1bc`,
`0xd1f88..0xd1fb0`). The total comes from the playback time table.
When there is no existing table, `0xeba1c` sets up one 20-byte entry for
the selected track with start, stop and length from track `+0x5c`,
`+0x60` and `+0x58`. The last field is the database length `mhit+0x28`
in milliseconds. The loop at `0xeba54` accumulates the table durations.
Its count at player `+0x2748` need not be the queue length.

The engine reports its state through messages handled at `0xa05a8`. A type-0
message stores its first payload byte as the engine state at global `+2` and
posts event `0x23` to the registered listener through `0x13d6d4`. The Music
UI's `0x23` handler at `0x1eeb80` runs the same check at once only when
`ui+0x6dc`, `player+0x233` and `player+0x234` are all zero; otherwise the
check waits for the next 500 ms tick. Next Track's core is `0xac4c4`, which
picks the following track and hands it to `0xac6f4` or `0xeb610`. What those
two do inside the engine, and how much decoded audio is still buffered when
the engine reports, were not traced.

### Withdrawn r21 length correction

A host can store a length that runs past the audible samples. In the
reporting library, files without a gapless tag received a length up to 25 ms
beyond the audible span, and the user heard gaps on two continuous albums of
that kind and none on one whose lengths are exact. r21 therefore replaced the
load at `0xeba4c` so the time-table length became the audible sample count
when the record had one within 100 ms of the stored length. The user flashed
r21 and reports the same album still gaps. The length was not the cause, or
not the only one; the change is removed from the source, and the later candidates r22 to r25 are built on r20. The
r21 archive, its sources and its tests remain as evidence under
`build/ipod55g-oemplus-r21-attempt-02/` and
`build/ipod55g-r21-withdrawn-01/`.

### Handover diagnostics

`build.py --diag` produces a diagnostic image, not a release:
`verify_package.py` rejects it, About shows `1.3 / d18`, and its manifest
says so. It is the same build plus [diag.c](diag.c) and
[diag_hooks.S](diag_hooks.S). Thirty-one native instructions become branches to
trampolines that restore every register and the condition flags, run the
displaced instruction and continue:

| Site | Event recorded |
| --- | --- |
| `0xa05c8` | Engine message: type and first payload word |
| `0x1eeb80` | Music UI receives event `0x23`, with the three gate flags |
| `0x1eebfc` | 500 ms Music UI tick |
| `0xa13e8`, `0xa15e0` | Periodic check entered; its pre-cache block finished |
| `0xd1a14` | Engine state as mapped by `0x113e10` |
| `0xd1ac4` | Threshold and position compared |
| `0xd1b58` | Early-handover gates: stream `+0x2b8`, `+0x2b9`, `+0x2b6`, `+0x2a4`, `+0x2a8`, `+0x2ac` and settings `+0x7e0`, `+0x7e1` |
| `0xac148` | Next Track requested at the end of a song |
| `0xac4c4`, `0xac6f4`, `0xeb610` | Next Track core and the routine it hands the track to |
| `0xa1494`, `0xa14b8`, `0xa14c8`, `0xa14f0`, `0xa1520`, `0xa1534`, `0xa1548`, `0xa155c`, `0xa1580`, `0xa1594`, `0xa15a4`, `0xa15c8` | The twelve tests of the next-track read-ahead block in `0xa13e8`, ending with the request `0x87cec` |
| `0x120ee0`, `0x121004`, `0x225594` | Native file open (descriptor, path length and the four characters before its last dot), seek, and any read that takes 15 ms or more, or 2 ms or more around a track change (descriptor slot, bytes read, duration, position after the last seek, how that seek was made, caller). From d15 the bytes and the position count what the native read stored for its caller, whatever status it returned; earlier builds counted what was asked for, so a short or failed read moved the position too far. Log version 4 tells an absolute seek from no seek since the open; versions 2 and 3 wrote the same value for both |
| `0x94e6c`, `0x94d80` | Power-client messages (client, value, caller), always for clients 5 and 6 and otherwise around a track change. Log version 3 keeps 24 bits of the caller; version 2, written by d05 to d09, kept 20 and so shows a vote cast from extension code 0x400000 too low |
| `0xfc4fc`, `0x95f50` | Every type-0 cache range requested (file offset, length) and removed |

The open and read sites are whole-call wrappers: the trampoline calls the
native routine and returns its result. Neither routine reads stack arguments.
The tick also samples settings `+0xb80` and keeps its changes.

Each event carries the native microsecond timer (`0x60005010` through
`0xa0b10`). Ticks, checks, comparisons, gates and the once-a-second position
messages are kept for three seconds after an engine state message and, during
playback, while the last compared position was within three seconds of the
track's end or 1.5 seconds of its start; the rest are always kept. The
read-ahead sites record nothing themselves: each pass of the block is reduced
to the last test reached, its value, how many following tracks were found
already cached and the first track examined, and that outcome is kept when it
differs from the previous pass. A pass longer than 20 ms is also kept. The ring
holds 2,048 events in the extension's zeroed memory. Nothing is written while
the engine reports playback. On a tick at least three seconds after the engine
reports paused or stopped, changed contents are written, and written again
after any later tick that finds events other than that write's own open and
receipt, to
`iPod_Control\handover.log` (32,784 bytes) with the open, write and close
calls the native Preferences writer uses (`0xa449c`, `0xa4d84`, `0xa4400`),
from the same Music UI task that already calls that writer at `0x1ee91c`.
`diag.py <file>` prints the log with intervals and also reads the first
version's 512-event log.

`test_diag_native.py` executes every hooked instruction in a release image and
a diagnostic image from identical register, flag and stack state and requires
identical results, and checks the event rules, ring wrap, the file calls and
their arguments, a failed open, the unchanged native heap, and that the
diagnostic build edits no native word a release leaves alone except its
sites. The fixture supplies the clock and file calls. It does not show what
the hooks or the file write cost on the device, so recorded timings include
that unmeasured overhead.

### First device log

The user flashed the first diagnostic version, d01, and played the reported
album on Now Playing. Its log (`build/ipod55g-diag-d01-log-01/`) holds the
last 44 seconds, because that version let the position messages keep its
window open. It contains two end-of-song changes of that album, tracks 3 to 4
and 1 to 2, with manual track starts between them:

| Observation | Change 3 to 4 | Change 1 to 2 |
| --- | --- | --- |
| Engine reports stopped (type 0, payload 2) at a position short of the stored length by | about 656 ms | about 646 ms |
| Music UI receives event `0x23`, all gates zero, after | 0.5 ms | 0.6 ms |
| Next Track requested after the engine report | 0.6 ms | 0.7 ms |
| Next Track core flags; start-routine flags | `0x10`; 0 | `0x10`; 0 |
| Engine reports playing after the start request | 15 ms | 15 ms |
| Type-4 message, type-1 message, first position message after the start request | 332, 591, 800 ms | 339, 591, 803 ms |
| Position of the new track starts advancing after the engine's stopped report | about 1.19 s | about 1.17 s |

For the three manual starts in the same log the type-1 message follows the
start request by 55 ms and the first position message by 96 ms, and for the
one start with later position samples the position began advancing about
0.43 s after its request. Start times of the position are extrapolated from
the half-second samples.

The Music UI therefore reacts to the engine within a millisecond; its timer
and gate flags did not delay either change. Both changes are a stop followed
by an ordinary start: the engine stops about 0.65 s short of the stored
length and the next track's position does not move until about 1.2 s later.
Whether the remaining 0.65 s is played or discarded is not visible in the
log.

The stock check has a second, earlier request that neither change took.
After the comparison above, `0xd1b44..0xd1bdc` requests Next Track while the
engine still plays, once the position is within 500 ms of stream `+0x2a4`
(or within half the `+0x2a8..+0x2ac` span when settings `+0x7e1` is set),
provided stream `+0x2b8`, `+0x2a4` and `+0x2b6` and settings `+0x7e0` are
nonzero and stream `+0x2b9` is zero. `0xac148` then finds stream `+0x2b8` set
and adds flag 8, which the core turns into start flag `0x20`. In both logged
changes the engine's stopped report arrived more than 500 ms before the
stored end, ahead of that window, and the core flags lacked 8.

### Second device log

The user flashed d02 and played three changes of the reported album and
nineteen of an album reported to play without gaps, all reached by letting
each track finish (`build/ipod55g-diag-d02-log-01/`, with `summarize.py`).

- The early request is not how this firmware joins tracks. All 220 gate
  samples on both albums read stream `+0x2b8` 0, `+0x2a4` 0 and settings
  `+0x7e0` 0. Every change on both albums is the same sequence as in the
  first log: engine stopped, Next Track with core flags `0x10`, start flags 0.
- The engine reports stopped with 625 to 703 ms of the stored length left,
  and in twenty of the twenty-two changes the next track's position starts
  moving 640 to 700 ms after that report. Position is reported in steps of
  about 23 ms and sampled every half second, so this places the new track's
  start at the end of the old track's remaining audio to within about 50 ms.
  That includes all three changes of the reported album. In these changes
  the type-1 message follows the start request by 56 to 63 ms.
- The two exceptions are the changes into and out of the one 48 kHz track
  among 44.1 kHz tracks. There the type-1 message follows the start request
  by 347 and 362 ms and the new position starts 70 to 110 ms late.
- The two changes in the first log, on the same album and between the same
  tracks, had the type-1 message 591 ms after the start request and the new
  position about 0.5 s late. In that session the user had skipped between
  tracks and sought to 24 s before the end of the second one; the history
  before the first is not in the log.

`gap_from_position.py` turns the position samples into a gap for each
change: the time the next track's first sample played, minus the time the
finished track's first sample played plus its audible length from the
database sample count. The nineteen same-rate changes of the clean album
give +15 to +26 ms for sixteen and about +50 ms for two, which is the
method's offset and scatter; the reported album's three changes give +0,
+51 and -34 ms, inside that scatter. The two sample-rate changes give +108
and +119 ms. Applied to the first log, the same two tracks give +572 and
+538 ms.

So an uninterrupted change on this album is on time within the log's
resolution, and both late changes recorded so far are about 0.55 s and follow
a late start of the next track in a session with skips and a seek. What
makes that start late has not been traced; d03 records the read-ahead
decisions for it. The log cannot show a gap of a few tens of milliseconds or
one inside the decoded audio.

### Third device log

The user flashed d03 and played 21 consecutive tracks of a third continuous
album without seeking (`build/ipod55g-diag-d03-log-01/`, with `analyze.py`).
Eleven of the twenty uninterrupted changes have a gap of 340 to 384 ms; the
other nine are within the method's scatter. Every gap follows a start whose
type-1 message arrives 572 to 576 ms after the start request, and every
on-time change follows one at 57 or 58 ms. Each late start also has one
pass of the periodic check lasting about 147 ms, a third of a second after
the request, spent before the read-ahead block's third test.

The read-ahead itself ran in every track: the request `0x87cec` for the next
track returned 0, and the request for the track after it returned `0xff94`.
All tracks are 44.1 kHz AAC of one kind, so neither a missing read-ahead nor
a format change separates the late starts from the others.

What separates the albums is the size of the file header. In each of these
files the `moov` box precedes the audio and holds the embedded cover art
(`layout.py` reads box headers only):

| Album | Art per track | Audio begins at | Late starts recorded |
| --- | --- | --- | --- |
| Reported clean | 0.07 MB | 0.22 MB | 0 of 17 same-rate changes |
| Third album | 1.31 MB | 1.33 MB | 11 of 20 |
| Reported album | 2.70 MB | 2.75 MB | 2 of 5 |

The second album the user described as gapping occasionally carries 1.2 to
1.4 MB per track. This is an association across four albums, and no file
has been changed to test it.

Within the third album the late starts separate cleanly on time since the
last read-ahead activity: every on-time change came 17 to 37 s after the
last recorded read-ahead request, every late one 41 s or more. That points
at a read the start still needs, served quickly while the storage is awake
and slowly once it has idled. The cache loader is the task at `0xe1dbc`,
woken through `0xb66c4`; it opens each entry's file and reads its pending
ranges in pieces of at most `0x1e000` bytes. Which read a start waits on, and
on which file and offset, is what d04 and d05 record.

### Fourth device log

The user flashed d04; it booted and played. The log
(`build/ipod55g-diag-d04-log-01/`, with `reads.py`) covers six uninterrupted
changes of a fourth album whose files carry 0.06 MB of art. All six starts
are on time, with the type-1 message 59 or 60 ms after the request, including
two whose last disk activity was 40 and 47 s earlier. It therefore holds no
late start, and shows how an on-time one looks:

- While settings `+0xb80` is 1 the loader reads the whole next file in one
  burst, 3.0 to 4.4 MB in 0.3 to 1.1 s, in pieces of `0x1e000` and `0x7f80`
  bytes, and the flag returns to 0 about a second later. Four of the six
  loads began 18 s before the track's end, matching the 20,000 ms rule in
  `0x91054`.
- A start opens the same numeric name four times within 50 ms. The names
  rise by 824 per track and are not file paths; the reads that follow are
  `0x8000` bytes about once a second for 2 to 3 ms, the bit rate of the
  playing track. These look like reads of the cached copy, not of the disk.

d04 indexed its seek table by descriptor and descriptors proved to be
multiples of four up to at least 248, so it recorded no read positions, and
the once-a-second reads filled the ring. d05 indexes by descriptor slot,
keeps short reads only around a track change and adds the power-client
messages the loader sends through `0x94e6c` and `0x94d80`.

### Fifth device log

The user flashed d05 and played four tracks of the reported album, seeking
toward the end of each (`build/ipod55g-diag-d05-log-01/`, with `reads.py`).
Two of the three end-of-track starts are late, with the type-1 message 596
and 598 ms after the request, and the log shows why:

- While a track plays, the read-ahead request for the next one loads a
  prefix of its file and stops. Twice the prefix was 2.62 MB and once
  5.77 MB. The file's `moov` box, with its cover art, is 2.75 MB, so audio
  begins beyond the smaller prefix.
- At each late start the first read past the cached prefix, a few bytes at
  file offset 2,754,420 where `moov` ends, takes 458 ms. It is the only slow
  read in the start; the reads after it take 2 to 14 ms. Settings `+0xb80`
  is 0 until the loader runs afterwards.
- The on-time start follows the 5.77 MB prefix, which covers the same offset,
  and has no slow read.

So a late start is one read from an idle disk, needed because the start of
the audio was not in the prefix. The prefix is whatever the cache could give
when the request was made. Requests made a second or two into a track, while
the playing file still fills the cache, get the least, which is why the
third log's late starts were exactly those whose request came 41 s or more
before the change. A file with a small header has its first audio inside any
prefix seen so far.

### Sixth device log

The user flashed d09 (r23 with the recorder) and played the reported album's
tracks 6 to 12 on Now Playing, the first five without touching them
(`build/ipod55g-diag-d09-log-01/`, with `gap.py`, `continuity.py` and
`timeline.py`). Each file is 7.4 to 10.8 MB with audio starting near 2.7 MB.

- All six recorded changes are clean. Computed from the logged positions the
  gaps are +4, +1, +47, +8, +43 and +48 ms, the range clean changes
  have always given; the same album gapped by 330 to 680 ms before. The
  type-1 message follows each request by 57 to 62 ms.
- At four changes the next file had r23's two ranges, the 294,912-byte head
  and a window of one to six blocks starting at the audio. Those starts read
  nothing from the disk, and the head was removed 0.6 s after each.
- At the other two the pool had one free block when the request was made, so
  the head took it and no window was requested. Their audio came from the
  disk at the change. The r22 hold had requested power 2.3 s earlier and
  those reads took 4 to 52 ms, not 458 ms. So the hold does keep the disk
  usable across the change on this unit. The task behind the two power
  calls was traced afterwards; see [the power vote](#the-power-vote).
- The hold requested power 1.9 to 2.3 s before every change, with the 5 s
  release, as written.
- No track stalled. For each of the five untouched tracks the time of its
  first sample, measured from positions at its start and again at its end,
  agrees within 43 ms.

One thing the log shows that is not a fault but costs something. Exactly
107.4 s after each start, and again at 226.3 s in the one track long enough,
the decoder reads 512 bytes of the sample-size table (near file offset
21 KB, moving 20,480 bytes each time). That part of the file is no longer
cached, the disk is off, and the read takes 456 to 477 ms. The audio does
not notice. The stock slide `0xb08d4` then acts as it is written to: an
entry has one sliding range, and a wanted position (`+0x38`) below its start
moves the range's start down to that position or lower
(`0xb0968..0xb099c`) and reloads it through `0x1153d4`. So the range moves to 21 KB and is grown to
eight blocks, which loads cover art, and every unreferenced entry, the next
track's included, is dropped (`0x10bc70`). About a second later the audio
reader misses, the same code moves the range back to the audio
(`0xb09a0..0xb09c0`), and the read-ahead requests the next track again.
Two of those later requests found one free block.

This was first written up as stock behaviour that would happen to any file
once its range had moved past its tables. That was wrong, and a later trace
shows why: the stock parser asks the cache to keep `moov`, and with one
range from byte 0 a later table read then leaves the slide alone. The
request fails when no range holds all of `moov`, which is the case for a
stock prefix shorter than the art and for every r23 or r24 start from a head
and a window. So r23 and r24 do have this cost on art-heavy files, as stock
has when its prefix ends inside the art. [r25](#r25-keeps-an-mp4-head)
keeps the head so that the read is served from memory.

A pass whose file cannot be given any range still runs r23's box walk
first: ten times in the first 440 s of this log, 3 to 13 ms each from the
open to the first request, with the cache lock `0x1081e070` held by native
`0x87cec`. r24 asks the pool first and with nothing free makes the stock
request without opening the file.

### Seventh device log

The user flashed d11 (r24 with the recorder, log version 3) and played the
reported album from track 1 on Now Playing without touching it
(`build/ipod55g-diag-d11-log-01/`, with `gap.py`, `continuity.py`,
`timeline.py`, `pool.py` and their outputs).

- All four recorded changes are clean: +9, +15, +16 and +13 ms from the
  logged positions. The three tracks played from start to end agree on
  their first-sample time within 12 ms.
- The every-check vote runs as written. Where the next entry was not
  complete the hold voted four, five and four times, about 500 ms apart,
  the first 1.9 to 2.3 s before the change, each a hold followed by the
  5 s release. The callers are logged whole, `0x73b3b0` inside the routine
  and `0x73b3fc` in its hook, which the routine's tail call returns to.
- At the first change the next file had only its head, and its audio came
  from the disk in reads of 3 to 48 ms. At the second the file's window
  reached its end, the entry was complete and the hold cast no vote; the
  start read nothing from the disk. The last two had the head and a window
  of nine and five blocks, with the votes cast because the entry was not
  complete.
- The loader cast no vote of its own in the last three seconds of any
  track, so the case the every-check vote exists for, a loader release
  replacing the hold, did not occur in this run. It stays covered by the
  native task test only.
- The pool check works. Thirteen passes found no free block, and the file
  asked for was opened before none of them. `pool.py` gives 25 of 25 opened
  first for the d09 log.
- The table read described in the sixth log is unchanged: five reads
  of 457 to 496 ms from a stopped disk in the middle of tracks, each
  followed by the stock reload, none audible in the positions. The first
  track, started from the menu with one range from byte 0, has none: its
  table reads at the same two moments take 17 ms with no range requested
  after them. [r25](#r25-keeps-an-mp4-head) follows from that difference.

### r22 disk hold

Native `0x91054` runs from the position check on each Music UI tick while
the disk is idle. When the next track has no cache entry it waits until less
than the playing entry's lead remains (`+0x174`: 20,000 ms, or 12,000 above
1,000 kb/s, or 7,000 for a flagged kind), then calls `0xb66c4` once; the
loader requests disk power and the read-ahead runs. When the next track has
an entry it does nothing, however little of the file the entry holds.

The native code requests disk power with two messages. `0x94e6c(client, 0)`
powers the disk for a client and `0x94d80(client, ms)` schedules that
client's release: the loader sends client 6 with 500 ms (`0xe1e14`,
`0xe1e20`), and the read-ahead sends client 2 with 250 ms (`0x927e0`,
`0x92820`, `0xabfa4`). In the fifth log both 458 ms reads came 8 and 10 s
after the last disk use, so the disk is switched off well inside the native
20 s lead.

r22 replaces the `bl 0x91054` at `0xd1b40` with a call to
[handover_hold_hook.S](handover_hold_hook.S), which runs native `0x91054`
with the same arguments and then [handover_hold.c](handover_hold.c). Native
`0x91054` is not modified. Inside the last 3,000 ms of a playing track, once
per track in r22 and r23, the routine finds the next queue entry (`0x196418`, `0x1968c0`)
and its cache entry (`0x99ca4`). If there is no entry, or native `0x904d4`
under the cache lock `0x1081e070` reports it incomplete, it sends client 6's
power message followed by a 5,000 ms release. A complete entry, no next
track, a paused or stopped engine and any position outside the lead send
nothing. The r22 routine is 352 bytes with a 40-byte hook and one word of state.

The intent is that the disk is powered from about 2.5 s before the track's
end until about 2 s after it, so the first read past the prefix costs
milliseconds. r22 does not enlarge the prefix. The cost is a few seconds of
disk power per track whose successor is not wholly cached; on a mechanical
disk that is a spin-up, and 3 s may be too short for one.

#### The power vote

When r22 was written the receiver of the two messages had not been found,
and the hold was recorded as an open exception to the rule that native
services are reused only where their contracts have been traced. It has
since been traced, and the exception is closed.

Both routines build a 36-byte message (kind byte at `+0x10`, client at
`+0x14`, time at `+0x18`, a caller value at `+0x20`) and send it with
`0xa6770`, a kernel call (`0x84644`, operation 4) that queues it on queue
`0x14` and waits for the reply. The task at `0x284b0c` is the only reader of
that queue (`0x284b64`, `0x284b78`). It keeps a held flag (`0x1086bedc`) and
a remaining time (`0x1086bf0c`) for each of 45 clients. On each pass it:

- waits for a message, for at most the longest remaining time of any held
  client, or without limit if a held client has none;
- subtracts the time that passed from every held client that has a time, and
  clears the flag of each that reaches zero (`0x284bd8..0x284c1c`);
- applies a message. Kind 0, from `0x94e6c`, sets the client held with no
  time limit and marks the request granted. Kind 2, from `0x94d80(client,
  ms)`, replaces the client's remaining time with `ms + 1` and does not
  change the flag, so it is a release for a client already held and nothing
  for one that is not; a time of zero releases at once
  (`0x284c68..0x284c98`). Kinds 1 and 3 to 6 are other requests and are not
  used here;
- posts whether any client is held (4) or none is (2) to the event object
  from `0x25a974(0x40)`, and replies to the sender (`0x284d48..0x284e48`).

So a vote is per client, a later timed message replaces an earlier one, and
the disk is wanted while any client is held. The native loader and r22 both
use client 6: a loader pass during r22's five seconds replaces them with the
loader's own 500 ms. That is the answer to the question left open above. What
the receiver of the posted event does to the disk was not traced further;
the [sixth device log](#sixth-device-log) shows the effect, reads of 4 to
52 ms at the two changes that needed the disk.

#### r24 votes on every check

r24 removes the once-per-track rule and the state word. Inside the last
3,000 ms of a playing track every position check, about one each 500 ms,
looks up the next track again and casts the vote again unless the entry is
complete by then. A loader pass in those seconds can therefore shorten the
hold only until the next check. The routine is 304 bytes with the same
40-byte hook and no state. The installer and the validator also pin
`0xa6770` and the whole task `0x284b0c..0x284e4c`.

`test_handover_hold_native.py` executes the hook and routine for a missing,
partly loaded and complete next entry, both sides of the lead, no next
track, a paused or stopped engine, repeated checks and an entry that becomes
complete between checks, and checks the order of the native calls and that
native `0x91054` runs first with the same arguments. It also runs the native
task's own loop on the two messages, one pass at a time with the kernel
calls supplied: a vote holds a client, the timed message replaces its
release, the loader's pair cuts a single vote short and a repeated vote
restores it, clients are independent, and the disk stops being wanted when
the last release runs out. The fixtures do not show the disk itself. The
[sixth device log](#sixth-device-log) does, for diagnostic d09 with the
once-per-track vote: at the two changes where the next track's audio was not
cached, the reads at the change took 4 to 52 ms and there was no gap. The
[seventh device log](#seventh-device-log) shows the every-check vote on
diagnostic d11: four or five votes before each change that needed one, none
before the change whose next entry was complete, and no gap. No loader vote
fell inside a lead in that run, so the replacement case rests on the native
task test.

#### r25 votes only when the start is not cached

Native `0x904d4` calls an entry complete when the node holding the file's
last byte is loaded to its end. That is more than a start needs, so r22 to
r24 voted at nearly every change. In the seventh log two of the three voted
changes started from a head and a window of nine and five blocks and read
nothing from the disk, yet client 6 was held for about seven seconds
around each, from the first vote to five seconds after the last.

r25 casts no vote either when the cache holds what a start reads, tested
under the same cache lock:

- the first `0x40000` bytes are loaded in a node at offset 0. That is what
  the MP4 parser reads; an MP3 start reads ten bytes;
- those bytes give the audio offset: the end of `moov` when `moov` follows
  an `ftyp` of at most 4 KiB, or ten plus the ID3v2 size bytes as native
  `0x277a60` adds them;
- 512 KiB from that offset, or the rest of a shorter file, are loaded in one
  node, counted from the 32 KiB piece the stream fetches there.

It reads the nodes with native `0x99c00` and `0x99c54` and the first
block's bytes at block `+0x10` (`0x9b880`). A node of type 2 anywhere, as
`0x904d4` also refuses, a type other than 0 or 1 on either node, any other
file layout, a malformed size and anything not yet loaded leave the vote as
r24 casts it.

Neither test counts unless the [start gate](#r25-keeps-an-mp4-head) will
reuse the entry: its first type-0 range starts at byte 0, or r25's own
answer to the gate accepts its kept head. An entry whose range has slid
does not pass, so a track that follows itself or comes round again while
still cached gets the vote: native code is about to load it from the disk.
r22 to r24 cast none there when the entry counted as complete. The hold
routine, the gate routine and their two hooks are one block of 1,268 bytes
with no state.

The evidence that such a start needs no disk: the four and three starts
from a head and a window in the sixth and seventh logs, and the second
log's uninterrupted changes on r20, which has no hold, where a stock prefix
held the audio start. `test_handover_hold_native.py` runs the routine with
the native lookups on node lists for a head and a window, a stock prefix
on both sides of the 512 KiB, an ID3 head and window, a kept head, short
files, other layouts and malformed sizes, and for complete entries the
gate will and will not reuse. It runs the gate routine alone and native
`0x87b94` around it, with stock's own gate beside it, on twelve node lists:
new entries, a kept head with the window at the audio, slid, still loading
or gone, a head without a block, stock's arrangement after its first slide
and a head with nothing recognizable in it. `test_read_ahead_skip_native.py`
follows one track with the native allocator: loaded as a track about to
play, reusable, head kept, still reusable with the parser's read and the
first audio copied from memory, and no longer reusable once the slide has
freed the blocks behind the reader, beside stock on the same file. Not
shown: an r25 change on a device, and any MP3 start.

### Stock file cache

Traced to find a way to load the next track's audio without its cover art.

- The pool at settings `+0xb94` is made of 512 KiB blocks; `0xb0280` sizes it
  from `0x9d9d0()` rounded up to whole blocks. The fifth log shows twelve
  blocks on the reporting unit: every load is a whole number of 524,160-byte
  pieces, the playing track never holds more than twelve, and read-aheads got
  five or eleven.
- A cache entry holds one file. `0x1153d4` requests its data: first the whole
  file as one type-0 range (`0xfc4fc(entry, 0, size, 0)`), and if the pool
  cannot supply that, a prefix of `min(size, free pool bytes)` from the same
  offset. `0xa8d38` allocates a range's blocks all or nothing. So the
  read-ahead prefix is exactly the blocks free when it is requested.
- The loader task `0xe1dbc` fills pending ranges in pieces of at most
  `0x1e000` bytes; a type-0 or type-1 range is pending while its loaded count
  differs from its length (`0x10e904`). Type-3 ranges are written, not read.
- Ranges and reader views (type 1, with their parent range at `+0x18`) sit in
  one list per entry ordered by file offset (`0xa29cc`). `0x99c00` finds the
  range that contains a read.
- For the playing track, `0x10e994` compares the play position with the time
  at which the loaded range ends and calls `0xb66c4` inside the entry's lead;
  `0xb08d4` then slides that entry's first type-0 range forward: it frees the
  blocks behind the reader's first view (`0xfd188`), moves the range's
  offset, extends it from the pool, and drops every unreferenced entry
  through `0x10bc70(settings, 1)`. It acts only on entries with a use count
  and only on type-0 range index 0.
- One path of that slide uses a register it has not set. When the wanted
  position is inside a fully loaded range and the first block does not end
  before it, so nothing can be freed, `0xb09ec..0xb09fc` goes to the
  comparison at `0xb0a48` with r8 as the routine's only caller, the
  periodic check `0xa13e8`, left it: a track record pointer, or whatever
  that routine's own caller held. Unless that happens to equal the range's
  offset, the range is given that value as its offset and reloaded there,
  and the next read that misses moves it back. The seventh log has one
  case, 384 ms after a table-read reload: the range is removed and
  requested again at offset 1 KB, and half a second later at the reader's
  position. [r25 sets that register](#r25-gives-the-slide-its-missing-value).
- `0x904d4` calls an entry complete when the range holding the last byte is
  loaded to the end of the file.
- `0x1153d4` refuses a partial load outright when the entry's kind flag
  (`+0x171`, from track byte `0x8b` bit 5) is 1, under 3 MiB of the pool is
  free and the file is at least 3 MiB (`0x1154bc..0x1154d8`).
- The loader reads into a range's blocks holding only the entry lock at
  `+0x10` (`0xe1ff4`); views are added under the one at `+8` (`0xa8c9c`).
  Stock paths that free blocks of a live entry hold both (`0xb091c`,
  `0xb0924`).

With the reported album's files, 2.75 MB of art precedes the audio, and five
free blocks hold 2.62 MB: the whole read-ahead is sample tables and cover
art.

### r23 read-ahead skips embedded art

r23 changes the read-ahead request only. [read_ahead_skip.c](read_ahead_skip.c)
replaces the first request in `0x1153d4` (the `bl 0xfc4fc` at `0x115438`).
For a read-ahead of a following track (that routine's evict argument 0 and
read-ahead argument 1) it opens the file with the native calls the loader
uses, reads box headers, and looks for `ftyp` of at most 4 KiB followed by
`moov` containing a `udta` box among its first sixteen children. When that
`udta` box leaves at least 1 MiB to skip, it requests two type-0 ranges:

- the head, from 0 to 64 KiB past the start of `udta`, at least `0x48000`
  bytes, rounded up to 4 KiB. The native parser reads `0x40000` bytes from
  the start of the file;
- the window, from 64 KiB before the end of `udta`, rounded down to 4 KiB,
  for the rest of the file or the free pool bytes, whichever is less. That
  is where the tags after the art and the audio begin.

The current track's own requests (until
[r25](#r25-skips-the-art-for-a-track-about-to-play)), every other file
layout, every read or open failure and a failed head request take the stock
request, as does the case in which stock would refuse a partial load of a
flagged kind. r23 and
r24 do not handle MP3 files with art in an ID3 tag;
[r25](#r25-read-ahead-skips-an-id3-tag) does.

The stock slide in `0xb08d4` takes type-0 range index 0, which by offset
order would be the head, and its reload path removes and re-requests that
one range. The `bl 0x99c54` at `0xb08fc` therefore calls
`ipod55g_read_ahead_window`, which keeps stock code away from an entry
while it has two type-0 ranges. An entry with one returns it as stock does.
With two it returns no range, so `0xb08d4` leaves the entry for its next
pass, while the reader is still inside the head, while the loader has not
finished the head, or while any view has the head as parent. Otherwise it
removes the head with native `0x95f50`, holding both entry locks, and
returns the window, now index 0. r23 adds 1,472 code bytes (r24, with the
pool asked first, 1,468; r25, 1,904) and no state, and
keeps the r22 disk hold for whatever is still not in memory.

An earlier r23 (`attempt-01` to `-03`, with diagnostic d08) removed the head
under one lock, returned the head to the stock slide while the reader was in
it, and did not apply the flagged-kind refusal. A review against the stock
code found all three before it was flashed; the private installer refuses
those archives.

`test_read_ahead_skip_native.py` runs both routines with supplied file
calls over real and malformed layouts, and runs native `0x1153d4`, the
native allocator, range list, containment, completeness and removal on a
twelve-block pool with five blocks free. There the stock request yields one
range of five blocks that holds the tables and not the audio start; r23
yields a one-block head and a four-block window that hold the tables, the
trailing tags and the audio start, and the gap between is not held. A file
without large art produces the same ranges as stock for every pool state
tried. The tests also cover the exact 1 MiB threshold on both sides, the
flagged-kind refusal, and that the head is kept while it is loading, viewed
or still being read.

Not shown by these tests: the stock loader filling two ranges, the reader
and parser working across them, the slide after the head is dropped, and
whether any view keeps the head alive. If a view did, the window of a file
larger than the pool would not slide. The diagnostic build records each
range requested and removed, and the [sixth device log](#sixth-device-log)
shows all of this working on the device: four starts played from the two
ranges with no disk read, the head was removed 0.6 s after each start, and
the tracks then played to their ends without a stall.

### r25 keeps an MP4 head

Traced to explain the mid-track read of the sixth and seventh logs.

- The MP4 open parser `0x22a054` walks the top-level boxes and, once it has
  seen `moov` and `mdat`, issues control `0x34` with the offset and size of
  `moov`: `0x20371c` calls `0xa8c9c(entry, offset, length, 1)`, a type-1
  request to `0xfc4fc`. It ignores the result. This happens once, at open.
- When a loaded node holds the region, the request makes a type-1 node that
  shares that range's blocks, with the range as parent. At the first slide
  `0xfd188` cuts those blocks out of the range and leaves the node with
  type 1 and parent 0; the range goes on behind it. Otherwise the request
  wants its own blocks, all or nothing, and returns 0 without them.
- The cache read `0x2038b0` does not move the wanted position (`+0x38`)
  for a read inside the entry's first type-1 node. Any other read sets it.
  It copies from the node that holds a read only when the read does not
  start below the offset of the first node in the entry's list
  (`0x203a24..0x203a3c`); otherwise, and when no node holds the read, it
  sets the slide flag `+0x156` (`0x203a54`) and reads the file directly.
- Teardown `0x10a4c4` frees a node's blocks when its parent is 0.

So a track started with one range from byte 0 keeps `moov` for its whole
life, six blocks for the reported album's files. After the first slide the
range is the first node in the list, at a higher offset than the kept node
behind it, so a table read is still read from the file; what the kept node
prevents is the move of the wanted position and the reload that follows.
That matches the seventh log's first track, whose table reads take 17 ms
at 4 KiB steps from a disk used 38 s earlier, with no range requested. With
a head and a window no node holds all of `moov`; the
request is not recorded, but every logged start of that kind later missed
its table read, so it did not get its blocks. r23 and r24 then removed the
head: the decoder's next table read, 107 s in, missed, moved the
wanted position to 21 KB and set the flag, and the slide reloaded the cache
from there.

r25 does not remove an MP4 head. At the moment r23 removed it (reader past
it, fully loaded, no node viewing it, both entry locks held) and when the
entry has no type-1 node at all, `ipod55g_read_ahead_window` sets the head's
type to 1 and its parent to 0, which is the node `0xfd188` leaves. From then
on `0x99c54` counts one type-0 range, the window, so the hook answers as
stock. The head is also the first node in the list, so table reads are
copied from it and do not reach the disk at all, which stock's kept node
does not achieve. Its block, two for very long tables, is held until
teardown where a normal start holds all of `moov`. An ID3 head holds no tables but is kept
in the same way, so that the entry stays reusable (see the start gate
below). An entry that already has a type-1 node has the head removed as
before. If the parser's request does find six free
blocks, the tables are kept by that node and the loader reads `moov`, art
included, as it also would for a stock prefix; r25 does not change that.

Two native routines look at an entry's first type-0 range without going
through the hook, and both were traced after a review asked.

- The start gate. Every start goes through `0x92750`, which asks `0x87b94`
  whether the track has a cached entry it can use: it must have a type-0
  range whose offset is 0 (`0x87bc4..0x87bec`). If not, `0x92750` casts a
  power vote and loads the file again through `0x87cec` with evict 1. A new
  entry passes, with one range or with a head and a window. An entry that
  is playing stops passing once its range no longer starts at 0: for stock
  at its first slide, about a minute into a file larger than the cache; for
  r23 and r24 when the head is removed, a moment after the start, so that
  starting the same art-heavy track again in its first minute reloads it
  from the disk where stock would not. r25 answers the gate's range lookup
  (the `bl 0x99c54` at `0x87bd0`) with `ipod55g_reuse_gate`: the stock
  range when it starts at byte 0, and otherwise the kept head, but only
  while that head is the entry's first node, has no parent, and the cache
  still holds what a start reads, by the same test the
  [hold](#r25-votes-only-when-the-start-is-not-cached) uses. The track then
  starts again from memory until the window's first blocks are freed, which
  is where stock stops as well. An ID3 head is kept for the same purpose.
  When the gate will not reuse an entry, the hold keeps the disk on for a
  track about to follow itself.
- The reclaim. `0x9aae8` frees cache blocks when another part of the
  firmware asks for some, first from other entries and then from the
  playing entry's first type-0 range through `0x112a5c`. That is the window
  once the head has been kept or removed. In the moment before, it is the
  head: the routine can free its leading blocks and move its offset, and
  where it trims the tail it sets the length and the loaded count to whole
  blocks, more than was loaded. The hook therefore keeps a head only if it
  still starts at 0, has blocks and ends on a 4 KiB boundary, and removes
  it otherwise. No head in the sixth or seventh log was altered: all were
  removed at 294,912 bytes.

`test_read_ahead_skip_native.py` runs this with the native allocator, range
list and lookups: after the hook the head is the entry's first type-1 node
with its block, a table read and the parser's read are found in it, the art
between is not held, the entry still counts as complete, a later request to
keep all of `moov` is refused, teardown returns every block, and the node
has the fields of one made by the stock request and `0xfd188`. It also runs
stock `0xb08d4` through the hook in its three cases, with the reader inside
the window, below its start and past its end: the window is freed, moved
and reloaded exactly as a single range and the head and its block are
untouched. And it runs the cache read `0x2038b0` itself on both
arrangements, with the stream and file calls supplied: after stock's first
slide a table read seeks and reads the file and asks for the slide, with
the wanted position unchanged; with r25's kept head the same read is
copied from memory and nothing else happens. It runs the native reclaim on
an entry whose head is still its first range, which leaves the head
claiming its whole block, and the hook then removes it. Not executed: the
loader. r25 boots on the reporting unit; no log of it exists.

### r25 gives the slide its missing value

The stock slide `0xb08d4` reads r8 on one path before setting it, as
described under [Stock file cache](#stock-file-cache): with the wanted
position inside a fully loaded range and no block to free, the range's
offset is compared with whatever the caller left in r8, and when they
differ the range is moved there and reloaded. Every other path sets r8
first (`0xb0968`, `0xb09bc`, `0xb09cc`, `0xb0a24`).

The hook at `0xb08fc` already supplies that routine with the range. It now
also sets r8 to the range's offset before returning, so the comparison
holds and a pass with nothing to free changes nothing. `0xb08d4` saved its
caller's r8 on entry and restores it on return, so nothing outside sees
the change. The offset the comparison uses is the one `0xfd188` returns,
which is the range's own unless the entry's first view still belongs to
the range and is cut out of it there; in that case alone r8 is left as the
caller had it and stock behaves as before.

`test_read_ahead_skip_native.py` runs the hook with r8 as a caller might
leave it, for one range, a kept head beside it, a view that owns its
blocks, a view still cut from the range, no range and a head still being
read. It runs stock `0xb08d4` on the stock image and on r25 with the
wanted position in the first block of a slid, fully loaded range and three
values of r8: stock drops the range and asks for it again at r8, r25
leaves it untouched and clears the request. A range with a view still to
be cut from it gives the same result on both images. Not shown: the path
on a device with r25.

### r25 skips the art for a track about to play

r23 and r24 replace native `0x1153d4`'s request for the whole file and act
only for a following track (evict 0, read-ahead 1). A track the user starts
is loaded by the same routine with evict 1, and took the stock prefix: for
the reported album's files twelve blocks from byte 0, 2.75 MB of them art.
The parser's request to keep `moov` then succeeds and holds six blocks for
the track's life. The seventh log's first track shows the cost: six blocks
of audio, a refill every 48 s, and one free block for the next track, which
got a head and no window and started from the disk under the hold.

r25 moves the hook to the routine's second request, the prefix at
`0x1154fc`, and leaves the first native. Native code reaches the prefix
after the request for the whole file has failed, after it has evicted the
other entries when told to, and after its own refusal of a small partial
load of a flagged kind, so r25 no longer repeats that refusal or asks the
pool before opening the file: the length it is handed is already the
smaller of the file and the free bytes, and zero goes straight to the stock
request. A whole file that fits is loaded whole by native code, art
included.

The routine's two callers decide what its registers hold there. `0x87cec`
loads a new entry with read-ahead 1 and evict 0 or 1; the slide `0xb08d4`
reloads a range at the reader's position with evict 1 and read-ahead 0. The
eviction loop uses r4 and r5 as cursors and leaves both 0, so at the prefix
request r5 is nonzero only for the slide's reload. The hook passes r5, and
the head and window are requested only when it is 0, the offset is 0 and
the length is not.

`test_read_ahead_skip_native.py` runs native `0x1153d4` through the hook
for both kinds of new entry with an entry list for the eviction loop to
walk, for a whole file that fits, for the flagged-kind refusal and for the
slide's reload. With the native allocator it starts an art-heavy track with
evict 1 while another entry holds seven blocks: stock ends with six blocks
of kept `moov` and six of audio; r25 with one block of head, kept for its
tables, and eleven of audio from the window on, and the parser's request to
keep `moov` is refused for want of blocks. Not shown: such a start on a
device. The two-range entry itself is the one the sixth and seventh logs
show playing; what is new is that it is created while the track is already
wanted.

### r25 read-ahead skips an ID3 tag

An MP3 carries its art in an ID3v2 tag at the start of the file, so the
stock read-ahead spends its blocks on it in the same way. On the reporting
unit 2,575 of the 11,016 music files are MP3, every one starts with an
ID3v2 tag, and 79 have a tag large enough for the rule below (1.1 to 3.9 MB
skipped). No MP3 has been played in any device log.

The native MP3 start was traced first:

- `0xd0664` picks the header routine by file type; type 0 is `0x2778f0`.
  It reads ten bytes, compares three with `ID3`, takes the audio offset as
  ten plus the four size bytes shifted by 21, 14 and 7 bits and added
  unmasked (`0x277a60..0x277a88`), seeks there and reads a frame header,
  156 and 2,204 bytes for the VBR headers and the next frame header. It
  stores the offset at info `+0x10`. Without a tag it seeks back to 0.
- The decoder's open `0x1279a4` copies that offset (`0x127e68`), seeks to it
  and reads `0x800` bytes for the VBR header (`0x127f04..0x127f7c`), and
  seeks to it again before decoding (`0x12802c..0x128054`). This routine was
  read, not executed.
- Nothing in either routine reads the tag's contents or the end of the
  file. The image holds the characters `ID3` in two places only: that
  routine's literal (`0x277d18`) and a four-character chunk code
  (`0x1a1c70`, used by `0x1a1bec`).

So when a read-ahead file is not a box and starts with `ID3`,
`read_ahead_skip.c` computes the same offset and, if it lies inside the
file, asks for a head of `0x40000` bytes and a window from 64 KiB before the
offset, rounded down to 4 KiB, under the same 1 MiB threshold, pool limit
and flagged-kind refusal as an MP4. One more seek and one ten-byte read are
made, only for a file whose first eight bytes are not a valid box. The MP4
path is unchanged.

`test_read_ahead_skip_native.py` covers the requests for tagged files on
both sides of the threshold, malformed and truncated headers, and the pool
limit. Its `NativeMp3Start` executes stock `0x2778f0` on tagged files with a
supplied stream: the routine reads bytes 0 to 9 and then only within 4 KiB
after the audio offset, reports the offset the skip computes, including for
size bytes with the top bit set, and both reads fall inside the head and
the window. Not shown by these tests: the decoder's own reads, and an MP3
start on the device. The r22 hold still covers whatever is not in memory.

### Withdrawn r22 wake

The first r22 (`build/ipod55g-oemplus-r22-attempt-01` and `-02`, with
diagnostic d06) changed the compare at `0x91104` so that a partly loaded
next entry took native `0x91054`'s no-entry branch and woke the disk inside
the native lead. Re-reading the fifth log showed the
disk is off again within seconds of a wake, so a wake up to 20 s early would
not reach the track change. Its sources are under
`build/ipod55g-r22-wake-withdrawn-01/` and the private installer refuses
both release archives and d06 as install sources. It still recognizes them
when installed, so that they can be replaced.

The two release archives were never flashed. Diagnostic d06 was: the
installer receipt `build/ipod55g-install-backups/20261204T034512Z-91e29edf/`
records it, written before the withdrawal, and the device held a log from it
(`build/ipod55g-diag-d06-log-01/`). That log has one track change, the reported
album's track 1 to 2 after a scrub to 31 s before the end. The loader requested
power once, 18.9 s before the end, as the change intended. The read-ahead had
loaded about 1 MB of the next file, all cover art; its audio starts at
2.75 MB. The first audio reads at the change took 5 to 48 ms and the gap
computed from positions is -29 ms, the value clean changes give. One change
does not show that the wake caused this: after the scrub the current file was
being read from disk about once a second until roughly 3 s before the change,
which by itself keeps the disk in use. Two of those reads took 463 ms and
464 ms, one of them starting just after the loader's 500 ms release.

## Stock media-type filtering

The stock importer copies `mhit+0xd0` into track halfword `+0xb6`. Predicate
`0x1142a8` rejects a track whose type is nonzero and shares no bit with the
query's include mask at `+0xc2c`, or shares any bit with its exclude mask at
`+0xc30`. An untyped track passes both. `0xb2894(query, include, exclude)`
fills both masks from one eight-entry table, so an entry cannot be changed
for one use without changing the other:

| Entry | Mask | Used as |
|---:|---:|---|
| 0 | `0` | no filter |
| 1 | `0x12d` | include at `0x1b2f04`, `0x1b3f14`, `0x1e7bb8`, `0x1ed984` |
| 2 | `0x62` | include at `0x2456e0`, `0x246ba0` |
| 3 | `0x2` | exclude at `0x1b3f14`, `0x1e7bb8`; include at `0x245140` |
| 4 | `0x20` | include at `0x2466b0` |
| 5 | `0x40` | include at `0x244fd8`, `0x24559c` |
| 6 | `0x21` | include at `0x16bea8` |
| 7 | `0x4` | exclude at `0x245140` |

Entry 1 includes the podcast (`0x4`) and audiobook (`0x8`) bits, so those
callers accept both kinds; with entry 3 as the exclusion only movie-typed
tracks are removed. Which menu each call site serves has not been traced.

## Stock platform boundary

The target extends the pinned 5.5G platform using its own native services.
Model-specific 4G repairs are not assumed to apply to this firmware. These
boundaries guide changes and define the stock behavior to preserve:

| Native area | Extension boundary |
| --- | --- |
| Gapless playback | Preserve the native decoder/output implementation. The [playback comparison](../../comparisons/iPod_4G_Mono_vs_5_5G_Gapless.md) explains its use as a 4G reference. |
| Long names and alphabet navigation | Native selected-row scrolling and Quick Scroll already exist. Preserve native letter metadata and compilation preference semantics; the [disc feature](#disc-headings-and-numeric-scrolling) defines the scoped changes. |
| Menu and playback controls | Native Hold Menu → Home, short Menu → Back, Volume Limit with optional combination lock, Shuffle and Repeat remain native. The actions menu provides access near playback. |
| On-The-Go | Native list Add/Remove and duplicate-entry identity remain the mutation mechanism. The actions menu operates on the actual playing entry. |
| Clock | World clocks, Alarm, Sleep Timer and Date & Time already exist. Clock has a Main Menu toggle; separate Alarm/Sleep Timer/Date & Time toggles are absent from the inspected customization resource. |
| Pomodoro and Alarm Backlight | Added workflows with independently traced [timer, RTC, widget and backlight ownership](CLOCK_NATIVE.md). The stock stopwatch measures elapsed time/laps rather than interval phases. |
| Other native features | Music Search, color artwork, photos, video and Screen Lock remain native. No general 4G LCD, wheel-delivery or text-scroll tuning is applied. |

The native artist count routine `0x9dec4` calls index builder `0xd080c` with
artist mask 4. The retained disassembly at `0xd0c14..0xd0c48` rejects compilation
tracks before artist deduplication when the compilation preference is enabled.
This is a traced native policy, not a new execution or hardware result.

### Stock interface evidence

`image.py` pins the exact archive/member/OSOS identity. Native code addresses in
these target references are OSOS-relative; RAM and MMIO addresses are explicit.

| Item | Value |
| --- | --- |
| IPSW SHA-256 | `840b2480ad5b692c098cb772c3d2bf8f58bf37557788782b596ac01c27ecdc32` |
| Member | `Firmware-25.6.3` (despite the IPSW name `25.1.3`) |
| OSOS start within member / size | `0x5000` / 7,561,216 bytes |
| OSOS SHA-256 | `784ae3d5540fd2f89e8c947b93629e97f62a06dc311d9745aab143e4db6bb251` |
| Built-in resource root, OSOS-relative | `0x331da0` |
| Resource entries | 2,214 across eight sections; includes 40 menus and 619 views |
| Script resource | `TCmd` ID `0x2380`, OSOS `0x4b441c`, 91,662 bytes |
| Script functions | 1,064 total, including 15 explicit-ID entries |

Command atoms are script IDs. The table records the original binding words.
See the [actions trace](#now-playing-actions) for their native handlers.

| Resource | OSOS offset | Useful records |
| --- | --- | --- |
| Main Menu `0x5e1e` | `0x4aec5c` | Clock action atom 4984. |
| Music `0x5f78` | `0x4af348` | Albums 4182; Artists 4200. These are list-entry actions, not proven current-track shortcuts. |
| Settings `0x6016` | `0x4af530` | Shuffle/Repeat use atom 4320 with bindings `0x60006057` / `0x6000605b`; Volume Limit uses 4384. |
| Main Menu customization `0x6018` | `0x4af804` | 28 rows, including Clock; no separate Alarm/Sleep Timer/Date & Time/Pomodoro toggles. |
| Clock menu `0x6181` | `0x4b01a4` | World Clock 4988, Alarm Clock 5000, Sleep Timer 4326, Date & Time 4309. Presence alone does not prove which model/state displays this menu. |
| Selected-clock menu `0x618e` | `0x4b0248` | Alarm, Change City, DST, Delete This Clock, Sleep Timer; agrees with the documented world-clock flow. |
| Alarm menu `0x61dd` | `0x4b0314` | Alarm toggle, Time, Sound. |

Addresses from differently sliced containers are not interchangeable, and task
labels are not entry points: `AlarmTask` at OSOS `0x25d734` is a name string.
Identify the address space and object from actual bytes; do not apply a blanket
relocation to other references or RAM.

### Verification and remaining limits

Local, ignored evidence lives in `build/ipod55g-stock-assessment-20261125/`:
`inspect_stock.py` and `stock-assessment.json`. Reproduce without modifying the
receipt:

```sh
.venv/bin/python build/ipod55g-stock-assessment-20261125/inspect_stock.py
```

The inspection passed archive identity/ZIP CRC checks, OSOS and RSRC byte sums,
all 2,214 resource-entry bounds, 40 menu record layouts, 1,064 command record
bounds and resolution of every menu script-command reference.

The stock bitmap directory repeats key `0x5f28`, and the stock AUPD stored
checksum does not equal its raw byte sum. The latter's interpretation is
unresolved; this is **not** complete package/flash validation or evidence of a
damaged download. The full stock archive identity and ZIP CRC both match.

This static inspection establishes package identity and structural bounds only.
It does not establish menu reachability, runtime ownership, boot or hardware
behavior. The feature sections above and [Clock reference](CLOCK_NATIVE.md)
describe native execution coverage; [release status](../../docs/FIRMWARE_RELEASES.md)
owns current package validation.

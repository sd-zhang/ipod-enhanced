"""Pixo bytecode and native 4G resource directory edits for r52 through r64."""
import struct

from actions_patch import ROOT, call, functions, integer, method, op, symbol
from verify_resources import directory, records, word

SCRIPT, LIMIT = 0x3714e4, 0x37fbc8
# Orphaned, original Apple TCmd. No active resource uses these bytes.
POOL, STOP = 0x1b9000, 0x1bfff0
SONG, ALBUM, PLAYLIST, EDIT, ORDER, QUEUE, SEARCH = range(0x6200, 0x621c, 4)
LEAVE, OPEN_QUEUE, QUEUE_SCREEN, QUEUE_JUMP, QUEUE_HOLD = range(2558, 2563)
FIND, SEARCH_SCREEN, SEARCH_SELECT, SEARCH_BACK = range(2563, 2567)
CONTEXT, ADD, NEXT, LAST, BY_ALBUM, BY_ARTIST = range(2567, 2573)
EDIT_SCREEN, MOVE, REMOVE, CLEAR, SHOW_ORDER, ORDER_SCREEN = range(2573, 2579)
SORT, OLDEST, NEWEST, TRACK_END, ALBUM_END = range(2579, 2584)
ADD_SONG, ADD_ALBUM, ADD_PLAYLIST = range(2584, 2587)
SEARCH_PREF, SEARCH_LABEL, SEARCH_INDENT = 0x260a, 0x6223, 0x622e
QUEUE_PREF, QUEUE_LABEL, QUEUE_INDENT = 0x2601, 0x6220, 0x622f
QUEUE_HOME, CONFIRM_SCREEN, CONFIRM_CLEAR, SEARCH_HOLD = range(2587, 2591)
CONFIRM = 0x621c
DELETE, SPACE = 2591, 2592
RECENT, RECENT_INDENT, RECENT_PREF = 0x6250, 0x6253, 0x25ff
RECENT_OPEN, RECENT_SCREEN, RECENT_SELECT, RECENT_PLAY, RECENT_HOLD, RECENT_ADD = range(2593,2599)
DISC_END, DISC_LABEL = 2599, 0x6236
DONE = b'\x43\x05'
POP = call(1860, b'\x42')
RELEASE = method(0x6a, integer(3), integer(0x6f), symbol(1888))
NORMAL = method(0x8a, integer(0x261d), owner=0x99e)


def command(n, keep=False):
    return method(0xea, integer(-n), owner=0x9ad, keep=keep)


def title(k, owner=0x80):
    return call(1899, integer(owner), integer(k))


def when(predicate, then, otherwise=b''):
    if otherwise:
        then += op(6, 3 + len(otherwise))
    return predicate + op(7, 3 + len(then)) + then + otherwise


def push(atom):
    return method(0x76, symbol(atom))


def show(view):
    return call(1866, integer(view) if isinstance(view, int) else view)


def extend(blob, *, search_pin=False, revised=False, nested=False, strip=False, editor=False, mixed=False,
           recent=False, disc=False):
    head, count, explicit, footer, original = functions(blob)
    if (word(blob, 0), count, explicit) != (2558, 638, 24):
        raise ValueError('unexpected r51 script')
    old = {a: c for a, _, _, _, c in original}
    changes = {}
    if search_pin:
        # 1877 identifies the home row by caption, not by preference key.
        # Keep the whole update inside 1879's home-only conditional.
        body = old[1879]
        anchor = call(1878, integer(0x2606))
        if (body.count(anchor) != 1 or body[14:17] != op(7, len(body)-16)
                or not body.endswith(DONE)):
            raise ValueError('unexpected home visibility script')
        toggle = method(0x153, integer(SEARCH_PREF), owner=0x9ba, keep=True)
        extra = call(1877, integer(SEARCH_LABEL), toggle)
        if revised:
            toggle = method(0x153, integer(QUEUE_PREF), owner=0x9ba, keep=True)
            extra += call(1877, integer(QUEUE_LABEL), toggle)
        body = body[:-2].replace(anchor, anchor + extra)
        if recent:
            toggle = method(0x153, integer(RECENT_PREF), owner=0x9ba, keep=True)
            first = call(1878, integer(0x2605))
            if body.count(first)!=1: raise ValueError('missing Playlists visibility update')
            body = body.replace(first, call(1877, integer(RECENT), toggle) + first)
            # Inline the two forwarding calls for ordinary Home rows.
            # 1878 reads Settings, then 1877 supplies the Home menu ID.
            # Keep 1876's Boolean conversion and every original row event.
            prefix = call(1878, integer(0))[:5]
            start, *entries = body.split(prefix)
            if len(entries) != 20:
                raise ValueError('changed Home visibility calls')
            body = start
            for entry in entries:
                key = integer(struct.unpack_from('>H', entry)[0])
                original_call = call(1878, key)
                if not (prefix + entry).startswith(original_call):
                    raise ValueError('changed Home preference argument')
                get = method(0x153, key, owner=0x9ba, keep=True)
                body += call(1876, key, integer(0x2512), get) + entry[len(original_call)-len(prefix):]
        changes[1879] = body[:14] + op(7, len(body)-14) + body[17:]

    def menu(view):
        return call(1892) + call(1950) + NORMAL + show(view)

    def bind(kind, key, atom):
        return method(0x6a, integer(kind), integer(key), symbol(atom))

    def listing(view, select):
        return (call(1950) + NORMAL + call(1885, symbol(1860)) +
                call(1887, symbol(select)) + show(view))

    def browse(operation, destination):
        # Validation and metadata capture precede the pop. The destination
        # owns a leave callback, so nested views keep their ordinary behavior.
        body = POP + when(command(12, True), title(0x6230, 0x3300) +
                          call(destination) + method(0x79, symbol(LEAVE)) + command(13))
        return when(command(operation, True), body, title(0x622a) if nested else b'')

    changes[2120] = when(method(0x78, keep=True) + symbol(1882) + b'\x13',
                         call(1868, symbol(1855)), call(2122, b'\x42'))
    changes[2538] = browse(10, 2074)
    changes[2539] = browse(11, 2090)
    changes[LEAVE] = command(14)
    for kind, (hold, add) in enumerate(((2078, ADD_SONG), (2094, ADD_ALBUM), (2057, ADD_PLAYLIST))):
        if old[hold].count(RELEASE) != 1:
            raise ValueError('unexpected native hold binding')
        # Rebind to the restored screen's current Center action. Preserve
        # the native branch offsets, including the disabled-OTG exit.
        rebind = bind(3, 0x6f, 0x9a4)
        if len(rebind) != len(RELEASE):
            raise ValueError('Center rebind must preserve conditional targets')
        changes[add] = old[hold].replace(RELEASE, rebind).rstrip(b'\0')[:-2]
        changes[hold] = when(command(20 + kind, True),
                             title(0x6231, 0x3300) + push(CONTEXT) + RELEASE,
                             old[hold].rstrip(b'\0')[:-2])
    changes[CONTEXT] = menu(command(23, True))
    changes[ADD] = POP + when(command(24, True), call(ADD_SONG, b'\x42'),
                              when(command(25, True), call(ADD_ALBUM, b'\x42'),
                                   when(command(26, True), call(ADD_PLAYLIST, b'\x42'))))
    if recent:
        # Use a distinct activation so Menu restores Recently Added with
        # its own scroll position. The album filter survives the child.
        def body(atom):
            return old[atom].rstrip(b'\0')[:-2]
        changes[RECENT_OPEN] = (method(0xe3,owner=0x9ad) + title(RECENT) +
            body(2090).replace(push(2092),command(75)+push(RECENT_SCREEN)))
        screen = body(2092).replace(show(0x260f),show(RECENT))
        for a,b in ((2093,RECENT_SELECT),(2094,RECENT_HOLD),(2095,RECENT_PLAY)):
            screen = screen.replace(symbol(a),symbol(b))
        changes[RECENT_SCREEN] = screen + command(78)
        get = method(0xaa,owner=0x99e,keep=True)
        mapped = command(76,True)
        changes[RECENT_SELECT] = body(2093).replace(get,mapped)
        # Preserve Apple's transport override and adjust its single jump
        # over the longer getter in the ordinary album Play branch.
        prefix,tail = body(2095).split(get)
        if prefix[-3:]!=op(6,3+len(get+tail)): raise ValueError('changed album Play')
        changes[RECENT_PLAY] = prefix[:-3]+op(6,3+len(mapped+tail))+mapped+tail
        changes[RECENT_HOLD] = when(command(21,True),title(0x6231,0x3300)+push(CONTEXT))+RELEASE
        normal = call(ADD_ALBUM,b'\x42')
        changes[ADD] = POP + when(command(24,True),call(ADD_SONG,b'\x42'),
            when(command(25,True),when(command(77,True),call(RECENT_ADD,b'\x42'),normal),
                 when(command(26,True),call(ADD_PLAYLIST,b'\x42'))))
        # Only the model sees the mapped ordinal. Flash the visible row.
        changes[RECENT_ADD] = when(method(0x11f,owner=0x9ad,keep=True),rebind+
            when(method(0xea,mapped,owner=0x9ad,keep=True),
                 when(method(0xf0,op(0x3c,1),owner=0x9ad,keep=True),method(0xaf,get,owner=0x99e))))
    changes[NEXT] = when(command(27, True), POP, title(0x622a))
    changes[LAST] = when(command(28, True), POP, title(0x622a))
    changes[BY_ALBUM] = browse(15, 2074)
    changes[BY_ARTIST] = browse(16, 2090)
    changes[SHOW_ORDER] = title(0x6224) + push(ORDER_SCREEN)
    changes[ORDER_SCREEN] = menu(ORDER)
    for i in range(3):
        changes[SORT + i] = when(command(30 + i, True), POP + POP, title(0x622a))
    changes[OPEN_QUEUE] = when(command(40, True), POP + title(0x6232, 0x3300) + push(QUEUE_SCREEN),
                               title(0x622a))
    changes[QUEUE_SCREEN] = (command(47) + listing(QUEUE, QUEUE_JUMP) + bind(2, 0x6f, QUEUE_HOLD) +
                             command(41))
    changes[QUEUE_JUMP] = when(command(42, True), POP, title(0x622a))
    changes[QUEUE_HOLD] = when(command(43, True), title(0x6231, 0x3300) + push(EDIT_SCREEN)) + RELEASE
    changes[EDIT_SCREEN] = menu(EDIT)
    for i in range(3):
        changes[MOVE + i] = when(command(44 + i, True), POP, title(0x622a))
    changes[FIND] = (method(0xe3, owner=0x9ad) + method(0xfb, integer(4), owner=0x9ad) +
                     method(0x100, owner=0x9ad) + command(50) +
                     title(0x6233, 0x3300) + push(SEARCH_SCREEN))
    changes[SEARCH_SCREEN] = command(56) + listing(SEARCH, SEARCH_SELECT) + bind(3, 0x6e, SEARCH_BACK)
    redraw = command(55) + title(0x6233, 0x3300) + command(54)
    changes[SEARCH_SELECT] = when(command(51, True), redraw,
                                  when(command(52, True), call(2012)))
    changes[SEARCH_BACK] = when(command(53, True), redraw, POP)
    if revised:
        # At Home there is no Actions menu to pop. Both shortcuts open
        # the same queue widget and use the native history stack.
        changes[QUEUE_HOME] = command(48) + title(0x6232, 0x3300) + push(QUEUE_SCREEN)
        changes[CLEAR] = title(0x6235) + push(CONFIRM_SCREEN)
        changes[CONFIRM_SCREEN] = menu(CONFIRM) + command(35)
        changes[CONFIRM_CLEAR] = when(command(46, True), POP + POP, title(0x622a))
        changes[SHOW_ORDER] = title(0x6234, 0x3300) + push(ORDER_SCREEN)
        changes[ORDER_SCREEN] += command(34)
        changes[SEARCH_SCREEN] += bind(2, 0x6f, SEARCH_HOLD)
        changes[SEARCH_HOLD] = when(command(57, True),
                                    title(0x6231, 0x3300) + push(CONTEXT)) + RELEASE
        # Search has widget-relative rows. In r55 Artist All can also
        # require a direct add when song order differs from disk order.
        changes[ADD] = when(command(58, True),
                            when(command(59, True), POP, title(0x622a)), changes[ADD])
    if strip:
        if editor:
            # The field shows the live query. Update the header only when
            # switching between editing and the full native results list.
            redraw = command(55) + command(54)
        # Apple's 1923 installs skip and seek. Override only while editing.
        # 1931 increments the track index, 1932 decrements it.
        edit = (bind(3, 0x59, DELETE) + bind(3, 0x5a, SPACE) +
                bind(2, 0x59, 1888) + bind(2, 0x5a, 1888))
        bindings = when(command(70, True), call(1923), edit)
        changes[SEARCH_SCREEN] += bindings + method(0x79, symbol(1923)) + command(71)
        # Keep the four editing bindings in place between keystrokes.
        results = (title(0x6233, 0x3300) if editor else b'') + call(1923)
        resume = (title(SEARCH_LABEL) if editor else b'') + edit
        activate = when(command(52, True), call(2012))
        if mixed:
            # No Actions screen to pop here. Use the original Artist → Albums,
            # Songs and editable On-The-Go constructors and restore Search
            # when the new child leaves, as for the Browse shortcuts.
            destination = when(command(73, True), call(2090),
                               when(command(74, True), call(2059), call(2074)))
            activate = when(command(72, True), title(0x6230, 0x3300) + destination +
                            method(0x79, symbol(LEAVE)), activate)
        changes[SEARCH_SELECT] = when(command(51, True), redraw + when(command(70, True), results),
                                      activate)
        changes[SEARCH_BACK] = when(command(53, True), redraw + resume, call(1923) + POP)
        changes[SEARCH_HOLD] = when(command(70, True), changes[SEARCH_HOLD],
                                    when(command(69, True), redraw + results) + RELEASE)
        for atom, operation in ((DELETE, 67), (SPACE, 68)):
            changes[atom] = when(command(operation, True), redraw)
        changes[QUEUE_HOME] = when(command(48, True),
                                   title(0x6232, 0x3300) + push(QUEUE_SCREEN), call(2071))
    select = method(0xa0, integer(0x2789), op(0x56, 1), integer(5), owner=0x99e)
    if old[2161].count(select) != 1:
        raise ValueError('Sleep Timer selection binding changed')
    def choose(key):
        return method(0xa0, integer(0x2789), integer(key), integer(5), owner=0x99e)
    endings = [(TRACK_END, 61, 63), (ALBUM_END, 62, 64)]
    active = select
    if disc:
        active = when(command(81, True), choose(DISC_LABEL), active)
        endings.append((DISC_END, 79, 80))
    changes[2161] = old[2161].rstrip(b'\0')[:-2].replace(select,
        when(command(65, True), choose(0x6228), when(command(66, True), choose(0x6229), active)))
    for atom, mode, check in endings:
        off = (method(0x140, integer(0x27d9), integer(0x2780), integer(0x27da), owner=0x9ba)
               + call(2130))
        changes[atom] = when(command(check, True), off + when(command(mode, True), POP,
                             title(0x622a)), title(0x622a))
    added = sorted(set(changes) - set(old))
    if added != list(range(2558, 2600 if disc else 2599 if recent else 2593 if strip else 2591 if revised else 2587)):
        raise ValueError('non-contiguous Pixo atom range')
    code, offsets = bytearray(), [0]
    for atom, args, local, stack, body in original + [(k, 1, 2, 8, b'') for k in added]:
        if atom in changes:
            body = changes[atom] + DONE
            stack = max(stack, 8)
        body += bytes(len(body) % 2)
        code.extend(struct.pack('<5H', atom, args, local, stack, len(body)) + body + b'\0\0')
        offsets.append(len(code))
    header = bytearray(blob[:head])
    struct.pack_into('<H', header, 0, added[-1] + 1)
    header.extend(struct.pack('<HH', count + len(added), explicit + len(added)))
    header.extend(blob[head + 4:head + 4 + explicit * 2])
    header.extend(struct.pack(f'<{len(added)}H', *added))
    header.extend(bytes(-len(header) % 4))
    return bytes(header + struct.pack(f'<{len(offsets)}I', *offsets) + code + blob[footer:])


def install_resources(image, *, search_pin=False, revised=False, nested=False, strip=False, editor=False, mixed=False,
                      queue_first=False, recent=False, disc=False):
    g = directory(bytes(image))
    views, menus = g['View'][1], g['Menu'][1]
    root = list(records(views[0x250d]))
    clone = next(r for r in root if word(r, 12) == 0x6100)
    base = ROOT + word(image, ROOT + 4)
    cursor = POOL
    changes = {}

    def write(at, value):
        struct.pack_into('<I', image, at, value)

    def place(data):
        nonlocal cursor
        at = cursor
        cursor += (len(data) + 3) & ~3
        if cursor > STOP:
            raise ValueError('resource space exhausted')
        image[at:at + len(data)] = data
        return at

    def put(tag, key, data):
        table = changes.setdefault(tag, {})
        if key in table:
            raise ValueError(f'duplicate preview resource {tag} {key:#x}')
        table[key] = place(data) - base, len(data)

    def modify(data, pairs):
        result = bytearray(data)
        for at, value in pairs:
            struct.pack_into('<I', result, at, value)
        return result

    def rows(items):
        return struct.pack('<I', len(items)) + b''.join(items)

    def row(atom, label):
        return modify(menus[0x6102][4:44], ((12, atom * 4 + 2), (20, label), (32, label)))

    def append(key, atom, label):
        put('Menu', key, rows(list(records(menus[key])) + [row(atom, label)]))

    labels = {
        0x6131: 'Stop & Remove', 0x6220: 'Playing Queue', 0x6221: 'Play Next',
        0x6222: 'Play Last', 0x6223: 'Search', 0x6224: 'Sort Albums',
        0x6225: 'Title', 0x6226: 'Oldest First', 0x6227: 'Newest First',
        0x6228: 'End of Track', 0x6229: 'End of Album', 0x622a: 'Unavailable',
        0x622b: 'Move to Next', 0x622c: 'Remove', 0x622d: 'Clear Upcoming',
    }
    if strip:
        labels[QUEUE_LABEL] = 'Playing Next'
    if disc:
        labels[DISC_LABEL] = 'End of Disc'
    for key, text in labels.items():
        put('Str ', key, text.encode() + b'\0')
    for key in (0x6102, 0x6109):
        if queue_first:
            put('Menu', key, rows([row(OPEN_QUEUE, 0x6220), *records(menus[key])]))
        else:
            append(key, OPEN_QUEUE, 0x6220)
    if recent:
        put('Str ',RECENT,b'Recently Added\0')
        put('Str ',RECENT_INDENT,'\u00a0Recently Added\0'.encode())
        put('Menu',0x25ee,rows([row(RECENT_OPEN,RECENT),*records(menus[0x25ee]),row(FIND,SEARCH_LABEL)]))
        root.append(modify(clone,[(12,RECENT)]))
        put('View',RECENT,modify(views[0x260f],[(k,RECENT+1) for k in (96,116,124)]))
        put('View',RECENT+1,modify(views[0xffffff2f],[(16,RECENT+2)]))
        put('View',RECENT+2,views[0x3302])
    else:
        append(0x25ee, FIND, SEARCH_LABEL)
    if search_pin:
        # Use the customizable Pomodoro submenu as template. Its command
        # opens a screen and does not play a category on Play/Pause.
        put('Str ', SEARCH_INDENT, '\u00a0Search\0'.encode())
        if revised:
            put('Str ', QUEUE_INDENT, ('\u00a0' + labels[QUEUE_LABEL] + '\0').encode())
            put('Str ', 0x6235, b'Clear Upcoming?\0')
        for menu, field in ((0x2512, 32), (0x278f, 24)):
            items = list(records(menus[menu]))
            keys = [word(r, field) for r in items]
            pos = keys.index(0x2606) + 1  # after Audiobooks
            if keys[pos] != 0x2604 or SEARCH_PREF in keys:
                raise ValueError('unexpected Music shortcut group')
            template = items[keys.index(0x25f4)]
            fields = ([(12, FIND * 4 + 2), (20, SEARCH_LABEL), (32, SEARCH_PREF)]
                      if menu == 0x2512 else
                      [(20, SEARCH_INDENT), (24, SEARCH_PREF), (32, SEARCH_INDENT)])
            items.insert(pos, modify(template, fields))
            if revised:
                if QUEUE_PREF in keys:
                    raise ValueError('occupied Playing Queue preference')
                fields = ([(12, QUEUE_HOME * 4 + 2), (20, QUEUE_LABEL), (32, QUEUE_PREF)]
                          if menu == 0x2512 else
                          [(20, QUEUE_INDENT), (24, QUEUE_PREF), (32, QUEUE_INDENT)])
                items.insert(pos+1, modify(template, fields))
            if recent:
                if RECENT_PREF in keys or keys[1]!=0x2605: raise ValueError('Music shortcut binding')
                fields = ([(12,RECENT_OPEN*4+2),(20,RECENT),(32,RECENT_PREF)] if menu==0x2512 else
                          [(20,RECENT_INDENT),(24,RECENT_PREF),(32,RECENT_INDENT)])
                items.insert(1,modify(template,fields))
            put('Menu', menu, rows(items))
    # Property 5 carries the value for submenu preselection. The command
    # resolves the custom value without persisting it as a stock preference.
    endings = [(TRACK_END, 0x6228), (ALBUM_END, 0x6229)]
    if disc:
        endings.insert(1, (DISC_END, DISC_LABEL))
    put('Menu', 0xffffff55, rows(list(records(menus[0xffffff55])) +
        [modify(row(atom, key), [(24, key)]) for atom, key in endings]))
    common = [(NEXT, 0x6221), (LAST, 0x6222), (ADD, 0x6130)]
    screens = [
            (SONG, common + [(BY_ALBUM, 0x6103), (BY_ARTIST, 0x6104)]),
            (ALBUM, common + [(SHOW_ORDER, 0x6224)]), (PLAYLIST, common),
            (EDIT, [(MOVE, 0x622b), (REMOVE, 0x622c), (CLEAR, 0x622d)]),
            (ORDER, [(SORT, 0x6225), (OLDEST, 0x6226), (NEWEST, 0x6227)]),
            (QUEUE, None), (SEARCH, None)]
    if revised:
        screens.append((CONFIRM, [(1860, 0x2609), (CONFIRM_CLEAR, 0x622d)]))
    for view, entries in screens:
        root.append(modify(clone, [(12, view)]))
        container = views[0x6100 if entries else 0x260e]
        put('View', view, modify(container, [(k, view + 1) for k in (96, 116, 124)]))
        listing = views[0x6101 if entries else 0xffffff31]
        put('View', view + 1, modify(listing, [(16, view + 2)]))
        widget = views[0x6102 if entries else 0x3301]
        if mixed and view == SEARCH:
            # Songs has a seven-pixel trailing image. Give both the plain
            # row and the highlighted marquee a full-height leading icon.
            # Property 0x400 follows the previous sibling's right edge.
            # An absent bitmap measures zero, so songs keep the stock inset.
            for offset, original, local in ((0x10, 0xffffff30, 0x6240), (0x60, 0x6000, 0x6241)):
                row_view = views[original]
                if (local in views or word(widget, offset) != (original & 0xffff) or
                        word(row_view, 0x10) != 0x3368 or word(row_view, 0x5c) != 0x3367 or
                        word(row_view, 0x40) != 7):
                    raise ValueError('unexpected Search row layout')
                put('View', local, modify(row_view, [
                    (0x28, 0xfffffffb), (0x30, 0x80000002), (0x34, 3), (0x40, 11),
                    (0x48, 0x80000014), (0x4c, 12), (0x7c, 0x400), (0x80, 3),
                    (0x94, 0x80000002), (0x98, 0xfffffffe)]))
                widget = modify(widget, [(offset, local)])
        put('View', view + 2, widget)
        if entries:
            put('Menu', view + 2, rows([row(*entry) for entry in entries]))
    put('View', 0x250d, rows(root))
    script = extend(g['TCmd'][1][0x2380], search_pin=search_pin, revised=revised,
                    nested=nested, strip=strip, editor=editor, mixed=mixed,recent=recent,disc=disc)
    if SCRIPT + len(script) > LIMIT:
        raise ValueError('commands overlap next live table')
    image[SCRIPT:SCRIPT + len(script)] = script
    for tag, (header, data) in g.items():
        t = ROOT + word(image, header + 12)
        table = {key: (off, n) for key, off, n in
                 struct.iter_unpack('<III', image[t:t + len(data) * 12])}
        if tag == 'TCmd':
            if table[0x2380][0] + base != SCRIPT:
                raise ValueError('unexpected 4G script address')
            write(t + 8, len(script))
        elif tag in changes:
            table.update(changes[tag])
            at = place(b''.join(struct.pack('<III', k, *table[k]) for k in sorted(table)))
            write(header + 4, len(table))
            write(header + 12, at - ROOT)
    directory(bytes(image))
    return dict(resources=cursor - POOL, commands=len(script))

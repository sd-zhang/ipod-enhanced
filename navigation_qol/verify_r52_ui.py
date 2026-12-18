"""4G scripts, selectors and renderer on ARM. Display, audio and storage are supplied."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_actions
from native_fixture import APP, DB, QUERY, PLAYLIST, ScriptVM, load_image
from verify_actions import pascal
from verify_actions_playback import UI, playback_machine
from verify_actions_widgets import ActionsDisplay, ActionsVMDisplay, action_row
from verify_disc_separators import constructed_viewport
from verify_r52_queue import live_queue, ordered
from r52_resources import SONG, ALBUM, PLAYLIST as PLAYLIST_MENU, EDIT, ORDER, QUEUE, SEARCH
from verify_otg import state, mutation_services, CURRENT, TRACK, AUDIO, HEADER, menu_machine
from verify_resources import directory, records, word


OUT = 0x10094000  # keep VM atom scratch separate from property output


def screen(m):
    return m.read(m.read(APP + 0x104) + 8) >> 2


class Interface(unittest.TestCase):
    def test_recent_albums_open_stock_songs_and_return_to_the_same_list(self):
        if self.image[0x766b8:0x766bc] not in (b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'): self.skipTest('introduced in r62')
        from verify_r54 import action, select, RENDERER, LIST, MODEL
        for parent in (1882,2072):
            m=playback_machine(self.image,parent)
            m.hook(0xe24d0,lambda:0)
            m.write(0x1041a218,1)
            m.hook(0x64a48,lambda:RENDERER)
            m.write(RENDERER+0x24,LIST)
            m.write(LIST,0x29030)
            m.write(LIST+0x1c,0x6252)
            for i,w in enumerate(m.wrappers):
                m.write(m.read(w+0x20)+0x58,[0xe1000002,0xe1000001,0xe1000003][i])
            m.run(2593,m.event)
            self.assertEqual(screen(m),2594)
            self.assertEqual(m.binding(3,0x6f)>>2,2595)
            self.assertEqual(m.binding(2,0x6f)>>2,2597)
            self.assertEqual(m.binding(3,0x10)>>2,2596)
            for row,expected in enumerate((2,0,1)):
                select(m,row)
                self.assertEqual(action(m,76),expected+1)
                m.write(MODEL+0x14,row,UI,LIST)
                m.call(0x22fd4+m.read(0x23024),MODEL,0x53747220,0x336a,OUT)
                self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),2)),bytes((65+expected,0)))
                m.run(2595,m.event)
                self.assertEqual(screen(m),2075)
                self.assertEqual(m.read(QUERY+0xab0),1)
                self.assertEqual(m.read(m.read(QUERY+0xaac)),m.wrappers[expected])
                m.run(1860,m.event)
                self.assertEqual(screen(m),2594)
                self.assertEqual(action(m,76),expected+1)
            select(m,3)
            self.assertEqual(action(m,76),0xffffffff)
            m.run(2595,m.event)
            self.assertEqual(screen(m),2594)
            select(m,0)
            m.run(2597,m.event)
            self.assertEqual(screen(m),2567)
            m.run(1888,m.event)
            m.run(1860,m.event)
            self.assertEqual(screen(m),2594)
            if parent==2072:
                m.run(2596,m.event)
                self.assertEqual(m.queue,[m.wrappers[2]])
                continue
            m.run(1860,m.event)
            self.assertEqual(screen(m),parent)

    def test_recent_album_limit_ties_and_aliases(self):
        if self.image[0x766b8:0x766bc] not in (b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'): self.skipTest('introduced in r62')
        from native_fixture import Library
        from verify_r54 import action, select, RENDERER, LIST
        rows=[('A',False),('A',False)]+[(f'B{i:02}',False) for i in range(65)]
        m=Library(self.image,rows)
        m.write(UI+0x1c,QUERY)
        m.write(0x1041a218,1)
        m.hook(0x64a48,lambda:RENDERER)
        m.write(RENDERER+0x24,LIST)
        m.write(LIST,0x29030)
        m.write(LIST+0x1c,0x6252)
        m.instruction_limit=2000000
        for i,w in enumerate(m.wrappers):
            m.write(m.read(w+0x20)+0x58,0xe0000000+(99 if i==1 else i//2))
        self.assertEqual(action(m,75),60)
        self.assertEqual(m.read(QUERY+0xaa0),66)
        self.assertEqual(m.read(m.read(QUERY+0xa9c)),1)
        # The second pass can borrow an existing order under the same lock.
        # Native title aliases must produce the same dates as the slow path.
        m.write(PLAYLIST+4,0x706c7374)
        m.write(PLAYLIST+0x27c,0x100a0000)
        m.write(0x100a0010,*m.wrappers)
        lookups=m.lookups
        self.assertEqual(action(m,75),60)
        self.assertEqual(m.lookups,lookups)
        order=[1]+sorted(range(2,67),key=lambda i:-(i//2))
        for i in range(60):
            select(m,i)
            self.assertEqual(action(m,76),order[i])
        select(m,60)
        self.assertEqual(action(m,76),0xffffffff)
        select(m,0)
        m.write(m.read(QUERY+0xa9c),3)
        self.assertEqual(action(m,76),0xffffffff)
        m.write(m.read(QUERY+0xa9c),1)
        for w in m.wrappers:m.write(m.read(w+0x20)+0x58,0)
        self.assertEqual(action(m,75),0)

    def test_recent_checks_only_winning_alias_and_recovers_from_blank_titles(self):
        if self.image[0x766b8:0x766bc] not in (b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.skipTest('r64 date scan')
        from native_fixture import Library
        from verify_r54 import action, select, RENDERER, LIST
        for blank in (False, True):
            names = ['A']*10 + ([''] if blank else []) + ['B']*10
            m = Library(self.image, [(name, False) for name in names])
            m.write(UI+0x1c,QUERY)
            m.write(0x1041a218,1)
            m.hook(0x64a48,lambda:RENDERER)
            m.write(RENDERER+0x24,LIST)
            m.write(LIST,0x29030)
            m.write(LIST+0x1c,0x6252)
            m.write(PLAYLIST+4,0x706c7374)
            m.write(PLAYLIST+0x27c,0x100a0000)
            m.write(0x100a0010,*m.wrappers)
            for i,w in enumerate(m.wrappers):
                m.write(m.read(w+0x20)+0x58, 99 if not names[i] else i+1)
            self.assertEqual(action(m,75),2)
            select(m,0)
            self.assertEqual(action(m,76),2)
            if not blank:
                self.assertEqual(m.storage_reads,len(names)+2)
            # The previous best alias must still outrank B if its date changes.
            m.write(m.read(m.wrappers[3]+0x20)+0x58,80)
            self.assertEqual(action(m,75),2)
            self.assertEqual(action(m,76),1)

    def test_sleep_choices_keep_native_off_and_show_active_stop(self):
        import verify_sleep
        choices = [(1,2582,0x6228,b'Track'),(2,2583,0x6229,b'Album')]
        if self.image[0x766b8:0x766bc] in (b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            choices.append((3,2599,0x6236,b'Disc'))
        for mode,atom,key,label in choices:
            m = verify_sleep.machine(self.image)
            m.run(2160, m.event)
            self.assertEqual(screen(m), 2162)
            # The separate Sleep suite exercises both native endpoints.
            # Here assert how the script connects them to the stock choices.
            requests = []
            symbols = self.sleep
            def preflight():
                requests.append(('check', m.reg(1)))
                return 1
            def arm():
                requests.append(('arm', m.reg(1)))
                m.write(0x14534664, m.reg(1))
                return 1
            m.hook(symbols['sleep_available'], preflight)
            m.hook(symbols['sleep_arm'], arm)
            m.run(atom, m.event)
            self.assertEqual(requests, [('check',mode),('arm',mode)])
            self.assertEqual(m.timer_requests, [65535])
            self.assertEqual(screen(m),2537)
            item=m.call(0x6cebc,m.read(m.menu+0xe8),action_row(self.image, 4))
            ptr=m.call(0x6aec0,item)
            self.assertEqual(bytes(m.cpu.mem_read(ptr,10)).split(b'\0')[0],label)
            m.run(2160, m.event)
            self.assertEqual(m.submenu_selections[-1], (0x2789,key,5))

    def test_hold_center_consumes_release_then_runs_explicit_action(self):
        for screen_id, hold, view in ((2075,2078,SONG),(2092,2094,ALBUM),(2055,2057,PLAYLIST_MENU)):
            m=playback_machine(self.image,screen_id)
            m.hook(m.method_address(26,0xe4),lambda:0)
            ops=[]
            def command():
                n=2**32-m.reg(1)
                ops.append(n)
                return view if n==23 else 1
            m.hook(verify_actions.method(self.image,0xea),command)
            m.run(screen_id)
            self.assertEqual(m.binding(2,0x6f)>>2,hold)
            m.run(hold,m.event)
            self.assertEqual(m.binding(3,0x6f)>>2,1888)
            self.assertEqual(screen(m),2567)
            m.run(1888,m.event)
            self.assertEqual(m.binding(3,0x6f)>>2,1896)
            self.assertEqual(m.binding(2,0x6f),0)
            self.assertEqual(ops,[20+(view-SONG)//4,23])
            m.run(2569,m.event)
            self.assertEqual(ops[-1],27)
            self.assertEqual(screen(m),screen_id)
            self.assertEqual(m.binding(2,0x6f)>>2,hold)

    def test_first_center_opens_playing_next_in_both_contexts(self):
        if not action_row(self.image, 0):
            self.skipTest('Playing Next was last in earlier menus')
        for view in (0x6100,0x6107):
            with patch.object(verify_actions, 'ScriptVM', lambda data: ActionsVMDisplay(data, view=view)):
                m=menu_machine(self.image)
            m.hook(verify_actions.method(self.image,0xea),lambda:view if m.reg(1)==0xfffffffb else 1)
            m.prepare_renderer()
            m.call(0xdd19c,m.RENDERER,view,0,30,300)
            m.run(2536,m.event)
            m.run(1888,m.event)
            posts=[]
            del m.hooks[0xaba84]
            m.hook(0xab854,lambda:posts.append(m.reg(0)) or 1)
            m.hook(0xd915c,m.free)
            m.hook(0xd9a50,m.free)
            m.call(0x1b518,m.RENDERER)
            self.assertEqual([m.read(post+12) for post in posts],[2559*4+2])
            self.assertEqual(m.call(0x80870,m.RENDERER,posts[0]),1)
            self.assertEqual(screen(m),2560)

    def test_queue_edit_owns_hold_and_restores_parent(self):
        m=playback_machine(self.image,2015)
        m.hook(verify_actions.method(self.image,0xea),lambda:1)
        m.run(2536,m.event)
        m.run(1888,m.event)
        m.run(2559,m.event)
        self.assertEqual(screen(m),2560)
        self.assertEqual(m.binding(2,0x6f)>>2,2562)
        m.run(2562,m.event)
        m.run(1888,m.event)
        self.assertEqual(screen(m),2573)
        self.assertEqual(m.binding(2,0x6f),0)
        m.run(m.binding(3,0x6e)>>2,m.event)
        self.assertEqual(m.binding(2,0x6f)>>2,2562)

    def test_factories_and_renderer_use_new_resources(self):
        class Display(ActionsDisplay):
            def call(self, pc, *args):
                if pc == 0xba5f0:
                    self.write(UI, 0x26294)
                    self.write(UI + 0x1c, QUERY)
                    self.write(0x1041a218, 1)
                    self.hook(0x64a48, lambda: {0x3300:UI, 0x2500:self.RENDERER}.get(self.reg(0), 0))
                    self.hook(0x39b2c, lambda: 0)
                    self.hook(0x9100c, lambda: 0)
                return super().call(pc, *args)
        revised = self.image[0x766b8:0x766bc] in (b'r54\0', b'r55\0', b'r56\0', b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0')
        views = [(SONG, 5), (ALBUM, 4), (PLAYLIST_MENU, 3), (EDIT, 3),
                 (ORDER, 3), (QUEUE, 1 if revised else 0),
                 (SEARCH, 6 if self.image[0x766b8:0x766bc] in (b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0') else 1 if revised else 37)]
        if revised:
            views.append((0x621c, 2))
        if self.image[0x766b8:0x766bc] in (b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            views.append((0x6250,0))
        for view, n in views:
            with self.subTest(view=view):
                m = Display(self.image, view=view)
                m.prepare_renderer()
                m.call(0xdd19c, m.RENDERER, view, 0, 30, 300)
                self.assertEqual(m.read(m.menu + 0x1c) & 65535, view+2)
                self.assertEqual(m.read(m.menu + 0xa0), n)
                self.assertEqual(m.read(m.RENDERER + 0x24), m.menu)
                if view == 0x6250:
                    # Construct the native widget before the index exists.
                    # Supply the resolved frames and signed boot-ROM division.
                    from verify_letters import WheelMachine
                    from verify_r54 import action
                    m.hook(0x348, lambda: WheelMachine.divide(m))
                    for node in (m.display_root, m.viewport, m.menu):
                        m.write(node+0x58, 0, 0, 108, 150)
                        m.write(node+0x78, 0, 0, 108, 150)
                    for offset in (0x90, 0x94):
                        if m.read(m.menu+offset):
                            m.write(m.read(m.menu+offset)+0x58, 0, 0, 18, 150)
                    m.write(m.menu+0x20, m.read(m.menu+0x20) | 0x10)
                    # Keep the two fixed-height templates out of the automatic
                    # child-resize pass while font layout is stubbed.
                    m.write(m.menu+0x68, 0x286d8, 0, 0, 0)
                    m.write(self.ui_symbols['recent'], 60)
                    self.assertEqual(action(m, 78), 1)
                    self.assertEqual(m.read(m.menu+0xa0), 60)
                    self.assertEqual(m.read(m.menu+0x60)-m.read(m.menu+0x58), 60*18)
                    self.assertEqual(m.call(0x76374, m.RENDERER), 0)
                    m.call(0xd10e8, m.menu, 4)
                    self.assertEqual(action(m, 78), 1)
                    self.assertEqual(m.call(0x76374, m.RENDERER), 4)
                if revised and view in (ORDER, 0x621c):
                    m.write(QUERY, DB)
                    m.write(DB + 0xb34, 2 << 27)
                    m.call(0xc60ac, m.menu, 1)
                    self.assertEqual(m.call(0x76374, m.RENDERER), 1)
                    op = 34 if view == ORDER else 35
                    self.assertEqual(m.call(m.read(0x1e0068), UI, (-op) & 0xffffffff), 1)
                    self.assertEqual(m.call(0x76374, m.RENDERER), 2 if view == ORDER else 0)
                if view==SEARCH:
                    self.assertEqual(m.read(m.read(m.menu + 0x8c)+0x18), UI)
                    self.assertEqual(m.call(0x76374, m.RENDERER), 0)

    def test_playing_track_selected_after_headings_and_viewport_restored(self):
        m = constructed_viewport(self.image, (1,)*8+(2,)*8)
        entry = m.wrappers[10]
        m.write(QUERY+0x44, PLAYLIST)
        m.write(DB+4, AUDIO)
        m.write(AUDIO+0x2a8,entry)
        m.write(QUERY+0xa7c,0x1000f000,1)
        m.write(0x1000f000,PLAYLIST)
        pascal(m,UI+0x28,'Track 11')
        pascal(m,UI+0x628,'Track 1')
        renderer = 0x10068000
        m.write(0x1041a218, 1)
        m.write(renderer+0x18, m.read(m.disc_parent+0x10))
        m.write(renderer+0x24,m.disc_list)
        m.hook(0x64a48, lambda: renderer if m.reg(0)==0x2500 else UI)
        m.hook(0xe24d0,lambda:0)
        m.disc_select(6)
        m.call(0xab52c, m.disc_list, 3)
        original = m.disc_position()
        self.assertEqual(original, (6,3))
        def action(n):
            return m.call(m.read(0x1e0068),UI,(-n)&0xffffffff)
        self.assertEqual(action(10),1)
        self.assertEqual(action(12),1)
        m.call(0xe2d40,UI)
        self.assertEqual(action(13),1)
        self.assertEqual(m.disc_position()[0],12)
        self.assertEqual(m.call(0x76374,renderer),10)
        self.assertEqual(action(14),1)
        self.assertEqual(m.disc_position(),original)

    def test_queue_list_title_and_stale_hold(self):
        m=live_queue(self.image)
        model,lst,renderer=0x10091000,0x10092000,0x10093000
        m.write(UI,0x26294)
        m.write(model,0x22fd4)
        m.write(model+0x14,1,UI,lst)
        m.write(lst+0x1c,QUEUE+2)
        m.write(0x1041a218,1)
        m.hook(0x64a48,lambda:renderer)
        m.hook(0x76374,lambda:3)
        self.assertEqual(m.call(0x22fd4+m.read(0x23024),model,0x53747220,0x3367,OUT),1)
        if self.image[0x766b8:0x766bc] in (b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),5)),b'Beta\0')
        else:
            self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),7)),b'> Beta\0')
        self.assertEqual(m.call(0x26294+m.read(0x262e4),UI,0x53747220,0x6232,OUT),1)
        expected=b'Playing Next\0' if self.image[0x766b8:0x766bc] in (b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0') else b'+3 / 3 min\0'
        self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),len(expected))),expected)
        self.assertEqual(m.call(m.read(0x1e0068),UI,(-43)&0xffffffff),1)
        before=ordered(m)
        from verify_r52_queue import AUDIO as queue_audio
        m.write(queue_audio+0x2a8,m.items[2])
        self.assertEqual(m.call(m.read(0x1e0068),UI,(-45)&0xffffffff),0)
        self.assertEqual(ordered(m),before)

    def test_speaker_uses_native_song_bitmap_for_the_live_occurrence(self):
        if self.image[0x766b8:0x766bc] not in (b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.skipTest('Earlier queues used a text marker')
        from verify_r52_queue import AUDIO as queue_audio
        m=live_queue(self.image)
        model,lst,provider=0x10091000,0x10092000,0x10093000
        m.write(UI,0x26294)
        m.write(UI+0x10,provider)
        m.write(model,0x22fd4)
        m.write(model+0x14,1,UI,lst)
        m.write(lst+0x1c,QUEUE+2)
        calls=[]
        m.hook(0x69b30,lambda:calls.append((m.reg(0),m.reg(1))) or 0x10094000)
        def icon(row):
            m.write(model+0x14,row)
            self.assertEqual(m.call(0x22fd4+m.read(0x23024),model,0x424d6170,0x3368,OUT),1)
            return m.read(OUT)
        self.assertEqual(icon(1),0x10094000)
        self.assertEqual(icon(3),0)
        m.write(queue_audio+0x2a8,m.items[3])
        self.assertEqual(icon(1),0)
        self.assertEqual(icon(3),0x10094000)
        self.assertEqual(icon(5),0)
        self.assertEqual(calls,[(provider,0x3337)]*2)

    def test_queue_action_cannot_cross_an_unlock_before_mutation(self):
        from verify_r52_queue import AUDIO as queue_audio, HEADER as queue_header
        m=live_queue(self.image)
        m.write(UI,0x26294)
        m.write(0x1041a218,1)
        m.hook(0x64a48,lambda:0x10093000)
        m.hook(0x76374,lambda:3)
        cmd=m.read(0x1e0068)
        self.assertEqual(m.call(cmd,UI,(-43)&0xffffffff),1)
        # Playback can advance as soon as the database lock is released.
        depth=0
        def lock():
            nonlocal depth
            depth+=1
        def unlock():
            nonlocal depth
            depth-=1
            if not depth and m.read(queue_header+0x2c)>>16==5:
                m.write(queue_audio+0x2a8,m.items[2])
        m.hook(0x98b48,lock)
        m.hook(0xdfa74,unlock)
        self.assertEqual(m.call(cmd,UI,(-46)&0xffffffff),1)
        self.assertEqual(depth,0)
        self.assertEqual(ordered(m),[1,2])

    def test_move_earlier_song_reveals_its_new_row(self):
        m=live_queue(self.image,current=3)
        renderer,lst=0x10093000,0x10092000
        m.write(UI,0x26294)
        m.write(0x1041a218,1)
        m.write(renderer+0x24,lst)
        m.write(lst,0x29030)
        m.write(lst+0x1c,QUEUE+2)
        m.write(lst+0xa0,5)
        m.hook(0x64a48,lambda:renderer)
        m.hook(0x76374,lambda:1)
        revealed=[]
        m.hook(0xd10e8,lambda:revealed.append(m.reg(1)))
        m.hook(0xbfdd4,lambda:0)
        for action in (43,44,41):
            self.assertEqual(m.call(m.read(0x1e0068),UI,(-action)&0xffffffff),1)
        self.assertEqual(ordered(m),[1,3,4,2,5])
        self.assertEqual(revealed,[3])

    def test_pinned_search_menu_returns_directly_home(self):
        if self.image[0x766b8:0x766bc] not in (b'r53\0', b'r54\0', b'r55\0', b'r56\0', b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.skipTest('introduced in r53')
        m=playback_machine(self.image,1882)
        m.hook(0xe24d0,lambda:0)
        m.write(0x1041a218,1)
        m.hook(0x64a48,lambda:0x10012000)
        home = records(directory(self.image)['Menu'][1][0x2512])
        row, = [r for r in home if word(r,32)==0x260a]
        m.run(word(row,12)>>2,m.event)
        self.assertEqual(screen(m),2564)
        self.assertEqual(m.binding(3,0x6e)>>2,2566)
        m.run(2566,m.event)
        self.assertEqual(m.read(APP+0x104),m.source_node)
        self.assertEqual(screen(m),1882)
        self.assertEqual(m.audio_requests,[])

    def test_search_typed_title_plays_original_index(self):
        from verify_r54 import strip, turn, done
        m=playback_machine(self.image,2075)
        for i,w in enumerate(m.wrappers):
            m.write(m.read(w+0x20)+0x24,i+1)
        m.hook(0xe24d0,lambda:0)
        m.write(0x1041a218,1)
        m.hook(0x64a48,lambda:0x10012000)
        m.hook(0x76374,lambda:1)
        m.run(2563,m.event)
        self.assertEqual(screen(m),2564)
        self.assertEqual(m.binding(3,0x6f)>>2,2565)
        if strip(self.image):
            turn(m, 1)
        m.run(2565,m.event)
        getter=0x26294+m.read(0x262e4)
        self.assertEqual(m.call(getter,UI,0x53747220,0x6233,OUT),1)
        self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),2)),b'B\0')
        m.run(2591 if strip(self.image) else 2566,m.event)
        self.assertEqual(screen(m),2564)
        m.run(2565,m.event)
        m.hook(0x76374,lambda:0)
        if strip(self.image):
            done(m)
        else:
            m.run(2565,m.event)
        if self.image[0x766b8:0x766bc] in (b'r54\0', b'r55\0', b'r56\0', b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.assertFalse(m.audio_requests)
            m.run(2565,m.event)
        self.assertEqual(m.audio_requests,[m.wrappers[1]])
        self.assertEqual(screen(m),2015)
        for offset, name in ((0x28,'B song'),(0x428,'B'),(0x628,'A')):
            pascal(m,UI+offset,name)
        m.run(2536,m.event)
        m.run(1888,m.event)
        m.run(2538,m.event)
        self.assertEqual(screen(m),2075)
        m.run(m.binding(3,0x6e)>>2,m.event)
        m.run(m.binding(3,0x6e)>>2,m.event)
        self.assertEqual(screen(m),2564)
        m.run(2565,m.event)
        # The fixture has only one temporary queue, so check the second
        # request at the native playback entry, before queue allocation.
        self.assertEqual(m.playback_entries,[(1,0),(1,0)])

    def test_hold_menu_only_toggles_at_home(self):
        m = ScriptVM(self.image)
        m.history([(1882, 0)])
        m.write(m.global_slot(0x9a0), 0xc0000002)
        calls = []
        m.hook(0x7f41c, lambda: calls.append(1))
        m.hook(0xad7a4, lambda: calls.append(2))
        m.run(2120, m.event)
        self.assertEqual(calls, [1])
        self.assertEqual(screen(m), 1882)

    def test_changed_entry_cannot_be_added_or_removed(self):
        for remove in (False, True):
            with self.subTest(remove=remove):
                view = 0x6107 if remove else 0x6100
                with patch.object(verify_actions, 'ScriptVM',
                                  lambda data: ActionsVMDisplay(data, view=view)):
                    m = menu_machine(self.image)
                state(m, playing_otg=remove, ui=UI)
                added = mutation_services(m)
                a = CURRENT + 0x200
                m.cpu.mem_write(a, bytes(m.cpu.mem_read(CURRENT, 0x40)))
                m.write(a + 0x10, 15)
                m.write(a + 0x20, TRACK)  # duplicate occurrence, same song
                m.write(AUDIO + 0x2a8, a)
                m.prepare_renderer()
                m.call(0xdd19c, m.RENDERER, view, 0, 30, 300)
                m.run(2536, m.event)
                m.run(1888, m.event)
                m.call(0xc60ac, m.menu, action_row(self.image, 5))
                m.write(AUDIO + 0x2a8, CURRENT)
                before = m.read(HEADER + 0x2c)
                posts = []
                del m.hooks[0xaba84]
                m.hook(0xab854, lambda: posts.append(m.reg(0)) or 1)
                m.hook(0xd915c, m.free)
                m.hook(0xd9a50, m.free)
                m.call(0x1b518, m.RENDERER)
                self.assertEqual(m.read(posts[-1]+8),0x4d6e7543)
                self.assertEqual(m.call(0x80870, m.RENDERER, posts[-1]), 1)
                self.assertEqual(screen(m), 2015)
                self.assertEqual(m.read(HEADER + 0x2c), before)
                self.assertNotIn(('decoder_stop', CURRENT), m.events)
                self.assertNotEqual(m.read(added + 0x20), TRACK)

    def test_browse_restores_query_and_original_branch(self):
        for action, dest in ((2538, 2075), (2539, 2092)):
            with self.subTest(action=action):
                m = playback_machine(self.image, 2075)
                for item in m.wrappers:
                    m.write(m.read(item + 0x20) + 0x30, 1)
                m.call(0xe2d40, UI)
                m.run(2075)
                m.run(2076, m.event)
                parent = m.read(APP + 0x104)
                for offset, name in ((0x28, 'B song'), (0x428, 'B'), (0x628, 'A')):
                    pascal(m, UI + offset, name)
                pascal(m, QUERY + 0x270, 'B')
                m.run(2536, m.event)
                m.run(1888, m.event)
                m.run(action, m.event)
                self.assertEqual(screen(m), dest)
                m.run(m.binding(3, 0x6e) >> 2, m.event)
                self.assertEqual(m.read(APP + 0x104), parent)
                self.assertEqual(m.read(QUERY + 0x270), 0x420001)
                self.assertEqual(m.audio_requests, [m.wrappers[1]])
                m.run(m.binding(3, 0x6e) >> 2, m.event)
                self.assertEqual(m.read(APP + 0x104), m.source_node)

    def test_visible_labels(self):
        g = directory(self.image)
        self.assertEqual(g['Str '][1][0x6131], b'Stop & Remove\0')
        self.assertEqual(word(g['Menu'][1][0x6102], 0), 7)
        self.assertEqual(word(g['Menu'][1][0xffffff55], 0), 9 if self.image[0x766b8:0x766bc] in (b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0') else 8)

    def test_round_and_pause(self):
        m = ScriptVM(self.image)
        getter = word(self.image, 0x256c0) + 0x25670
        for phase, round_, running, remaining, label, action in (
                (0, 0, 0, 1500, 'Focus 1 of 4', 'Start'),
                (0, 3, 1, 600, 'Focus 4 of 4', 'Pause'),
                (1, 0, 0, 123, 'Break', 'Resume'),
                (2, 3, 0, 80, 'Long Break', 'Resume')):
            m.hook(0x384104, lambda: m.write(m.reg(0) + 12, phase, round_, running, remaining))
            for key, text in ((0x6142, label), (0x6144, action)):
                self.assertEqual(m.call(getter, 0, 0x53747220, key, OUT), 1)
                self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT), len(text) + 1)),
                                 text.encode() + b'\0')


if __name__ == '__main__':
    import json
    path = Path(sys.argv.pop(1))
    Interface.image = load_image(path)
    Interface.sleep = json.loads((path.with_suffix('.artifacts')/'r52-sleep-symbols.json').read_bytes())
    Interface.ui_symbols = json.loads((path.with_suffix('.artifacts')/'r52-ui-symbols.json').read_bytes())
    unittest.main()

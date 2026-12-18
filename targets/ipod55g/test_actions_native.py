"""Native ARM/ScriptVM action checks; graphics, storage allocator and OS are fixtures.

Run using the repository .venv with Unicorn JIT permission. No device writes.
"""
import struct
import tempfile
import unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
import actions
from image import load_stock,resources,word,script_functions
from layout import link,install_elf,extend_resources,finish
from scripts import merge_scripts,make_record
from research_actions import Machine,ScriptVM,APP,RENDERER,UI,QUERY,PREFS

PLAYING,QUEUE,OTG=0x10010800,0x10011000,0x10012000
HEADER,OTG_HEADER,ORDER,SHUFFLE=0x10013000,0x10013100,0x10014000,0x10014100
TRACK,ENTRY,SECOND,SOURCES=0x10015000,0x10016000,0x10016040,0x10017000
TRUE,FALSE=0xc0000002,0xc0000000


def seed(m,removing=False):
    m.write(0x1081e9ec,1) # Database scope singleton already initialized at boot.
    m.write(UI+0x1c,QUERY,PLAYING)
    m.write(QUERY,1,QUEUE,QUEUE)
    m.write(QUERY+0xca0,PREFS);m.write(QUERY+0xce0,OTG)
    m.write(QUERY+0xcfc,SOURCES,1);m.write(SOURCES,QUEUE)
    for queue,header in ((QUEUE,HEADER),(OTG,OTG_HEADER)):
        m.write(queue+4,0x706c7374);m.write(queue+0xc,0x10018000)
        m.write(queue+0x28,header)
        m.cpu.mem_write(header+0x32,struct.pack('<H',2))
        m.write(queue+0x300,ORDER,SHUFFLE)
    live=OTG if removing else QUEUE
    m.write(PLAYING+4,live);m.write(PLAYING+0x14,0)
    for entry,ident in ((ENTRY,17),(SECOND,18)):
        m.write(entry,live);m.write(entry+0x10,ident);m.write(entry+0x20,TRACK)
    m.write(TRACK+0x24,ENTRY);m.write(ENTRY+0x28,SECOND)
    m.write(ORDER+0x10,ENTRY,SECOND);m.write(SHUFFLE+0x10,SECOND,ENTRY)
    m.events=[]
    m.hook(0x1ea6f8,lambda:m.events.append(('refresh-add',)))
    m.hook(0x1e7f08,lambda:m.events.append(('refresh-remove',)))
    m.hook(0xa7f9c,lambda:m.freed.append(m.reg(0)))


def metadata(m,text='Track Album'):
    m.write(UI+0x28,0x676608,TRACK,QUERY,1)
    m.hook(0x255c60,lambda:1)
    def get():
        blob=struct.pack('<H',len(text))+text.encode('utf-16le')
        m.cpu.mem_write(m.reg(1),blob)
        return 0
    m.hook(0x9f8a4,get);m.hook(0x9f8f0,get)


class ActionsNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock=load_stock(Path('iPod_25.1.3.ipsw')).osos
        Path('build').mkdir(exist_ok=True)
        cls.directory=Path(tempfile.mkdtemp(prefix='ipod55g-actions-native-',dir='build'))
        import disc_patch
        sources=('actions.c','disc_separators.c','disc_hooks.S','disc_render.c')
        elf=link([Path(__file__).parent/name for name in sources],cls.directory,'actions_album')
        working,cls.symbols=install_elf(cls.stock,elf)
        disc_patch.apply(working,cls.symbols)
        cls.updates,cls.scripts=actions.changes(cls.stock)
        actions.patch(working,cls.symbols)
        updates={tag:dict(rows)for tag,rows in cls.updates.items()}
        updates['TCmd']={0x2380:merge_scripts(cls.stock,cls.scripts)}
        extend_resources(working,updates);cls.image=finish(working)
        (cls.directory/'osos.bin').write_bytes(cls.image)
    def machine(self,removing=False,vm=False):
        m=ScriptVM(self.image) if vm else Machine(self.image)
        seed(m,removing)
        return m
    def run_action(self,m,operation,album=True):
        return m.call(self.symbols['actions_album' if album else 'actions_artist'],UI,operation)
    def vm(self,removing=False):
        m=self.machine(removing,True)
        m.hook(0x1d3050,lambda:{0x5e00:RENDERER,0x6380:UI}.get(m.reg(0),0))
        for typ,raw,atom,vt in ((2,APP,0x1392,0x66fe10),(3,RENDERER,0x1393,0x66fa6c),(33,UI,0x13a4,0x670fbc)):
            m.write(raw,vt);m.bind(atom,typ,raw)
        for atom in range(0x1394,0x1398):m.write(m.globals+4*(atom-5010),FALSE)
        return m
    def selector_hook(self,m,typ,selector,fn):
        ptr,virtual=m.member(typ,selector)
        vt={2:0x66fe10,3:0x66fa6c,33:0x670fbc}[typ]
        m.hook(m.read(vt+ptr) if virtual else ptr,fn)
    def test_hold_menu_toggles_backlight_only_at_home_after_stock_guards(self):
        m=self.vm()
        history=self.history(m)
        m.bind(0x13de,53,0x1001e000)
        m.write(0x1001e000,0x1001e100)
        ptr,virtual=m.member(53,0x25c)
        if virtual:m.write(0x1001e100+ptr,0x1001e800)
        m.hook(0x1001e800 if virtual else ptr,lambda:0)
        ptr,virtual=m.member(32,0xee)
        if virtual:m.write(0x1001d100+ptr,0x1001d800)
        toggles=[]
        m.hook(0x1001d800 if virtual else ptr,lambda:toggles.append(m.reg(0)) or 0)
        m.call(0x1d27e8,APP,4002*4+2)
        self.selector_hook(m,33,0x170,lambda:1)
        m.run(3970,0)
        self.assertEqual(toggles,[])
        self.selector_hook(m,33,0x170,lambda:0)
        m.run(3970,0)
        self.assertEqual(toggles,[0x1001d000])
        self.assertEqual(self.history_chain(m,history),[4002])
        m.call(0x1d27e8,APP,4244*4+2)
        m.run(3970,0)
        self.assertEqual(toggles,[0x1001d000])
        self.assertEqual(self.history_chain(m,history),[4002])

    def test_playing_next_script_push_reveal_jump_and_back(self):
        m=self.vm()
        history=self.history(m)
        for atom in (4002,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
        m.write(0x1081d9cc,PLAYING)
        m.hooks.pop(0x140384)  # Execute the screen's native activation.
        m.write(PLAYING+0x14,1)
        selected=[]
        self.selector_hook(m,3,0xbc,lambda:selected.append(m.reg(1)) or 0)
        self.assertEqual(m.run(5101,0),TRUE)
        self.assertEqual(selected,[1])
        self.assertEqual(self.history_chain(m,history),[5102,actions.SCREEN,4244,4002])
        self.assertIn((0x7c,3,0x6f,5103*4+2),m.navigation)
        self.assertEqual(m.run(3973,0),TRUE)
        self.assertEqual(self.history_chain(m,history),[actions.SCREEN,4244,4002])
        m.write(PLAYING+4,0)
        m.run(5101,0)
        self.assertEqual(self.history_chain(m,history),[actions.SCREEN,4244,4002])

    def test_home_queue_uses_stock_music_when_empty(self):
        for active in (True,False):
            m=self.vm()
            history=self.history(m)
            m.call(0x1d27e8,APP,4002*4+2)
            m.write(0x1081d9cc,PLAYING)
            if not active:m.write(PLAYING+4,0)
            self.assertEqual(m.run(5104,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[5102 if active else 4158,4002])

    def test_recent_retained_list_rebinds_and_selects_the_sixtieth_album(self):
        from test_disc_native import DiscSeparatorsNative, MODEL_GET, STR, OUT
        factory = DiscSeparatorsNative()
        rows = [(f'Album {i:02}', 1, 1) for i in range(63)]
        m, entries = factory.library(rows, album='', image=self.image)
        m.hook(0xb79e0, lambda: 0)
        for i, entry in enumerate(entries):
            m.write(m.read(entry+0x20)+0x54, 0xe0000000+i)
        root, listing = factory.view(m, actions.RECENT)
        self.assertEqual(m.read(listing+0xb8), 0)
        self.attach_empty_view(m, root)
        self.assertEqual(self.run_action(m, -14), 60)
        m.call(0x17de1c, root, 1)
        m.call(0x19d024, RENDERER, 0, root, 0)
        self.run_action(m, -16)
        self.assertEqual(m.read(listing+0xb8), 60)
        self.assertEqual(m.read(listing+0x60)-m.read(listing+0x58), 60*24)
        self.assertEqual(self.run_action(m, -15), 63)  # Center before any wheel motion
        model = m.read(listing+0xa4)
        for row in (0, 59):
            factory.select(m, listing, row)
            self.run_action(m, -16)
            self.assertEqual(self.run_action(m, -15), 63-row)
            m.write(model+0x14, row)
            self.assertEqual(m.call(m.read(MODEL_GET), model, STR, actions.RECENT_TITLE, OUT), 1)
            self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT), 9)), f'Album {62-row:02}\0'.encode())

    def attach_empty_view(self, m, root):
        scroll,viewport=m.children(root)
        m.write(scroll+0x84,viewport)
        m.write(RENDERER+0x18,root)
        parent=0x1007a000
        m.write(parent,m.read(root))
        m.write(parent+0x20,0x800)
        m.write(root+0x10,parent)
        m.write(root+0x20,m.read(root+0x20)|0x1800)
        for cb in (0x25aa40,0x2193e0,0x11e16c,0x141cf0,0x13ce54,0x1d2a7c,0x1c2428,0x21ac04,0x21ab98):
            m.hook(cb,lambda:0)
        m.hook(0x21f37c,lambda:0) # no asynchronous redraw assistance

    def test_queue_has_plain_title_and_rebinds_an_initially_empty_list(self):
        from test_disc_native import DiscSeparatorsNative, OUT, STR
        factory=DiscSeparatorsNative()
        m,entries=factory.library([('Alpha',1,1)]*4,image=self.image)
        m.write(0x1081d9cc,PLAYING)
        m.write(PLAYING+0x14,1)
        root,listing=factory.view(m,0x7110)
        self.assertEqual(m.read(listing+0xb8),0)
        # The screen already exists before the first queue snapshot. Supply
        # its viewport, scrollbar attachment and display/kernel boundaries.
        self.attach_empty_view(m, root)
        self.assertEqual(self.run_action(m,-9),1)
        m.call(0x17de1c,root,1)
        m.call(0x19d024,RENDERER,0,root,0)
        self.assertEqual(self.run_action(m,-10),1)
        self.assertEqual(m.read(RENDERER+0x28),listing)
        self.assertEqual(m.read(listing+0xb8),4)
        self.assertEqual(m.read(listing+0x60)-m.read(listing+0x58),4*24)
        m.call(0x19d4bc,RENDERER,1)
        self.assertEqual(factory.selected(m,listing),1)
        # Execute the stock list paint loop and both native text getters.
        # Capture the model position at each text draw. Replay the real
        # getter for that position without running the LCD rasterizer.
        labels=[]
        def draw_text():
            labels.append((m.reg(0),m.read(m.read(listing+0xa4)+0x14)))
        m.hook(0x2448b4,draw_text)
        m.write(OUT,0,0,48,320)
        rows=[]
        def capture(cpu,pc,size,context):
            if pc==self.symbols['actions_row'] and m.reg(1)==STR:rows.append(m.reg(3))
        m.cpu.hook_add(UC_HOOK_CODE,capture)
        m.call(0x23b024,listing,0,OUT)
        self.assertEqual(len(labels),2)
        self.assertEqual([m.read(w+0x1c) for w,_ in labels],[0x7113]*2)
        self.assertEqual([row for _,row in labels],[0,1])
        for widget,row in labels:
            m.write(m.read(listing+0xa4)+0x14,row)
            m.call(0x2447b8,widget)
            text=bytes(m.cpu.mem_read(m.read(widget+0xc4),8))
            self.assertEqual(text,f'Track {row+1}\0'.encode())
        self.assertEqual(rows[-2:],[0,1])
        self.assertIn(actions.call(4020,actions.integer(0x80),actions.integer(0x7110)),
                      script_functions(self.image)[5101])
        self.assertNotIn('summary_position',self.symbols)

    def test_live_queue_widget_uses_play_order_and_checked_jump(self):
        from test_disc_native import DiscSeparatorsNative, MODEL_GET, STR, OUT
        factory=DiscSeparatorsNative()
        for flags in (0,1,0x200,0x201):
            with self.subTest(flags=flags):
                m,entries=factory.library([('Alpha',1,1),('Beta',1,1),('Gamma',1,1)],image=self.image)
                m.write(0x1081d9cc,PLAYING)
                m.write(QUEUE+0x304,SHUFFLE)
                m.write(SHUFFLE+0x10,entries[1],entries[2],entries[0])
                m.write(PLAYING+0x14,1)
                m.write(QUEUE+0xec,flags)
                self.assertEqual(self.run_action(m,-9),1)
                _,listing=factory.view(m,0x7110)
                self.assertEqual(m.read(listing+0xb8),3)
                notices=[]
                m.hook(0x21f37c,lambda:notices.append((m.reg(1),m.reg(2))) or 7)
                self.assertEqual(m.call(m.read(0x670fa8),UI,0x564d6178,0x63c6),7)
                self.assertEqual(notices,[(0x564d6178,0x63c6),(0x564d6178,0x7112)])
                notices.clear()
                m.write(RENDERER+0x28,0)
                self.assertEqual(m.call(m.read(0x670fa8),UI,0x564d6178,0x63c6),7)
                self.assertEqual(notices,[(0x564d6178,0x63c6)])
                m.write(RENDERER+0x28,listing)
                model=m.read(listing+0xa4)
                order=[1,2,0] if flags&1 else [0,1,2]
                if flags&0x200:order.reverse()
                for row,track in enumerate(order):
                    m.write(model+0x14,row)
                    self.assertEqual(m.call(m.read(MODEL_GET),model,STR,0x7113,OUT),1)
                    label=bytes(m.cpu.mem_read(m.read(OUT),16)).split(b'\0')[0].decode()
                    self.assertEqual(label,f'Track {track+1}')
                    m.write(UI+0x10,0x10093000)
                    m.hook(0x21f254,lambda:0x10094000 if (m.reg(0),m.reg(1),m.reg(2))==
                           (0x10093000,0x424d6170,0x63e0) else 0)
                    self.assertEqual(m.call(m.read(MODEL_GET),model,0x424d6170,0x7116,OUT),1)
                    self.assertEqual(m.read(OUT),0x10094000 if row==1 else 0)
                factory.select(m,listing,2)
                jumps=[]
                m.hook(0x1ed8f4,lambda:0)
                m.hook(0x1d2ee8,lambda:0)
                # Execute the native existing-queue jump through 235a54 and
                # 9c838. Supply the audio commit and playback task boundaries.
                m.write(PLAYING,0x1001e000)
                m.write(0x1001e008,0x1001e100)
                m.hook(0x1001e100,lambda:1)
                m.hook(0x195fa0,lambda:1)
                m.hook(0xac6f4,lambda:jumps.append((m.reg(0),m.reg(1))) or 0)
                m.hook(0x1ea6f8,lambda:0)
                m.write(PREFS+4,0x10019000)
                m.write(entries[order[2]]+0x10,88)
                self.assertEqual(self.run_action(m,-11),0)
                self.assertEqual(jumps,[])
                m.write(entries[order[2]]+0x10,100+order[2])
                self.assertEqual(self.run_action(m,-11),1)
                self.assertEqual(jumps,[(0x10019000,entries[order[2]])])
                m.write(QUEUE+0xec,flags^1)
                self.assertEqual(self.run_action(m,-11),0)
                self.assertEqual(jumps,[(0x10019000,entries[order[2]])])

    def test_multidisc_shortcut_focus_is_a_visible_track(self):
        from test_disc_native import DiscSeparatorsNative
        factory=DiscSeparatorsNative()
        m,entries=factory.library([('Alpha',i//4+1,3) for i in range(12)],image=self.image)
        factory.build_index(m)
        m.write(UI+0x28,0x676608,m.read(entries[11]+0x20),QUERY,1)
        m.hook(0x255c60,lambda:1)
        self.assertEqual(self.run_action(m,-8),14)
        _,listing=factory.view(m)
        for callback in (0x13ce54,0x1d2a7c,0x1c2428):m.hook(callback,lambda:0)
        m.call(0x19de04,RENDERER,listing)
        m.call(0x19d4bc,RENDERER,14)
        self.assertEqual(factory.selected(m,listing),14)
        self.assertEqual(factory.logical(m),11)
        self.assertEqual(m.read(listing+0x58),(-13*24)&0xffffffff)
        m.write(UI+0x2c,TRACK)
        self.assertEqual(self.run_action(m,-8),0)

    def test_playing_next_duplicate_tracks_use_one_speaker_and_stale_rows_cannot_jump(self):
        from test_disc_native import DiscSeparatorsNative, MODEL_GET, STR, BMAP, OUT
        factory=DiscSeparatorsNative()
        m,entries=factory.library([('Alpha',1,1)]*2,image=self.image)
        m.write(entries[1]+0x20,m.read(entries[0]+0x20))
        m.write(0x1081d9cc,PLAYING)
        self.assertEqual(self.run_action(m,-9),1)
        _,listing=factory.view(m,0x7110)
        model=m.read(listing+0xa4)
        m.write(UI+0x10,0x10093000)
        m.hook(0x21f254,lambda:0x10094000)
        for current in (0,1):
            m.write(PLAYING+0x14,current)
            for row in (0,1):
                m.write(model+0x14,row)
                m.call(m.read(MODEL_GET),model,STR,0x7113,OUT)
                self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT),8)),b'Track 1\0')
                m.call(m.read(MODEL_GET),model,BMAP,0x7116,OUT)
                self.assertEqual(m.read(OUT),0x10094000 if row==current else 0)
        m.write(PREFS+4,0x10019000)
        factory.select(m,listing,0)
        m.hook(0x1ede14,lambda:self.fail('jumped to a replaced row'))
        m.write(ORDER+0x10,entries[1],entries[0])
        self.assertEqual(self.run_action(m,-11),0)
        m.write(QUEUE+0x300,0)
        self.assertEqual(self.run_action(m,-11),0)
        self.assertEqual(self.run_action(m,-9),0)

    def test_resource_tree_links_all_contexts(self):
        for view,child,menu,count in ((0x7100,0x7101,0x7102,7),(0x7107,0x7108,0x7109,7),(0x710a,0x710b,0x710c,5)):
            parent=actions.records(self.updates['View'][view]);listing=actions.records(self.updates['View'][child])
            self.assertEqual((word(parent[0],0x64),word(parent[1],0xc),word(parent[1],0x14)),(child,)*3)
            self.assertEqual(word(listing[0],0xc),menu)
            self.assertEqual(len(actions.records(self.updates['Menu'][menu])),count)
        root=actions.records(self.updates['View'][0x5e15])
        keys=[word(r,12)for r in root]
        for key in (0x7100,0x7107,0x710a):self.assertEqual(keys.count(key),1)
    def test_native_vm_screen_live_queue_and_stock_keys(self):
        for removing,expected in ((False,0x7100),(True,0x7107)):
            m=self.vm(removing);calls=[]
            for typ,selector in ((2,0x7c),(3,0x9d),(3,0xb6)):
                self.selector_hook(m,typ,selector,lambda selector=selector:calls.append((selector,m.reg(1),m.reg(2),m.reg(3))) or 0)
            self.assertEqual(m.run(actions.SCREEN,0),TRUE)
            self.assertIn((0x7c,3,0x6f,4017*4+2),calls)
            self.assertIn((0x7c,3,0x6e,3973*4+2),calls)
            self.assertIn((0x7c,2,0x10,4220*4+2),calls)
            self.assertIn((0xb6,expected,0,0),calls)
    def test_native_vm_empty_context_omits_otg(self):
        m=self.vm();m.write(PLAYING+4,0);seen=[]
        for typ,selector in ((2,0x7c),(3,0x9d)):
            self.selector_hook(m,typ,selector,lambda:0)
        self.selector_hook(m,3,0xb6,lambda:seen.append(m.reg(1)) or 0)
        self.assertEqual(m.run(actions.SCREEN,0),TRUE);self.assertEqual(seen,[0x710a])
    def test_native_vm_failed_otg_does_not_flash(self):
        m=self.vm();m.write(PLAYING+4,0);seen=[]
        self.selector_hook(m,3,0xcc,lambda:seen.append(m.reg(1)) or 0)
        for atom in (actions.ADD,actions.REMOVE):self.assertEqual(m.run(atom,0),TRUE)
        self.assertEqual(seen,[])
    def test_native_selector_fallthrough(self):
        m=self.machine();seen=[]
        for name,original in (('actions_artist',0x1e969c),('actions_album',0x1e8e04)):
            m.hook(original,lambda original=original:seen.append((original,m.reg(0),m.reg(1))) or 37)
            self.assertEqual(m.call(self.symbols[name],UI,7),37)
        self.assertEqual(seen,[(0x1e969c,UI,7),(0x1e8e04,UI,7)])
    def test_browse_missing_and_empty_metadata_has_no_mutation(self):
        m=self.machine();before=bytes(m.cpu.mem_read(QUERY,0xd10))
        self.assertEqual(self.run_action(m,-3),0)
        metadata(m,'');self.assertEqual(self.run_action(m,-3),0)
        self.assertEqual(bytes(m.cpu.mem_read(QUERY,0xd10)),before)
    def test_browse_availability_only_does_not_reset(self):
        m=self.machine();metadata(m,'Álbum 🎵');before=bytes(m.cpu.mem_read(QUERY,0xd10))
        self.assertEqual(self.run_action(m,-2),1)
        self.assertEqual(bytes(m.cpu.mem_read(QUERY,0xd10)),before)
    def test_native_browse_reset_keeps_playback_and_copies_filter(self):
        for album,offset,mode in ((True,0x628,9),(False,0x228,5)):
            m=self.machine();metadata(m,'Café');playing=bytes(m.cpu.mem_read(PLAYING,0x30))
            m.write(QUERY+0x10,12,13,14,15)
            for off in (0xc88,0xc8c):m.write(QUERY+off,0x10019000+off)
            self.assertEqual(self.run_action(m,-3,album),1)
            self.assertEqual(bytes(m.cpu.mem_read(QUERY+offset,10)),b'\x04\x00C\x00a\x00f\x00\xe9\x00')
            self.assertEqual(bytes(m.cpu.mem_read(PLAYING,0x30)),playing)
            self.assertEqual(m.read(QUERY+0x10),0xffffffff)
            self.assertEqual(m.read(QUERY+0x18),0xffffffff)
            self.assertEqual(m.read(QUERY+0xc88),0)
            self.assertIn(0x10019000+0xc88,m.freed)
            self.assertEqual(m.cpu.mem_read(UI+0x48d,1)[0],mode)
    def test_browse_source_failure_does_not_install_filter(self):
        m=self.machine();metadata(m);m.write(QUERY+0xd00,0)
        self.assertEqual(self.run_action(m,-3),0)
        self.assertEqual(m.read(QUERY+0x628),0)
    def test_context_modes_and_stale_action_guard(self):
        m=self.machine();self.assertEqual(self.run_action(m,-5),0x7100)
        self.assertEqual(self.run_action(m,-7),0)
        m.write(PLAYING+4,OTG);m.write(ENTRY,OTG);m.write(SECOND,OTG)
        self.assertEqual(self.run_action(m,-5),0x7107)
        self.assertEqual(self.run_action(m,-6),0)
        self.assertEqual(m.events,[])
    def test_no_queue_invalid_index_and_special_entries(self):
        for offset,value in ((PLAYING+4,0),(PLAYING+0x14,2),(PLAYING+0x14,0xffffffff),(ENTRY+0x10,0)):
            m=self.machine();m.write(offset,value)
            self.assertEqual(self.run_action(m,-5),0x710a)
            self.assertEqual(self.run_action(m,-6),0)
        m=self.machine();m.cpu.mem_write(ENTRY+0x1d,b'\x01');self.assertEqual(self.run_action(m,-5),0x710a)
    def test_otg_capacity_and_allocation_failure_no_dirty(self):
        m=self.machine();m.cpu.mem_write(OTG_HEADER+0x32,struct.pack('<H',1000))
        self.assertEqual(self.run_action(m,-5),actions.VIEW)
        self.assertEqual(self.run_action(m,-6),0)
        m.cpu.mem_write(OTG_HEADER+0x32,struct.pack('<H',999));m.hook(0xd1df0,lambda:0)
        self.assertEqual(self.run_action(m,-6),0)
        self.assertEqual(m.cpu.mem_read(PREFS+0xb76,1),b'\0');self.assertEqual(m.events,[])
    def test_native_add_clones_exact_shuffled_duplicate(self):
        m=self.machine();new=0x10016100;m.cpu.mem_write(QUEUE+0xec,b'\x01')
        self.assertEqual(self.run_action(m,-5),actions.VIEW)
        def allocate_entry():
            self.assertEqual(m.reg(0),OTG);m.write(new,OTG);m.write(new+0x10,77);return new
        m.hook(0xd1df0,allocate_entry)
        m.hook(0xd6614,lambda:m.events.append(('insert',m.reg(0),m.reg(1),m.reg(2))))
        m.hook(0xb2bc4,lambda:m.events.append(('notify',m.reg(0),m.reg(1),m.reg(2))))
        self.assertEqual(self.run_action(m,-6),1)
        self.assertEqual(m.read(new+0x18),18) # SECOND exact entry, same underlying TRACK
        self.assertEqual(m.read(new+0x20),TRACK)
        self.assertEqual(m.events,[('insert',new,0,1),('notify',OTG+0x30,0x61706c69,new),('refresh-add',)])
        self.assertEqual(m.cpu.mem_read(PREFS+0xb76,1),b'\x01')
    def test_native_remove_notifies_before_free_and_unlinks_track(self):
        m=self.machine(True)
        self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW)
        m.hook(0xb2bc4,lambda:m.events.append(('notify',m.reg(1),m.reg(2),m.read(TRACK+0x24))))
        m.hook(0x96030,lambda:m.events.append(('free',m.reg(1),m.read(TRACK+0x24))))
        m.hook(0xad504,lambda:m.events.append(('reindex',m.reg(0))))
        self.assertEqual(self.run_action(m,-7),1)
        self.assertEqual(m.events,[('notify',0x64706c69,ENTRY,ENTRY),('free',ENTRY,SECOND),('reindex',OTG),('refresh-remove',)])
        self.assertEqual(m.read(TRACK+0x24),SECOND)
        self.assertEqual(m.cpu.mem_read(PREFS+0xb76,1),b'\x01')
    def test_native_remove_uses_current_index_at_open(self):
        m=self.machine(True);m.write(PLAYING+0x14,1);seen=[]
        self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW)
        m.hook(0x95958,lambda:seen.append(m.reg(0)) or 0)
        m.hook(0xad504,lambda:0)
        self.assertEqual(self.run_action(m,-7),1);self.assertEqual(seen,[SECOND])
    def test_incomplete_queue_is_rejected_before_index_lookup(self):
        for field in ('source_header','destination_header','database','queue_tag','otg_tag'):
            with self.subTest(field=field):
                m=self.machine()
                if field=='database':
                    m.write(QUEUE+0xc,0);m.write(OTG+0xc,0)
                else:
                    m.write({'source_header':QUEUE+0x28,'destination_header':OTG+0x28,
                             'queue_tag':QUEUE+4,'otg_tag':OTG+4}[field],0)
                reads=[]
                m.cpu.hook_add(UC_HOOK_MEM_READ,lambda c,k,a,s,v,x:reads.append(a),begin=0x32,end=0x33)
                self.assertEqual(self.run_action(m,-5),actions.EMPTY_VIEW)
                self.assertEqual(reads,[])
    def test_stale_edits_skip_building_an_unrelated_index(self):
        for removing in (False,True):
            for change in ('queue','prefs','owner','full'):
                if removing and change=='full': continue
                with self.subTest(removing=removing,change=change):
                    m=self.machine(removing)
                    self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW if removing else actions.VIEW)
                    if change=='queue': m.write(PLAYING+4,QUEUE if removing else OTG)
                    elif change=='prefs': m.write(QUERY+0xca0,0)
                    elif change=='owner':
                        for obj in (QUEUE,OTG): m.write(obj+0xc,0x10019000)
                    else: m.cpu.mem_write(OTG_HEADER+0x32,struct.pack('<H',1000))
                    m.write(OTG+0x300,0);m.write(QUEUE+0x300,0)
                    m.hook(0x1120bc,lambda:self.fail('rebuilt an index for a rejected edit'))
                    self.assertEqual(self.run_action(m,-7 if removing else -6),0)
                    self.assertEqual(m.events,[])
    def test_index_build_must_leave_the_playing_context_intact(self):
        for removing in (False,True):
            for change in ('none','advance','order','reverse','queue','prefs','database','destination',
                           'header','count','manager','query','base'):
                with self.subTest(removing=removing,change=change):
                    m=self.machine(removing)
                    live=OTG if removing else QUEUE
                    self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW if removing else actions.VIEW)
                    m.write(live+0x300,0)
                    builds=[];edits=[]
                    def rebuild():
                        builds.append(m.reg(0))
                        m.write(live+0x300,ORDER)
                        if change=='advance': m.write(PLAYING+0x14,1)
                        elif change=='order': m.cpu.mem_write(live+0xec,b'\1')
                        elif change=='reverse': m.cpu.mem_write(live+0xed,b'\2')
                        elif change=='queue': m.write(PLAYING+4,0)
                        elif change=='prefs': m.write(QUERY+0xca0,0)
                        elif change=='database': m.write(live+0xc,0x10019000)
                        elif change=='destination': m.write(QUERY+0xce0,0)
                        elif change=='header': m.write(OTG+0x28,0)
                        elif change=='count':
                            m.cpu.mem_write((OTG_HEADER if removing else HEADER)+0x32,struct.pack('<H',1))
                        elif change=='manager': m.write(UI+0x20,0)
                        elif change=='query': m.write(UI+0x1c,0)
                        elif change=='base': m.write(QUERY,2)
                        return 0
                    m.hook(0x1120bc,rebuild)
                    m.hook(0x95958,lambda:edits.append(m.reg(0)) or 0)
                    m.hook(0x93504,lambda:edits.append(m.reg(0)) or 1)
                    m.hook(0xad504,lambda:0)
                    self.assertEqual(self.run_action(m,-7 if removing else -6),int(change=='none'))
                    self.assertEqual(builds,[live])
                    self.assertEqual(edits,[ENTRY] if change=='none' else [])
                    self.assertEqual(m.cpu.mem_read(PREFS+0xb76,1),bytes([change=='none']))
                    if change!='none': self.assertFalse(m.events)
    def test_remove_disarms_the_entry_before_native_notification(self):
        m=self.machine(True)
        self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW)
        target=self.symbols['ipod55g_actions_target']
        m.hook(0xb2bc4,lambda:m.events.append(('target',m.read(target+12))))
        m.hook(0x96030,lambda:0)
        m.hook(0xad504,lambda:0)
        self.assertEqual(self.run_action(m,-7),1)
        self.assertEqual(m.events,[('target',0),('refresh-remove',)])
    def test_cached_entry_matches_the_native_accessor_in_both_orders(self):
        for removing in (False,True):
            m=self.machine(removing)
            live=OTG if removing else QUEUE
            edits=[]
            m.hook(0x95958,lambda:edits.append(m.reg(0)) or 0)
            m.hook(0x93504,lambda:edits.append(m.reg(0)) or 1)
            m.hook(0xad504,lambda:0)
            for flags in (0,1,0x200,0x201,0xffff,0xfdfe):
                m.cpu.mem_write(live+0xec,struct.pack('<H',flags))
                for row in (0,1,2,0xffffffff):
                    m.write(PLAYING+0x14,row)
                    expected=m.call(0x9c838,live,1+(flags&1),(flags>>9)&1,row)
                    view=self.run_action(m,-5)
                    edits.clear()
                    self.assertEqual(self.run_action(m,-7 if removing else -6),int(bool(expected)))
                    self.assertEqual(edits,[expected] if expected else [])
                    self.assertEqual(view,(actions.REMOVE_VIEW if removing else actions.VIEW)
                                     if expected else actions.EMPTY_VIEW)
    def test_open_actions_never_edits_a_different_entry(self):
        for removing in (False,True):
            for change in ('advance','duplicate','shuffle','replace','track','destination','database'):
                with self.subTest(removing=removing,change=change):
                    m=self.vm(removing)
                    queue=OTG if removing else QUEUE
                    for typ,key in ((2,0x7c),(3,0x9d),(3,0xb6)):
                        self.selector_hook(m,typ,key,lambda:0)
                    self.selector_hook(m,3,0xcc,lambda:m.events.append('flash') or 0)
                    m.hook(0x95958,lambda:m.events.append('remove') or 0)
                    m.hook(0x93504,lambda:m.events.append('add') or 1)
                    m.hook(0xad504,lambda:0)
                    self.assertEqual(m.run(actions.SCREEN,0),TRUE)
                    if change=='advance':
                        m.write(SECOND+0x20,TRACK+0x200);m.write(PLAYING+0x14,1)
                    elif change=='duplicate':
                        m.write(PLAYING+0x14,1)
                    elif change=='shuffle':
                        m.cpu.mem_write(queue+0xec,b'\1')
                    elif change=='replace':
                        m.write(ENTRY+0x10,40)
                    elif change=='track':
                        m.write(ENTRY+0x20,TRACK+0x200)
                    elif change=='destination':
                        other=OTG+0x500
                        m.cpu.mem_write(other,bytes(m.cpu.mem_read(OTG,0x310)))
                        m.write(QUERY+0xce0,other)
                    else:
                        for obj in (OTG,QUEUE):m.write(obj+0xc,0x10019000)
                    self.assertEqual(m.run(actions.REMOVE if removing else actions.ADD,0),TRUE)
                    self.assertEqual(m.events,[])
                    self.assertEqual(m.cpu.mem_read(PREFS+0xb76,1),b'\0')
                    if change!='advance':continue
                    self.assertEqual(m.run(actions.SCREEN,0),TRUE)
                    self.assertEqual(m.run(actions.REMOVE if removing else actions.ADD,0),TRUE)
                    self.assertEqual(m.events[0],'remove' if removing else 'add')
                    self.assertEqual(m.events[-1],'flash')
    def test_remove_consumes_the_open_entry_even_if_index_is_reused(self):
        m=self.machine(True)
        m.hook(0x95958,lambda:m.events.append('remove') or 0)
        m.hook(0xad504,lambda:0)
        self.assertEqual(self.run_action(m,-7),0)
        self.assertEqual(self.run_action(m,-5),actions.REMOVE_VIEW)
        self.assertEqual(self.run_action(m,-7),1)
        self.assertEqual(self.run_action(m,-7),0)
        self.assertEqual(m.events.count('remove'),1)
    def test_stock_toggle_resources_keep_native_cycle_command(self):
        rows=actions.records(self.updates['Menu'][0x7102])
        self.assertEqual(word(rows[0],12),5101*4+2)
        for row,prop in ((rows[3],0x6057),(rows[4],0x605b)):
            self.assertEqual(word(row,12),4320*4+2)
            self.assertEqual(word(row,28),0x60000000|prop)
            self.assertEqual(word(row,4),0x22)
    def test_patch_rejects_nonstock_binding(self):
        bad=bytearray(self.stock);struct.pack_into('<I',bad,0x4fcd68,0)
        with self.assertRaises(ValueError):actions.patch(bad,self.symbols)

    def history(self,m):
        history=0x10018000
        m.hook(0x25a974,m.allocate);m.hook(0x25a8f4,m.free)
        m.hook(0x13d080,lambda:0) # kernel ownership registration
        m.hook(0x1d2b6c,lambda:0) # app display snapshot outside isolated stack
        for off in (0x64,0x8c,0xb4):m.call(0x13b604,APP+off)
        m.write(0x1081da80,APP);m.call(0x13ca24,history);m.write(APP+0xe0,history)
        m.navigation=[]
        m.hook(0x140384,lambda:m.navigation.append(('dispatch',m.reg(0))) or 1)
        for selector in (0x71,0x72,0x75,0x7c,0x7d,0x7e,0x7f):
            self.selector_hook(m,2,selector,lambda selector=selector:m.navigation.append((selector,m.reg(1),m.reg(2),m.reg(3))) or 0)
        for selector in range(0x9d,0xe7):
            try:self.selector_hook(m,3,selector,lambda:0)
            except AssertionError:pass
        for selector in range(0x107,0x196):
            if selector not in (0x10f,0x111):self.selector_hook(m,33,selector,lambda:0)
        m.write(m.globals+4*(0x13a5-5010),0x5fdd*2+1)
        for atom in range(0x1398,0x13a4):m.write(m.globals+4*(atom-5010),FALSE)
        for atom in (0x13a6,0x13a7,0x13a0):m.write(m.globals+4*(atom-5010),FALSE)
        # Stock4102/4103 enter/suspend the Now Playing Timer controller.
        # Supply its scheduling boundary while executing the original scripts.
        m.write(0x1001d000,0x1001d100)
        m.write(0x1001d19c,0x1001d300,0x1001d304)
        m.hook(0x1001d300,lambda:0);m.hook(0x1001d304,lambda:0)
        m.bind(0x13a3,32,0x1001d000)
        m.write(0x1001a000,0);m.bind(0x13d5,56,0x1001a000);m.hook(0x248138,lambda:0)
        return history
    def history_chain(self,m,history):
        result=[];node=m.read(history+4)
        while node:
            result.append(m.read(node+0x24)//4);node=m.read(node+0x10)
            self.assertLess(len(result),20)
        return result
    def test_native_hold_center_open_consumes_release_and_keeps_home_back(self):
        m=self.vm();history=self.history(m)
        for atom in (4002,4244):m.call(0x1d27e8,APP,atom*4+2)
        self.assertEqual(m.run(4244,0),TRUE)
        self.assertIn((0x7c,2,0x6f,actions.OPEN*4+2),m.navigation)
        self.assertEqual(m.run(actions.OPEN,0),TRUE)
        self.assertEqual(self.history_chain(m,history),[actions.SCREEN,4244,4002])
        self.assertEqual(m.navigation[-1],(0x7c,3,0x6f,4008*4+2))
        # Native short Menu command pops one actual history node.
        self.assertEqual(m.run(3973,0),TRUE)
        self.assertEqual(self.history_chain(m,history),[4244,4002])
        self.assertEqual(m.run(4239,FALSE),TRUE)
        self.assertTrue(any(e[:3]==(0x7d,2,0x6f)for e in m.navigation))
        self.assertFalse(any(e[0]in (0x7c,0x7d)and e[1:3]==(2,0x6e)for e in m.navigation))
    def test_native_browse_replaces_old_query_history_then_menu_returns_actions(self):
        for command,leaf in ((actions.ALBUM,4164),(actions.ARTIST,4184)):
            m=self.vm();history=self.history(m);metadata(m,'Café')
            for atom in (4002,4202,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
            self.assertEqual(m.run(command,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[leaf,actions.SCREEN,4244,4002])
            self.assertEqual(m.run(3973,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[actions.SCREEN,4244,4002])
            # Home's real native unwind frees the obsolete nodes.
            self.assertEqual(m.run(3969,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[4002])
            self.assertTrue(m.freed)
    def test_native_browse_missing_metadata_stays_in_actions(self):
        m=self.vm();history=self.history(m)
        for atom in (4002,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
        before=self.history_chain(m,history)
        self.assertEqual(m.run(actions.ALBUM,0),TRUE)
        self.assertEqual(self.history_chain(m,history),before)
    def test_native_browse_reuses_safe_initialized_parents(self):
        for command,leaf in ((actions.ALBUM,4164),(actions.ARTIST,4184)):
            m=self.vm();history=self.history(m);metadata(m,'Café')
            m.instruction_limit=1000000
            m.hooks.pop(0x140384) # Execute initial activation and cleanup too.
            m.call(0x1d27e8,APP,4002*4+2)
            self.assertEqual(m.run(4246),TRUE)
            self.assertEqual(m.run(actions.OPEN,0),TRUE)
            head=m.read(history+4)
            playing=bytes(m.cpu.mem_read(PLAYING,0x30))
            callbacks=[]
            def observe(cpu,pc,size,context):
                if pc==0x140384:callbacks.append(m.reg(0)//4)
            m.cpu.hook_add(UC_HOOK_CODE,observe)
            for _ in range(2):
                callbacks.clear()
                self.assertEqual(m.run(command,0),TRUE)
                # Re-entering NP/Home needlessly restarts their scripts and
                # timers. Already safe parents should remain suspended.
                self.assertEqual(callbacks,[leaf])
                self.assertEqual(self.history_chain(m,history),[leaf,actions.SCREEN,4244,4002])
                self.assertEqual(m.read(m.read(history+4)+0x10),head)
                self.assertNotIn(head,m.freed)
                self.assertEqual(bytes(m.cpu.mem_read(PLAYING,0x30)),playing)
                self.assertEqual(m.read(m.globals+4*(0x1394-5010)),FALSE)
                self.assertEqual(m.run(3973,0),TRUE)
                self.assertEqual(m.read(history+4),head)
            self.assertEqual(m.run(3973,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[4244,4002])
            self.assertEqual(m.run(3969,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[4002])
    def test_parent_reuse_guard_is_read_only_and_rejects_other_history(self):
        for parents in ((4002,4244,actions.SCREEN),
                        (4002,4202,4244,actions.SCREEN),
                        (4002,actions.SCREEN),(4244,actions.SCREEN),
                        (4202,4002,4244,actions.SCREEN)):
            m=self.vm();history=self.history(m)
            for atom in parents:m.call(0x1d27e8,APP,atom*4+2)
            before={history:bytes(m.cpu.mem_read(history,0x2c))}
            node=m.read(history+4)
            while node:
                before[node]=bytes(m.cpu.mem_read(node,0x30));node=m.read(node+0x10)
            self.assertEqual(self.run_action(m,-4),int(parents==(4002,4244,actions.SCREEN)))
            for address,data in before.items():
                self.assertEqual(bytes(m.cpu.mem_read(address,len(data))),data)
        # Restore an exact chain, then reject active mutations and nonstandard
        # node kinds rather than interpreting their layouts as script history.
        m=self.vm();history=self.history(m)
        for atom in (4002,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
        nodes=[];node=m.read(history+4)
        while node:nodes.append(node);node=m.read(node+0x10)
        cases=[(0x1081da80,bytes(4)),(APP+0xe0,bytes(4)),
               (history,bytes(4)),(history+4,bytes(4)),(history+8,b'\x01')]
        for node in nodes:
            cases.extend(((node,bytes(4)),(node+0x1c,b'\x01'),(node+0x1d,b'\x01')))
        for address,value in cases:
            before=bytes(m.cpu.mem_read(address,len(value)))
            m.cpu.mem_write(address,value)
            self.assertEqual(self.run_action(m,-4),0)
            self.assertEqual(bytes(m.cpu.mem_read(address,len(value))),value)
            m.cpu.mem_write(address,before)
        self.assertEqual(self.run_action(m,-4),1)
    def test_reused_parents_survive_metadata_change_without_callbacks(self):
        for command,getter in ((actions.ALBUM,0x9f8a4),(actions.ARTIST,0x9f8f0)):
            m=self.vm();history=self.history(m);metadata(m,'Café')
            for atom in (4002,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
            head=m.read(history+4);calls=[]
            get=m.hooks[getter]
            def fail_second_read():
                calls.append('metadata')
                return get() if len(calls)==1 else -1
            m.hook(getter,fail_second_read)
            m.navigation.clear()
            self.assertEqual(m.run(command,0),TRUE)
            self.assertEqual(calls,['metadata','metadata'])
            self.assertEqual(m.read(history+4),head)
            self.assertFalse(any(event[0]=='dispatch' for event in m.navigation))
            self.assertEqual(m.read(m.globals+4*(0x1394-5010)),FALSE)
    def test_reused_browse_preserves_drawing_mode_including_failures(self):
        for command,leaf,getter,view in ((actions.ALBUM,4164,0x9f8a4,0x5fa3),
                                         (actions.ARTIST,4184,0x9f8f0,0x5fa4)):
            for mode in (FALSE,TRUE):
                for outcome in ('success','missing','reread','source'):
                    with self.subTest(command=command,mode=mode,outcome=outcome):
                        m=self.vm();history=self.history(m);metadata(m,'Café')
                        for atom in (4002,4244,actions.SCREEN):
                            m.call(0x1d27e8,APP,atom*4+2)
                        head=m.read(history+4)
                        m.hooks.pop(0x140384)
                        for selector in (0xb3,0xb4,0xb6):
                            ptr,virtual=m.member(3,selector)
                            m.hooks.pop(m.read(0x66fa6c+ptr) if virtual else ptr,None)
                        m.hook(0x19ec64,lambda:RENDERER);m.hook(0x254620,lambda:0)
                        m.write(0x1081ec78,0x10);shown=[]
                        for offset in (0xe4,0xec):
                            m.hook(m.read(0x66fa6c+offset),lambda:shown.append(m.reg(1)) or 0)
                        drawing=m.globals+4*(0x1394-5010)
                        m.write(drawing,mode)
                        reads=[];get=m.hooks[getter]
                        def read_metadata():
                            reads.append(True)
                            if outcome=='missing' or (outcome=='reread' and len(reads)==2):return -1
                            return get()
                        m.hook(getter,read_metadata)
                        if outcome=='source':m.hook(0xb29b0,lambda:-1)
                        query=bytes(m.cpu.mem_read(QUERY,0xd10))
                        playing=bytes(m.cpu.mem_read(PLAYING,0x30))
                        writes=[];callbacks=[]
                        m.cpu.hook_add(UC_HOOK_MEM_WRITE,
                            lambda cpu,access,address,size,value,context:writes.append(value),
                            begin=drawing,end=drawing+3)
                        m.cpu.hook_add(UC_HOOK_CODE,
                            lambda cpu,pc,size,context:callbacks.append(m.reg(0)//4),
                            begin=0x140384,end=0x140384)
                        self.assertEqual(m.run(command,0),TRUE)
                        self.assertEqual(len(reads),1 if outcome=='missing' else 2)
                        self.assertEqual(m.read(drawing),mode)
                        self.assertEqual(m.read(RENDERER+0x10c),0)
                        self.assertEqual(bytes(m.cpu.mem_read(PLAYING,0x30)),playing)
                        if outcome=='success':
                            self.assertEqual(self.history_chain(m,history),[leaf,actions.SCREEN,4244,4002])
                            self.assertEqual(m.read(m.read(history+4)+0x10),head)
                            self.assertEqual(callbacks,[leaf])
                            self.assertEqual(shown,[view] if mode==FALSE else [])
                        else:
                            self.assertEqual(m.read(history+4),head)
                            self.assertEqual(bytes(m.cpu.mem_read(QUERY,0xd10)),query)
                            self.assertEqual(callbacks,[])
                            self.assertEqual(shown,[])
                        # Reused parents never draw: there is no reason to
                        # mutate and restore the global suppression mode.
                        self.assertEqual(writes,[])
    def test_native_browse_draws_only_destination_through_real_history_callbacks(self):
        for command,view in ((actions.ALBUM,0x5fa3),(actions.ARTIST,0x5fa4)):
            m=self.vm();history=self.history(m);metadata(m,'Café')
            # Actual nested activation/cleanup scripts need more than the
            # isolated-method budget. The probe completes in this bounded run.
            m.instruction_limit=1000000
            for atom in (4002,4202,4244,actions.SCREEN):m.call(0x1d27e8,APP,atom*4+2)
            m.hooks.pop(0x140384) # execute the native callback dispatcher
            for selector in (0xb3,0xb4,0xb6):
                ptr,virtual=m.member(3,selector)
                m.hooks.pop(m.read(0x66fa6c+ptr) if virtual else ptr,None)
            # Native render-mode conversion, locking and show/hide gating run;
            # only display lookup, capability and final drawing are supplied.
            m.hook(0x19ec64,lambda:RENDERER);m.hook(0x254620,lambda:0)
            m.write(0x1081ec78,0x10);shown=[]
            for offset in (0xe4,0xec):
                m.hook(m.read(0x66fa6c+offset),lambda:shown.append(m.reg(1)) or 0)
            self.assertEqual(m.run(command,0),TRUE)
            self.assertEqual(shown,[view])
            self.assertEqual(m.read(RENDERER+0x10c),0)
            self.assertEqual(m.read(m.globals+4*(0x1394-5010)),FALSE)
    def widget_menu(self,m,view):
        record=next(r for r in actions.records(self.updates['View'][0x5e15])if word(r,12)==view)
        root=m.construct(record);menu=m.children(m.children(root)[1])[0]
        m.call(0x23cb0c,menu)
        self.assertTrue(m.read(menu+0xa8)) # real row widget was constructed
        return menu
    def test_native_widgets_construct_every_context_and_resolve_actual_captions(self):
        from research_actions import Widgets
        for view,labels in ((0x7100,['Playing Next','Browse Album','Browse Artist','Shuffle','Repeat','Sleep Timer','Add to On-The-Go']),
                            (0x7107,['Playing Next','Browse Album','Browse Artist','Shuffle','Repeat','Sleep Timer','Remove from On-The-Go']),
                            (0x710a,['Browse Album','Browse Artist','Shuffle','Repeat','Sleep Timer'])):
            m=Widgets(self.image);menu=self.widget_menu(m,view)
            self.assertEqual(m.read(menu+0xb8),len(labels))
            for index,label in enumerate(labels):
                pointer=m.call(0x1bf740,m.item(menu,index))
                self.assertNotEqual(pointer,0)
                self.assertEqual(bytes(m.cpu.mem_read(pointer,64)).split(b'\0')[0].decode(),label)
            self.assertEqual(m.debug,[])
    def test_native_stock_cycle_script_reads_real_selected_menu_properties(self):
        from research_actions import VMWidgets,WIDGET_SETTINGS
        m=VMWidgets(self.image);menu=self.widget_menu(m,0x7100)
        m.write(RENDERER+0x28,menu);m.bind(0x1393,3,RENDERER);m.bind(0x13b3,35,WIDGET_SETTINGS)
        calls=[];m.hook(0x156ef4,lambda:calls.append(tuple(m.reg(i)for i in range(4))) or 0)
        for index,key in ((3,0x6057),(4,0x605b)):
            m.write(m.read(menu+0xa8)+0xa4,index)
            self.assertEqual(m.run(4320,0),TRUE)
            self.assertEqual(calls[-1],(WIDGET_SETTINGS,key,0x6000,0x60be))
            self.assertEqual(m.call(0x257260,menu),index)

    def sleep_player(self, rows=None):
        from research_actions import WIDGET_SETTINGS
        from test_disc_native import DiscSeparatorsNative
        m,entries=DiscSeparatorsNative().library(
            rows or [('Alpha',1,2),('Alpha',2,2),('Beta',1,1)],image=self.image)
        owner,player,request=0x10035000,0x10038000,0x10040000
        m.write(0x1081d9cc,PLAYING)
        m.write(owner+0x18,UI)
        m.write(PREFS+4,player)
        m.write(player,PREFS)
        m.write(player+0xc,request)
        m.write(player+0x2768,1)
        m.write(player+0x29a0,60000)
        m.write(player+0x2a4,entries[0])
        m.cpu.mem_write(request+0x2b6,b'\x01')
        m.write(request+0x2a4,60000)
        m.write(UI+0x448,30)
        m.hook(0x1d3050,lambda:{0x5e00:RENDERER,0x6000:WIDGET_SETTINGS,
                                0x6380:UI,0x3280:owner}.get(m.reg(0),0))
        m.hook(0x156ef4,lambda:m.events.append(('setting',m.reg(1),m.reg(2),m.reg(3))))
        m.hook(0x156ec4,lambda:0x6082)
        m.choice=lambda:m.call(m.read(0x66c994),WIDGET_SETTINGS,0x6081,0x6000)
        for addr in (0xa1718,0x91050,0xf4eec,0xa5034,0x10f794,0xec498,0x91054,0x1968c0):
            m.hook(addr,lambda:0)
        m.hook(0x10f7f8,lambda:1)
        m.hook(0x113e10,lambda:1)
        m.position=60000
        m.hook(0x10bee4,lambda:m.write(m.reg(1),m.position) or 0)
        m.tick=lambda:m.call(0xa13c4,QUERY)
        def advance():
            self.assertEqual(m.reg(0),player)
            m.events.append('advance')
            row=m.read(PLAYING+0x14)+1
            if row<len(entries):
                m.write(PLAYING+0x14,row)
                m.write(player+0x2a4,entries[row])
        m.hook(0xac148,advance)
        def expire():
            self.assertEqual(m.reg(0),owner)
            self.assertEqual(m.cpu.mem_read(player+0x29b1,1),b'\0')
            m.events.append('expiry')
        m.hook(0x1d8cd0,expire)
        m.hook(0xad064,lambda:m.events.append(('stop',m.reg(0),m.reg(1))))
        m.timer_events=[]
        m.hook(0x1d32e0,lambda:m.timer_events.append(m.reg(0)))
        m.hook(0x21f37c,lambda:m.timer_events.append((m.reg(1),m.reg(2))))
        # Execute Next, stop, selection and seek reset. Supply the playlist
        # manager's resolved order, request disposal and storage services.
        m.hook(0x196418,lambda:PLAYING)
        m.write(PLAYING,0x10060000)
        m.write(0x10060008,0x10060100)
        m.hook(0x10060100,lambda:1)
        def successor():
            row=m.read(PLAYING+0x14)
            self.assertEqual(m.reg(1),m.read(entries[row]+0x10))
            if m.reg(2)&4:
                m.write(PLAYING+0x14,row+1 if row+1<len(entries) else -1)
            return entries[row+1] if row+1<len(entries) else 0
        def retire():
            self.assertFalse(m.cpu.mem_read(player+0x29b1,1)[0])
            m.write(player+0xc,0)
            m.events.append('stop')
        m.hook(0x1968c0,successor)
        # The packaged handover check can request a disk hold before EOF.
        # Supply the power task, keeping its vote separate from system sleep.
        m.disk_votes=[]
        for addr in (0x94e6c,0x94d80):
            m.hook(addr,lambda addr=addr:m.disk_votes.append((addr,m.reg(0),m.reg(1))))
        m.hook(0x1018d8,retire)
        m.hook(0xac6f4,lambda:self.fail('decoder started at sleep'))
        m.hook(0xbb0f4,lambda:0)
        m.hook(0xb2bc4,lambda:0)
        m.hook(0x9e418,lambda:0)
        for addr in (0xb9c70,0xa1d50,0xa1d78,0xa1d3c,0xad098,0xad6b0,0xfb894,0xb7858,
                     0x9fc70,0xe17a0,0xa6b0c,0xd1ed0,0x2a8a44,0x2a9310,0x2a87e8,0x95fb0,
                     0x10d9f8,0xa7ed0,0x92750):  # disk cache request
            m.hook(addr,lambda:0)
        m.hook(0x24672c,lambda:0x10064000)
        m.hook(0xa8dc4,lambda:0x10065000)
        return m,player,request,entries

    def test_sleep_top_bar_uses_stock_events_and_restores_minute_text(self):
        from research_actions import WIDGET_SETTINGS,OUT
        track,album = (b'Track',b'Album') if getattr(self,'revision',32)>=32 else (b'Trk',b'Alb')
        cases=[(-12,track),(-13,album)]
        if getattr(self,'revision',33)>=33: cases.append((-17,b'Disc'))
        for op,label in cases:
            m,player,_,_=self.sleep_player()
            # Retain the real Settings events including Off before arming.
            m.hooks.pop(0x156ef4)
            m.hook(0x25aa40,lambda:0)
            def text():
                self.assertEqual(m.call(m.read(0x670fb0),UI,0x53747220,0x641d,OUT),1)
                return bytes(m.cpu.mem_read(m.read(OUT),8)).split(b'\0')[0]
            self.assertEqual(self.run_action(m,op),1)
            self.assertIn(0x60000007,m.timer_events)
            self.assertIn((0x53747220,0x641d),m.timer_events)
            self.assertEqual(text(),label)
            m.timer_events.clear()
            m.write(player+0x2a4,0)
            m.position=1
            m.tick()
            self.assertIn(0x60000008,m.timer_events)
            m.call(m.read(0x66c98c),WIDGET_SETTINGS,0x6081,0x6000,0x6084)
            m.write(UI+0x458,30)
            self.assertEqual(text(),b'30')

    def test_sleep_cues_successor_at_start_or_clears_exhausted_queue(self):
        cases=[(0,-12),(1,-13),(2,-12),(2,-13)]
        if getattr(self,'revision',33)>=33: cases.extend(((0,-17),(2,-17)))
        for row,op in cases:
            with self.subTest(row=row,op=op):
                m,player,_,entries=self.sleep_player()
                m.write(player+0x2a4,entries[row])
                m.write(player+0x2778,60000)
                m.write(PLAYING+0x14,row)
                self.assertEqual(self.run_action(m,op),1)
                m.events.clear()
                m.tick()
                self.assertEqual(m.read(player+0x2a4),entries[row+1] if row<2 else 0)
                self.assertEqual(m.read(player+0x2778),0)
                self.assertEqual(m.read(player+0x2768),0)
                self.assertEqual(m.events,['stop','expiry'])
                self.assertIn(0x60000008,m.timer_events)

    def test_sleep_rows_resolve_native_labels_and_setting_values(self):
        from research_actions import Widgets
        # Give the Settings list the new picker rows without any of
        # the clock-specific providers needed for Apple's minute labels.
        at,size=resources(self.image)['Menu'][0xffffff04]
        rows=actions.records(self.image[at:at+size])
        labels=[(0x7118,b'End of Track'),(0x7119,b'End of Album')]
        if getattr(self,'revision',33)>=33: labels.insert(1,(0x711a,b'End of Disc'))
        self.assertEqual(len(rows),6+len(labels))
        copy=bytearray(self.image)
        extend_resources(copy,{'Menu':{0x7102:struct.pack('<I',len(labels))+b''.join(rows[6:])}})
        m=Widgets(bytes(copy))
        menu=self.widget_menu(m,0x7100)
        self.assertEqual(m.read(menu+0xb8),len(labels))
        m.write(RENDERER+0x28,menu)
        ptr,virtual=ScriptVM(self.image).member(3,0xc4)
        for i,(key,label) in enumerate(labels):
            m.write(m.read(menu+0xa8)+0xa4,i)
            address=m.call(0x1bf740,m.item(menu,i))
            self.assertEqual(bytes(m.cpu.mem_read(address,len(label)+1)),label+b'\0')
            self.assertEqual(m.call(m.read(0x66fa6c+ptr) if virtual else ptr,RENDERER,5),key)

    def test_sleep_scripts_return_from_picker_only_when_armed(self):
        scripts=[(5105,0x7118),(5106,0x7119)]
        if getattr(self,'revision',33)>=33: scripts.append((5118,0x711a))
        for script,key in scripts:
            m,player,_,_=self.sleep_player()
            m.write(APP,0x66fe10)
            m.bind(0x1392,2,APP)
            m.bind(0x1393,3,RENDERER)
            m.bind(0x13a4,33,UI)
            history=self.history(m)
            for atom in (4002,4328):m.call(0x1d27e8,APP,atom*4+2)
            m.write(player+0x2768,0)
            self.assertEqual(m.run(script,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[4328,4002])
            self.assertEqual(m.read(UI+0x448),30)
            m.write(player+0x2768,2)
            self.assertEqual(m.run(script,0),TRUE)
            self.assertEqual(self.history_chain(m,history),[4002])
            self.assertEqual(m.choice(),key)

    def test_sleep_native_expiry_never_stops_replacement_player_request(self):
        m,player,request,_=self.sleep_player()
        m.hooks.pop(0x1d8cd0)
        service=0x10050000
        m.write(service,service+0x100)
        m.write(service+0x19c,0x10051000)
        m.hook(0x10051000,lambda:0)
        for addr in (0x1c1f5c,0x19a51c,0x12e520,0x15423c):m.hook(addr,lambda:service)
        m.hook(0x197e70,lambda:1)
        m.hook(0x12d890,lambda:0)
        def power():
            m.events.append('power')
            m.write(player+0xc,request+0x400)
            m.cpu.mem_write(request+0x400+0x2b6,b'\x01')
        m.hook(0x1d9308,power)
        self.assertEqual(self.run_action(m,-12),1)
        m.events.clear()
        m.tick()
        self.assertEqual(m.events,['stop','power'])
        self.assertEqual(m.read(player+0xc),request+0x400)

    def test_sleep_track_waits_for_real_end_and_expires_once(self):
        m,player,request,_=self.sleep_player()
        self.assertEqual(self.run_action(m,-12),1)
        self.assertEqual(m.choice(),0x7118)
        self.assertEqual(m.read(UI+0x448),65535)
        self.assertEqual(m.events,[('setting',0x6081,0x6000,0x6082)])
        m.events.clear()
        m.cpu.mem_write(request+0x2b8,b'\x01')
        m.cpu.mem_write(PREFS+0x7e0,b'\x01')
        m.position=59800
        m.tick()
        self.assertEqual(m.events,[])
        m.position=60000
        m.tick()
        self.assertEqual(m.events,['stop','expiry'])
        self.assertEqual(m.choice(),0x6082)

    def test_disc_ending_follows_same_disc_before_number_or_album_change(self):
        if getattr(self,'revision',33)<33: self.skipTest('r33 disc ending')
        for rows in ([('Alpha',10,11),('Alpha',10,11),('Alpha',11,11)],
                     [('Alpha',0,0),('Alpha',1,1),('Beta',1,1)]):
            with self.subTest(rows=rows):
                m,player,_,entries=self.sleep_player(rows)
                self.assertEqual(self.run_action(m,-17),1)
                m.events.clear()
                m.tick()
                self.assertEqual(m.choice(),0x711a)
                self.assertEqual(m.events,['advance'])
                m.position=59800
                m.tick()
                self.assertEqual(m.events,['advance'])
                m.position=60000
                m.tick()
                self.assertEqual(m.events,['advance','stop','expiry'])
                self.assertEqual(m.read(player+0x2a4),entries[2])
                self.assertEqual(m.read(player+0x2778),0)
                self.assertEqual(m.choice(),0x6082)

    def test_disc_ending_rejects_shuffle_and_cancels_on_skip(self):
        if getattr(self,'revision',33)<33: self.skipTest('r33 disc ending')
        m,player,_,entries=self.sleep_player()
        m.write(QUEUE+0xec,1)
        self.assertEqual(self.run_action(m,-17),0)
        self.assertEqual(m.read(UI+0x448),30)
        m.write(QUEUE+0xec,0)
        self.assertEqual(self.run_action(m,-17),1)
        m.write(PLAYING+0x14,1)
        m.write(player+0x2a4,entries[1])
        self.assertEqual(m.choice(),0x6082)

    def test_sleep_album_continues_across_discs_and_stops_at_album_change(self):
        m,player,_,_=self.sleep_player()
        self.assertEqual(self.run_action(m,-13),1)
        m.events.clear()
        m.tick()
        self.assertEqual(m.choice(),0x7119)
        self.assertEqual(m.events,['advance'])
        m.hook(0x113e10,lambda:0)
        m.tick()
        self.assertEqual(m.events,['advance','stop','expiry'])

    def test_sleep_distinguishes_artist_and_compilation_without_polling_metadata(self):
        for compilation in (False,True):
            m,player,_,entries=self.sleep_player()
            for i,entry in enumerate(entries[:2]):
                track=m.read(entry+0x20)
                m.write(track+0x2c,i)
                if compilation:m.cpu.mem_write(track+0x15,b'\x02')
            self.assertEqual(self.run_action(m,-13),1)
            m.events.clear()
            m.position=10000
            for addr in (0x9efe0,0x9eff8):m.hook(addr,lambda:self.fail('poll read metadata'))
            m.tick()
            self.assertEqual(m.events,[])
            m.position=60000
            if compilation:
                # At a natural transition the new neighbor may be resolved.
                m.write(m.read(entries[2]+0x20)+0x34,0)
                m.tick()
                self.assertEqual(m.events,['advance'])
            else:
                m.tick()
                self.assertEqual(m.events,['stop','expiry'])

    def test_sleep_cancel_skip_reorder_and_unavailable(self):
        from research_actions import WIDGET_SETTINGS
        for reason in ('skip','reorder','setting','off','missing'):
            with self.subTest(reason=reason):
                m,player,_,entries=self.sleep_player()
                if reason=='missing':
                    m.write(QUEUE+0xec,1)
                    self.assertEqual(self.run_action(m,-13),0)
                    m.write(player+0x2768,0)
                    self.assertEqual(self.run_action(m,-12),0)
                    self.assertEqual(m.read(UI+0x448),30)
                    self.assertEqual(m.events,[])
                    continue
                self.assertEqual(self.run_action(m,-13),1)
                if reason=='skip':
                    m.write(PLAYING+0x14,1)
                    m.write(player+0x2a4,entries[1])
                elif reason=='reorder':
                    m.write(ORDER+0x14,entries[2],entries[1])
                else:
                    value=0x6082 if reason=='off' else 0x6084
                    m.call(m.read(0x66c98c),WIDGET_SETTINGS,0x6081,0x6000,value)
                    self.assertEqual(m.events[-1],('setting',0x6081,0x6000,value))
                m.events.clear()
                m.tick()
                self.assertEqual(m.events,['advance'])
                self.assertEqual(m.choice(),0x6082)

    def test_native_sleep_picker_uses_sleep_setting_from_selected_action_row(self):
        from research_actions import VMWidgets,WIDGET_SETTINGS
        for view in (0x7100,0x7107,0x710a):
            m=VMWidgets(self.image);menu=self.widget_menu(m,view)
            m.write(APP,0x66fe10)
            history=self.history(m)
            self.selector_hook(m,2,0x70,lambda:0) # picker model publication
            # Restore the real selected-row property/group getters. Other
            # renderer calls are supplied while the stock picker scripts run.
            for selector in (0xc4,0xc5):
                ptr,virtual=m.member(3,selector)
                m.hooks.pop(m.read(0x66fa6c+ptr) if virtual else ptr,None)
            m.write(RENDERER+0x28,menu);m.bind(0x1393,3,RENDERER)
            m.bind(0x1392,2,APP);m.bind(0x13b3,35,WIDGET_SETTINGS)
            m.write(m.read(menu+0xa8)+0xa4,4 if view==0x710a else 5)
            calls=[]
            m.hook(0x156ec4,lambda:calls.append((m.reg(1),m.reg(2))) or 0)
            self.assertEqual(m.run(4326,0),TRUE)
            self.assertEqual(calls,[(0x6081,0x6000)])
            self.assertEqual(self.history_chain(m,history),[4328])
            # Native duration selection must use the same captured setting.
            self.selector_hook(m,3,0xc4,lambda:30)
            writes=[];m.hook(0x156ef4,lambda:writes.append(tuple(m.reg(i)for i in (1,2,3))) or 0)
            self.assertEqual(m.run(4330,0),TRUE)
            self.assertEqual(writes,[(0x6081,0x6000,30)])

    def test_native_settings_widget_resolves_alarm_backlight_caption(self):
        from alarm_settings import resource_updates
        from research_actions import Widgets
        image=self.image
        if 0x7140 not in resources(image)['Str ']:
            working=bytearray(image);extend_resources(working,resource_updates(image));image=bytes(working)
        # Isolate the added record: unrelated stock Settings rows require other
        # device controllers and capability state absent from this fixture.
        at,size=resources(image)['Menu'][0x6016]
        added=[r for r in actions.records(image[at:at+size]) if word(r,24)==0x7140]
        self.assertEqual(len(added),1)
        working=bytearray(image)
        extend_resources(working,{'Menu':{0x6016:struct.pack('<I',1)+added[0]}})
        image=bytes(working)
        m=Widgets(image)
        at,size=resources(image)['View'][0x5e15]
        record=next(r for r in actions.records(image[at:at+size])if word(r,12)==0x6017)
        root=m.construct(record);menu=m.children(m.children(root)[1])[0];m.call(0x23cb0c,menu)
        matches=[]
        for index in range(m.read(menu+0xb8)):
            item=m.item(menu,index)
            if struct.unpack('<h',m.cpu.mem_read(m.read(item+0x10)+0x14,2))[0]==0x7140:
                pointer=m.call(0x1bf740,item)
                matches.append(bytes(m.cpu.mem_read(pointer,32)).split(b'\0')[0])
        self.assertEqual(matches,[b'Alarm Backlight'])

if __name__=='__main__':unittest.main(verbosity=2)

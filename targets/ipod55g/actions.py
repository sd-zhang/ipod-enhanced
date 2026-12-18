"""OEM+ Now Playing actions resources, scripts and checked native bindings."""
import struct
from image import resources,script_functions,word
from scripts import make_record

OPEN,SCREEN,ALBUM,ARTIST,PARENTS,ADD,REMOVE,OTG_RESULT=range(5093,5101)
VIEW,LIST,MENU=0x7100,0x7101,0x7102
REMOVE_VIEW,REMOVE_LIST,REMOVE_MENU=0x7107,0x7108,0x7109
EMPTY_VIEW,EMPTY_LIST,EMPTY_MENU=0x710a,0x710b,0x710c
QUEUE_OPEN,QUEUE_SCREEN,QUEUE_JUMP,QUEUE_HOME=range(5101,5105)
QUEUE_VIEW,QUEUE_LIST,QUEUE_ROWS,QUEUE_TITLE=range(0x7110,0x7114)
RECENT_OPEN, RECENT_SCREEN, RECENT_SELECT, RECENT_HOLD, RECENT_PLAY = 5107,5108,5109,5110,5117
RECENT, RECENT_LIST, RECENT_ROWS, RECENT_TITLE = range(0x7130,0x7134)


def op(code,n):return bytes([code])+struct.pack('>H',n)
def integer(n):return op(0x58,abs(n))+(b'\x22' if n<0 else b'')
def symbol(n):return op(0x3b,n)
def call(command,*args,owner=None,keep=False):
    target=symbol(command) if owner is None else symbol(owner)+op(0x35,command)
    return target+b'\x39'+b''.join(args)+op(0x3a,len(args))+(b'' if keep else b'\x02')
def method(selector,*args,owner=0x1392,keep=False):return call(selector,*args,owner=owner,keep=keep)
def records(blob):
    pos=4;rows=[]
    for _ in range(word(blob,0)):
        n=word(blob,pos)+4;rows.append(blob[pos:pos+n]);pos+=n
    if pos!=len(blob):raise ValueError('resource record bounds')
    return rows

def changes(image):
    groups=resources(image)
    def resource(tag,key):
        at,size=groups[tag][key];return image[at:at+size]
    def title(key):return call(4020,integer(0x80),integer(key))
    finish=b'\x43\x05'
    # Normalize transient Now Playing panels before native history captures keys.
    opening=(call(4252,b'\x42')+title(VIEW)+method(0x88,symbol(SCREEN))
             +method(0x7c,integer(3),integer(0x6f),symbol(4008))+finish)
    screen=(call(4012)+call(4073)+method(0x9d,integer(0x5fba),owner=0x1393)
            +call(3981,method(0x111,integer(-5),owner=0x13a4,keep=True))+finish)
    parents=(call(3969)+call(4246)+title(VIEW)+method(0x88,symbol(SCREEN))+finish)
    def browse(selector,heading,destination):
        show=title(heading)+destination
        # Global 0x1394=true means suppress drawing (native mode 8), not
        # animate. Rebuild safe history without displaying its parent screens.
        normalize=call(3986,symbol(PARENTS),b'\x43')
        # Exact safe parents need neither lifecycle work nor draw suppression.
        # Native branch-on-true 0x08 skips the whole normalization wrapper.
        prepare=(method(0x111,integer(-4),owner=0x13a4,keep=True)
                 +op(0x08,3+len(normalize))+normalize)
        body=(prepare
              +method(selector,integer(-3),owner=0x13a4,keep=True)
              +op(0x07,3+len(show))+show)
        return (method(selector,integer(-2),owner=0x13a4,keep=True)
                +op(0x07,3+len(body))+body+finish)
    focus=method(0xbc,method(0x111,integer(-8),owner=0x13a4,keep=True),owner=0x1393)
    scripts={
        OPEN:make_record(OPEN,opening,parameters=1),
        SCREEN:make_record(SCREEN,screen,parameters=1),
        ALBUM:make_record(ALBUM,browse(0x111,0x7105,call(4162,b'\x42')+focus),parameters=1),
        # Stock 4180 skips Albums for a one-album artist. Keep this shortcut's
        # explicit Albums destination while using its native model and screen.
        ARTIST:make_record(ARTIST,browse(0x10f,0x7106,
            method(0x127,owner=0x13a4)+method(0x7e,integer(3),integer(0x10))
            +method(0x88,symbol(4184))+method(0x8c,symbol(4073))),parameters=1),
        PARENTS:make_record(PARENTS,parents),
    }
    # Feedback remains in the actions menu and refreshes the contextual label.
    for atom,operation in ((ADD,-6),(REMOVE,-7)):
        body=method(0x111,integer(operation),owner=0x13a4,keep=True)
        flash=method(0xcc,integer(5),owner=0x1393)
        scripts[atom]=make_record(atom,body+op(0x07,3+len(flash))+flash+finish,parameters=1)
    original=script_functions(image)
    def queue_op(code):return method(0x111,integer(code),owner=0x13a4,keep=True)
    enter=title(QUEUE_VIEW)+method(0x88,symbol(QUEUE_SCREEN))
    scripts[QUEUE_OPEN]=make_record(QUEUE_OPEN,queue_op(-9)+op(7,3+len(enter))+enter+finish,parameters=1)
    scripts[QUEUE_HOME]=make_record(QUEUE_HOME,queue_op(-9)+op(7,3+len(enter+finish))
                                   +enter+finish+call(4157)+finish,parameters=1)
    queue=(call(4012)+call(4073)+method(0x9d,integer(0x5fba),owner=0x1393)
           +method(0x7c,integer(3),integer(0x6f),symbol(QUEUE_JUMP))
           +call(3981,integer(QUEUE_VIEW))+method(0xbc,queue_op(-10),owner=0x1393))
    scripts[QUEUE_SCREEN]=make_record(QUEUE_SCREEN,queue+finish,parameters=1)
    play=call(4246)
    scripts[QUEUE_JUMP]=make_record(QUEUE_JUMP,queue_op(-11)+op(7,3+len(play))+play+finish,parameters=1)
    # Keep the two stock long-Menu vetoes. Insert the Home case before
    # the ordinary return-to-Home path, reusing the native Backlight row.
    hold=original[3970]
    at=hold.index(method(0x92,symbol(4565),keep=True))
    toggle=call(4215)+finish
    home=method(0x8a,keep=True)+symbol(4002)+b'\x12'+op(7,3+len(toggle))+toggle
    scripts[3970]=make_record(3970,hold[10:at]+home+hold[at:-2],parameters=1)
    for atom,prefix in ((4244,method(0x7c,integer(2),integer(0x6f),symbol(OPEN))),
                        (4239,method(0x7d,integer(2),integer(0x6f)))):
        record=original[atom];argc,locals=struct.unpack_from('<2H',record,2)
        size=struct.unpack_from('<H',record,8)[0]
        scripts[atom]=make_record(atom,prefix+record[10:10+size],parameters=argc,locals=locals)
    updates={'View':{},'Menu':{},'Str ':{}}
    def clone(view,list_id,menu,rows):
        parts=[bytearray(r) for r in records(resource('View',0x6017))]
        # Scroll container and its child resource both point to the cloned list.
        struct.pack_into('<I',parts[0],0x64,list_id)
        struct.pack_into('<I',parts[1],0x0c,list_id)
        struct.pack_into('<I',parts[1],0x14,list_id)
        parent=struct.pack('<I',len(parts))+b''.join(parts)
        child=bytearray(resource('View',0xfffffe85))
        struct.pack_into('<I',child,16,menu)
        updates['View'][view]=bytes(parent);updates['View'][list_id]=bytes(child)
        # Native list construction resolves its row widget from View(Menu ID).
        updates['View'][menu]=resource('View',0x6016)
        updates['Menu'][menu]=struct.pack('<I',len(rows))+b''.join(rows)
    action=records(resource('Menu',0x5f78))[0]
    def row(command,label):
        r=bytearray(action)
        for at,value in ((4,0x20),(12,command*4+2),(20,label),(24,label),(32,label)):
            struct.pack_into('<I',r,at,value)
        return bytes(r)
    settings=records(resource('Menu',0x6016));rows=[row(ALBUM,0x7103),row(ARTIST,0x7104)]
    for index in (2,3):
        r=bytearray(settings[index]);struct.pack_into('<I',r,4,0x22);struct.pack_into('<H',r,22,0);rows.append(bytes(r))
    # The picker reads its setting and group from the selected row. Preserve
    # the native Sleep Timer pair 0x6081/0x6000 and its duration-choice metadata.
    sleep=bytearray(next(r for r in records(resource('Menu',0x6181)) if word(r,12)==4326*4+2))
    struct.pack_into('<I',sleep,4,0x22);struct.pack_into('<H',sleep,26,0)
    rows.append(bytes(sleep))
    # Clock and Now Playing share this picker. Only the ending rows
    # bypass the stock duration setter and its conversion to minutes.
    choices=records(resource('Menu',0xffffff04))
    if len(choices)!=6 or any(word(r,12)!=4333*4+2 for r in choices):
        raise ValueError('unexpected Sleep Timer choices')
    close=call(3973,b'\x54\x00\x00')+finish
    for key,atom,operation,label in ((0x7118,5105,-12,'End of Track'),
                                     (0x711a,5118,-17,'End of Disc'),
                                     (0x7119,5106,-13,'End of Album')):
        choice=bytearray(choices[0])
        for at,value in ((4,0x22),(12,atom*4+2),(24,key),(28,0x60000000|key),(32,key)):
            struct.pack_into('<I',choice,at,value)
        choices.append(bytes(choice))
        updates['Str '][key]=label.encode()+b'\0'
        code=queue_op(operation)+op(7,3+len(close))+close+method(0xcc,integer(5),owner=0x1393)+finish
        scripts[atom]=make_record(atom,code,parameters=1)
    updates['Menu'][0xffffff04]=struct.pack('<I',len(choices))+b''.join(choices)
    playing_next=row(QUEUE_OPEN,QUEUE_VIEW)
    clone(VIEW,LIST,MENU,[playing_next]+rows+[row(ADD,0x710d)])
    clone(REMOVE_VIEW,REMOVE_LIST,REMOVE_MENU,[playing_next]+rows+[row(REMOVE,0x710e)])
    clone(EMPTY_VIEW,EMPTY_LIST,EMPTY_MENU,rows)
    root_rows=records(resource('View',0x5e15))
    template=next(r for r in root_rows if word(r,12)==0x6017)
    for view in (VIEW,REMOVE_VIEW,EMPTY_VIEW):
        r=bytearray(template);struct.pack_into('<I',r,12,view);root_rows.append(bytes(r))
    # A separate list model keeps selection and playback order independent
    # of Songs, including any filtering and disc rows under Now Playing.
    def retarget(blob,at,key):
        data=bytearray(blob)
        struct.pack_into('<I',data,at,key)
        return bytes(data)
    root_rows.append(retarget(next(r for r in root_rows if word(r,12)==0x5fa3),12,QUEUE_VIEW))
    parent=retarget(resource('View',0x5fa3),4+0x64,QUEUE_LIST)
    parent=retarget(parent,4+0x6c+12,QUEUE_LIST)
    updates['View'][QUEUE_VIEW]=retarget(parent,4+0x6c+20,QUEUE_LIST)
    updates['View'][QUEUE_LIST]=retarget(resource('View',0xfffffec3),16,QUEUE_ROWS)
    templates=records(resource('View',0x6381))
    for index,child in enumerate((0xfffffec2,0xfffffec1)):
        child_id=QUEUE_TITLE+1+index
        templates[index]=retarget(templates[index],12,child_id)
        icon,_,label=records(resource('View',child))
        updates['View'][child_id]=(struct.pack('<I',2)+retarget(icon,12,0x7116)
                                   +retarget(label,12,QUEUE_TITLE))
    updates['View'][QUEUE_ROWS]=struct.pack('<I',2)+b''.join(templates)
    updates['Str '][QUEUE_VIEW]=b'Playing Next\0'
    # A separate history node and retained list keep the two highlight
    # positions independent. Use Albums' own Music source and leave policy.
    entry=original[4181][10:-2].replace(symbol(4184),symbol(RECENT_SCREEN))
    # Build before the history push. On Menu, the selected album filter
    # can still be active while the original album index remains valid.
    prefix=method(0x108,owner=0x13a4)+queue_op(-14)+b'\x02'
    scripts[RECENT_OPEN]=make_record(RECENT_OPEN,prefix+title(RECENT)+entry)
    screen=original[4184][10:-2].replace(integer(0x5fa4),integer(RECENT))
    for src,dst in ((4185,RECENT_SELECT),(4186,RECENT_HOLD),(4187,RECENT_PLAY)):
        screen=screen.replace(symbol(src),symbol(dst))
        raw=original[src]
        code=raw[10:-2].rstrip(b'\0')
        get=method(0xc7,owner=0x1393,keep=True)
        before,after=code.split(get)
        # Keep Apple's original selection, Play and On-The-Go operations.
        # Flash the *visible* row on hold. The guard around Play/Hold
        # spans the entire remaining body except the final true return.
        if src==4186:
            flash=method(0xcc,op(0x56,0),owner=0x1393)
            if flash not in after:raise ValueError('changed album flash')
            # The flash is guarded by the two nested success tests.
            for n in (0x38,0x21,0x11):
                after=after.replace(op(7,n),op(7,n+len(get)-3))
            after=after.replace(flash,method(0xcc,get,owner=0x1393))
        if before:
            loc=before.index(b'\x07')
            if code[loc:loc+3]!=op(7,len(code)-2-loc):raise ValueError('changed album guard')
            before=before[:loc]+op(7,len(before)+len(queue_op(-15))+len(after)-2-loc)+before[loc+3:]
        scripts[dst]=make_record(dst,before+queue_op(-15)+after,parameters=1,
                                 locals=struct.unpack_from('<H',raw,4)[0])
    screen=screen.rstrip(b'\0')
    if not screen.endswith(call(3981,integer(RECENT))+finish):
        raise ValueError('changed Albums activation')
    scripts[RECENT_SCREEN]=make_record(RECENT_SCREEN,screen[:-2]+queue_op(-16)+b'\x02'+finish)
    root_rows.append(retarget(next(r for r in root_rows if word(r,12)==0x5fa4),12,RECENT))
    parent=retarget(resource('View',0x5fa4),4+0x64,RECENT_LIST)
    parent=retarget(parent,4+0x6c+12,RECENT_LIST)
    updates['View'][RECENT]=retarget(parent,4+0x6c+20,RECENT_LIST)
    listing=retarget(resource('View',0xfffffec0),16,RECENT_ROWS)
    updates['View'][RECENT_LIST]=retarget(listing,4+0x6c,RECENT_TITLE)
    templates=records(resource('View',0x6382))
    for i,child in enumerate((0xfffffebf,0xfffffebe)):
        templates[i]=retarget(templates[i],12,RECENT_TITLE+1+i)
        updates['View'][RECENT_TITLE+1+i]=retarget(resource('View',child),16,RECENT_TITLE)
    updates['View'][RECENT_ROWS]=struct.pack('<I',2)+b''.join(templates)
    updates['Str '][RECENT]=b'Recently Added\0'
    music=records(resource('Menu',0x5f78))
    # Use the plain Search submenu template. Playlists carries a Play selector.
    first=retarget(music[-1],12,RECENT_OPEN*4+2)
    first=retarget(retarget(first,24,RECENT),32,RECENT)
    updates['Menu'][0x5f78]=struct.pack('<I',len(music)+1)+first+b''.join(music)
    updates['View'][0x5e15]=struct.pack('<I',len(root_rows))+b''.join(root_rows)
    for key,text in ((VIEW,'Now Playing'),(0x7103,'Browse Album'),(0x7104,'Browse Artist'),
                     (0x7105,'Album Songs'),(0x7106,'Artist Albums'),
                     (0x710d,'Add to On-The-Go'),(0x710e,'Remove from On-The-Go')):
        updates['Str '][key]=text.encode()+b'\0'
    for tag,rows in updates.items():
        for key in rows:
            if key in groups[tag] and (tag,key) not in (('View',0x5e15),('Menu',0xffffff04),('Menu',0x5f78)):
                raise ValueError('actions resource ID collision')
    return updates,scripts


def patch(image,symbols):
    from pomodoro_patch import branch
    for at,expected,name in ((0x4fcd68,0x1e969c,'actions_artist'),(0x4fcd78,0x1e8e04,'actions_album'),
                             (0x66c994,0x156ec4,'sleep_choice'),(0x66c98c,0x156ef4,'sleep_setting'),
                             (0x670fa8,0x21f37c,'actions_notify'),
                             (0x670fb0,0x1e804c,'actions_property'),(0x670fc8,0x1ec614,'actions_row')):
        if word(image,at)!=expected:raise ValueError('unexpected native actions binding')
        struct.pack_into('<I',image,at,symbols[name])
    for at,expected,name in ((0xd1ad8,0xebff699a,'sleep_at_position'),
                             (0xd1b18,0x0aff698a,'sleep_at_end'),
                             (0xa13d8,0x1b000002,'sleep_tick')):
        if word(image,at)!=expected:raise ValueError('unexpected player transition')
        value=(expected&0xff000000)|(branch(at,symbols[name])&0xffffff)
        struct.pack_into('<I',image,at,value)

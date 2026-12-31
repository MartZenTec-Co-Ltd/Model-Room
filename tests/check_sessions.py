"""No network, model accounts or real chat database."""
import json,os,sys,tempfile,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_core import RoomStore
from model_room import RoomWindow
from room_sessions import Sessions,short_title
from room_preferences import save_preferences
from room_locale import LANGUAGES

assert short_title('你好，谢谢')==''
assert short_title('请帮我写一份季度数据分析报告，提供摘要。')=='季度数据分析报告'
assert short_title('Please write a product launch plan')=='product launch plan'
assert short_title('帮我检查一下登录页交互设计')=='检查登录页交互设计'
assert short_title('文档制作\n\nPRIVATE DATA')=='文档制作'
assert '1234567' not in short_title('请帮我整理电话 12345678912')
assert short_title('API_KEY: supersecret')==''
assert short_title('次の文章を翻訳してください')
assert short_title('연구 보고서 작성')

with tempfile.TemporaryDirectory() as d:
    folder=Path(d)
    os.environ['MODELROOM_DATA_DIR']=d
    store=RoomStore(folder)
    store.rooms()
    named=store.add_room('保留原名')
    save_preferences(store,{'auto_detect_agents':False,'language':'zh-Hans'})
    root=tk.Tk()
    root.attributes('-alpha',0)
    errors=[]
    root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        root.geometry('1050x740')
        root.update()
        app.shell.home.entry.insert('end','draft A')
        app.shell.show('chat')
        app.append_message('','系统','这条消息不应成为标题')
        app.append_message('','你','你好')
        assert app.sessions.pending('')
        app.append_message('','你','帮我写一份新闻稿')
        assert app.current_room.name=='新闻稿'
        assert app.sessions.shared_name(app.current_room)=='Model Room'
        app.append_message('','你','不要改标题')
        assert app.current_room.name=='新闻稿'
        app.shell.nav['home'].invoke()
        root.update()
        second=app.current_room.id
        assert second and not app.shell.home.content()
        app.shell.home.entry.insert('end','draft B')
        app.shell.switch('flow')
        panel=app.shell.flow_panel
        panel.draft('帮我写一份新闻稿')
        panel.rows[0][-1].insert(0,'role draft')
        log=folder/'agent-tasks'/('a'*32+'.jsonl')
        log.parent.mkdir(exist_ok=True)
        log.write_text(json.dumps({'text':'result B'}),encoding='utf8')
        app.session_started('flow','帮我写一份新闻稿',log)
        assert app.current_room.name=='新闻稿 · 2'
        app.shell.switches['agent'].invoke()
        app.agent_window.task.insert('1.0','draft B agent')
        app.agent_window.tool_flags['desktop_action'].set(True)
        app.shell.switches['flow'].invoke()
        app.new_room()
        app.shell.switch('agent')
        assert not app.agent_window.task.get('1.0','end-1c')
        assert not app.agent_window.tool_flags['desktop_action'].get()
        app.shell.switch('flow')
        assert not app.shell.flow_panel.goal.get('1.0','end-1c')
        app.query.set('新闻稿')
        assert len(app.visible_rooms)==2 and app.visible_rooms[0].id==second
        app.room_list.selection_set('0')
        app.pick_room()
        root.update()
        assert app.current_room.id==second and app.shell.active=='flow'
        assert app.shell.flow_panel.rows[0][-1].get()=='role draft'
        assert 'result B' in app.shell.flow_panel.log.get('1.0','end')
        app.shell.switches['agent'].invoke()
        assert app.agent_window.task.get('1.0','end-1c')=='draft B agent'
        assert not app.agent_window.tool_flags['desktop_action'].get()
        app.query.set('')
        app.activate_room(next(r for r in app.rooms if not r.id))
        app.shell.show('home')
        assert app.shell.home.content()=='draft A'
        app.new_room()
        manual=app.current_room.id
        with patch('model_room.simpledialog.askstring',return_value='个人存档'): app.rename_room()
        app.session_started('agent','帮我写一份新闻稿',log)
        assert app.current_room.name=='个人存档'
        assert app.sessions.shared_name(app.current_room)=='个人存档'
        app.activate_room(named)
        app.append_message(named.id,'你','这个标题不能更改')
        assert app.current_room.name=='保留原名'
        for lang in LANGUAGES:
            app.apply_preferences({**app.preferences,'language':lang})
            app.shell.switch('chat')
            root.update()
            for w in [*app.shell.switches.values(),app.group_label,app.rename_button,app.shell.api_button]:
                assert w.winfo_ismapped() and w.winfo_width()>=w.winfo_reqwidth(),(lang,w,w.winfo_width(),w.winfo_reqwidth())
        assert not errors,errors
    finally: app.close()
    store=RoomStore(folder)
    state=Sessions(store)
    assert state.mode(second)=='flow' and state.mode(manual)=='agent'
    assert 'result B' in state.transcript(second,'flow')
    assert not state.pending(manual)
    store.close()
print('PASS: titles, ordering, persistence, draft isolation, integrated switching, five languages')

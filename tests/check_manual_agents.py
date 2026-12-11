import json,os,sys,tempfile,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_custom_agent import CustomAgentClient,configuration
from room_providers import Profile,ask_profile,load_profiles
from room_core import RoomStore,ReplyError
from room_preferences import save_preferences
from model_room import RoomWindow
from room_locale import LANGUAGES
from unittest.mock import patch

with tempfile.TemporaryDirectory() as temporary:
    directory=Path(temporary); os.environ['MODELROOM_DATA_DIR']=str(directory)
    bridge=directory/'fixture.py'
    bridge.write_text("import json,sys\ntext=sys.stdin.read()\nprint(json.dumps({'reply':{'text':'ECHO '+text}}))\n",encoding='utf-8')
    cfg=json.dumps({'args':['-B',str(bridge)],'input':'stdin','output':'json','field':'reply.text','timeout':10})
    profile=Profile('testagent','TestAgent',sys.executable,'configured',transport='custom-cli',cli_config=cfg)
    client=CustomAgentClient()
    try:
        r=ask_profile(profile,'human message','peer reply',personality='review carefully',custom_client=client)
        assert all(s in r.body for s in ('human message','peer reply','review carefully'))
        argument=directory/'argument.py'; argument.write_text('import sys\nprint(sys.argv[1])\n')
        p=Profile('arg','Arg',sys.executable,'model-id',transport='custom-cli',cli_config=json.dumps({'args':['-B',str(argument),'{prompt} {model}'],'input':'argument'}))
        assert 'model-id' in ask_profile(p,'hello','',custom_client=client).body
        try: configuration('{"args":"shell text"}'); raise AssertionError('Bad config accepted')
        except ReplyError: pass
    finally: client.close()
    store=RoomStore(directory); save_preferences(store,{'auto_detect_agents':False})
    root=tk.Tk(); root.attributes('-alpha',0); errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        app.open_settings('connections'); owner=app.settings_window.connection
        for lang in LANGUAGES:
            app.apply_preferences({**app.preferences,'language':lang})
            app.open_settings('connections'); owner=app.settings_window.connection
            dialog=owner.manual_agent(); root.update()
            if lang=='zh-Hans':
                fields=dialog.agent_fields; fields['kind'].set('自定义 CLI'); fields['name'].set('Manual Agent'); fields['path'].set(sys.executable)
                fields['output'].set('json'); fields['field'].set('reply.text')
                dialog.agent_arguments.delete('1.0','end'); dialog.agent_arguments.insert('1.0',json.dumps(['-B',str(bridge)]))
                dialog.save_agent(); root.update()
                saved=next(p for p in app.profiles if p.name=='Manual Agent')
                assert saved.transport=='custom-cli' and saved.cli_config
                assert owner.snapshot()[0].cli_config==saved.cli_config
                assert any(p.id==saved.id for p in load_profiles(store))
                edit=owner.manual_agent(); assert edit.agent_fields['name'].get()=='Manual Agent'; edit.destroy()
            else: dialog.destroy()
            # Known adapters must work manually even with an empty discovery roster.
            owner.agent_results=[]
            owner.show_profile(app.active_profile())
            dialog=owner.manual_agent(); dialog.agent_fields['kind'].set('Claude Code'); dialog.agent_fields['path'].set(sys.executable)
            with patch.object(owner,'connect_agent') as connect:
                dialog.save_agent(); assert connect.called
            assert any(a.kind=='claude' and a.path==sys.executable for a in owner.agent_results)
            app.settings_window.dismiss()
        assert not errors,errors
    finally: app.close()
print('PASS: real custom subprocess stdin/arguments/JSON/personality, persistence, editing, manual native agents without discovery, and five-language dialogs.')

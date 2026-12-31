"""Real Tk beta settings, per-seat host selection, local model roster and safe Cancel."""
import json,os,sys,tempfile,time,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from model_room import RoomWindow
from room_core import RoomStore
from room_preferences import save_preferences
from room_group import Member,save_members
from room_llama import LocalModel,save_local_models
from room_locale import LANGUAGES,tr
from room_controls import ToggleSwitch

with tempfile.TemporaryDirectory() as directory:
    directory=Path(directory); os.environ['MODELROOM_DATA_DIR']=str(directory)
    store=RoomStore(directory)
    save_preferences(store,{'auto_detect_agents':False,'language':'en'})
    room=store.rooms()[0]
    save_members(store,room.id,[Member(str(i),f'AI{i}','DeepSeek','fixture') for i in range(3)])
    root=tk.Tk(); root.attributes('-alpha',0)
    errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        assert not app.preferences['moderator_enabled']
        assert not app.round_input.winfo_ismapped(),'Round count must not be required or visible.'
        app.open_settings('chat'); settings=app.settings_window
        settings.moderator.set(True); settings.host.set('AI1')
        settings.dialogue_style.set('观点辩论'); settings.delay.set('0.5')
        assert settings.apply()
        assert app.preferences['moderator_id']=='1' and app.preferences['moderator_enabled']
        assert app.preferences['conversation_style']=='debate' and app.preferences['conversation_delay']==.5
        settings=app.settings_window
        settings.moderator.set(False); settings.dismiss()
        assert app.preferences['moderator_enabled'],'Cancel must discard unsaved host changes.'
        app.apply_preferences({**app.preferences,'moderator_enabled':False})
        app.open_settings('localmodels'); local=app.settings_window.local_panel
        local.engine.set('')  # Import works before installing any engine.
        with patch('room_local_ui.filedialog.askopenfilename',return_value=''):
            local.import_model()
        assert not local.models
        import struct
        from room_llama import load_local_models
        weights=directory/'test 模型.gguf'
        weights.write_bytes(struct.pack('<4sIQQ',b'GGUF',3,1,1)+bytes(128))
        with patch('room_local_ui.filedialog.askopenfilename',return_value=str(weights)):
            local.import_model(); root.update()
            key=local.selected().id
            local.threads.set('3'); local.save_model()
            local.import_model(); root.update()
        assert len(local.tree.get_children())==1 and local.selected().id==key
        assert local.selected().threads==3 and len(load_local_models(store))==1
        assert app.settings_window.accept()
        app.open_settings('localmodels'); local=app.settings_window.local_panel
        assert local.selected().id==key
        invalid=directory/'broken.gguf'; invalid.write_bytes(b'GGUF')
        with patch('room_local_ui.messagebox.showerror') as show:
            assert not local.register_file(invalid)
            show.assert_called_once()
        assert local.selected().id==key and len(load_local_models(store))==1
        moved=directory/'new'/weights.name
        moved.parent.mkdir(); weights.rename(moved)
        assert local.register_file(moved)
        assert local.selected().id==key and local.selected().threads==3
        first=directory/'split-00001-of-00002.gguf'
        second=directory/'split-00002-of-00002.gguf'
        second.write_bytes(moved.read_bytes())
        with patch('room_local_ui.messagebox.showerror') as show:
            assert not local.register_file(second)
            assert first.name in show.call_args.args[1]
        first.write_bytes(moved.read_bytes())
        assert local.register_file(second) and local.selected().path==str(first.resolve())
        local.remove_model()
        assert first.exists() and second.exists() and len(load_local_models(store))==1
        app.settings_window.dismiss()
        for lang in LANGUAGES:
            for mode in ('light','dark'):
                app.apply_preferences({**app.preferences,'language':lang,'mode':mode})
                app.open_settings('localmodels'); settings=app.settings_window
                settings.window.geometry('840x560'); root.update()
                assert len(settings.pages)==8
                for key in settings.pages:
                    settings.select(key); root.update()
                    assert settings.footer.winfo_rooty()+settings.footer.winfo_height()<=settings.window.winfo_rooty()+settings.window.winfo_height()
                for button in settings.navigation.values():
                    assert button.winfo_ismapped()
                    assert button.winfo_rooty()+button.winfo_height()<=settings.separator.winfo_rooty(),'Navigation clipped.'
                settings.dismiss()
        assert not errors,errors
    finally:
        app.close()
print('PASS: no round field; host/style/interval Apply and Cancel; local engine detection; 8 pages × 5 languages × 2 themes; no callback errors.')

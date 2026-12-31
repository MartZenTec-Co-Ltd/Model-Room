import os,sys,tempfile,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from model_room import RoomWindow
from room_core import RoomStore
from room_preferences import save_preferences
from room_materials import snapshot
from room_locale import LANGUAGES
from room_material_ui import ChatSwitch

with tempfile.TemporaryDirectory() as d:
    d=Path(d); os.environ['MODELROOM_DATA_DIR']=str(d/'data'); store=RoomStore(d/'data')
    save_preferences(store,{'auto_detect_agents':False})
    root=tk.Tk(); root.attributes('-alpha',0); errors=[]; root.report_callback_exception=lambda *args:errors.append(args)
    app=RoomWindow(root,store)
    try:
        for language in LANGUAGES:
            app.apply_preferences({**app.preferences,'language':language})
            app.shell.show('chat')
            if not app.chat_tools.winfo_manager(): app.options_button.invoke()
            root.geometry('970x700'); root.update()
            assert isinstance(app.web_toggle,ChatSwitch)
            before=app.web_search.get(); app.web_toggle.invoke(); assert app.web_search.get()!=before
            app.web_toggle.configure(state='disabled'); before=app.web_search.get(); app.web_toggle.invoke(); assert app.web_search.get()==before
            app.web_toggle.configure(state='normal')
            assert app.material_ui.plus.winfo_ismapped()
            assert app.send_button.winfo_rootx()+app.send_button.winfo_width()<=root.winfo_rootx()+root.winfo_width()
        file=d/'reference.md'; file.write_text('local project reference',encoding='utf-8')
        app.material_ui.items.append(snapshot(file,d)); app.material_ui.refresh()
        app.work_mode.set(True); app.composer.delete('1.0','end'); app.composer.insert('1.0','Create a PPT')
        app.send(); root.update()
        task=app.agent_window
        assert not task.running
        assert 'local project reference' in task.task.get('1.0','end')
        assert 'create_presentation' in task.tool_flags
        task.close()
        assert not app.interop.server
        assert not errors,errors
    finally: app.close()
print('PASS: composer sliders, disabled state, five languages, attachment-to-task handoff and private inbox off by default.')

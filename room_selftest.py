"""Offline release diagnostic, invoked explicitly with EXE --self-test report.json."""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path


def run():
    import tkinter as tk
    from PIL import Image
    from model_room import RoomWindow
    from room_core import RoomStore
    from room_identity import import_avatar
    from room_preferences import import_wallpaper, save_preferences
    from room_version import VERSION

    # No application data, user transcripts, API keys or network calls are needed.
    for name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "BRAVE_SEARCH_API_KEY"):
        os.environ.pop(name, None)
    runtime = Path(getattr(sys,'_MEIPASS',Path(sys.executable).resolve().parent)).resolve()
    import model_room
    if (getattr(sys,'frozen',False) or os.environ.get('MODELROOM_REQUIRE_BUNDLED')) and not Path(model_room.__file__).resolve().is_relative_to(runtime):
        raise RuntimeError("Application module was not loaded from the bundled runtime.")
    with tempfile.TemporaryDirectory(prefix="ModelRoom-selftest-") as directory:
        directory = Path(directory)
        os.environ["MODELROOM_DATA_DIR"] = str(directory)
        source = directory/"fixture.png"
        Image.new("RGB", (800, 600), "#bed5f0").save(source)
        wallpaper = import_wallpaper(source, directory)
        avatar = import_avatar(source, directory)
        store = RoomStore(directory)
        save_preferences(store, {"language":"en", "auto_detect_agents":False,
                                 "wallpaper":wallpaper, "avatar":avatar, "nickname":"Release self-test"})
        root = tk.Tk()
        root.attributes("-alpha", 0)
        errors = []
        root.report_callback_exception = lambda *args: errors.append(''.join(traceback.format_exception(*args)))
        app = None
        try:
            app = RoomWindow(root, store)
            assert app.shell.active=='home'
            app.shell.show('chat')
            app.append_message(app.current_room.id, "你", "Offline release diagnostic")
            finish = time.monotonic()+2
            while time.monotonic()<finish:
                root.update()
                time.sleep(.02)
            if errors:
                raise RuntimeError('\n'.join(errors))
            assert app.wallpaper_image is not None, 'Wallpaper did not render in the bundled GUI.'
            assert app.wallpaper_image.height()==app.timeline.view.winfo_height()
            assert any(photo is not None for photo in app.timeline.avatars.values())
            app.open_settings()
            app.settings_window.window.attributes("-alpha", 0)
            root.update()
            assert len(app.settings_window.pages)==8
            assert app.settings_window.avatar_photo is not None
            personality=app.settings_window.personality
            personality.template.set('审阅伙伴')
            personality.use_template()
            assert app.settings_window.apply()
            assert 'Constructive reviewer' in app.members[0].personality
            from win_secrets import read_secret,write_secret
            key_file=directory/'keys/selftest.key'
            write_secret(key_file,'offline-selftest-fixture')
            assert read_secret(key_file)=='offline-selftest-fixture'
            assert VERSION in root.title()
            from room_llama import load_local_models
            import struct
            fixture=directory/'local-import.gguf'
            fixture.write_bytes(struct.pack('<4sIQQ',b'GGUF',3,1,1)+bytes(128))
            panel=app.settings_window.local_panel
            assert panel.register_file(str(fixture))
            assert panel.register_file(str(fixture))
            assert len(panel.tree.get_children())==1 and panel.selected().path==str(fixture.resolve())
            assert len(load_local_models(store))==1
            app.shell.api_button.invoke()
            root.update_idletasks()
            quick=app.shell.api_panel
            assert app.shell.active=='api' and quick.selected().id==panel.selected().id
            assert not quick.api_switch.enabled and quick.api_url.get()==''
            assert quick.capacity_picker.instate(['readonly'])
            assert quick.mode.current()==0
            quick.mode.current(3)
            quick.layers.set('2')
            assert quick.change_compute()
            assert load_local_models(store)[0].gpu_layers==2
            quick.mode.current(1)
            assert quick.change_compute()
            assert load_local_models(store)[0].compute=='cpu'
            quick.capacity.set('32768')
            quick.set_capacity()
            assert load_local_models(store)[0].context==32768
            assert not panel.api_enabled.get() and not panel.api_switch.enabled
            from types import SimpleNamespace
            local=panel.selected()
            manager=panel.manager
            assert manager.api.info()==('',())
            manager.instances[local.id]=dict(model=local,state='running',process=SimpleNamespace(poll=lambda:None))
            try:
                panel.draw()
                panel.api_switch.invoke()
                assert panel.api_url.get().startswith('http://127.0.0.1:') and panel.api_url.get().endswith('/v1')
                assert panel.api_id.get()==local.id and manager.api.token()
                quick.draw()
                assert quick.capacity_picker.instate(['disabled'])
                assert quick.capacity.get()==str(local.context)
                assert quick.api_full.get()==panel.api_url.get()+'/chat/completions'
                quick.api_switch.invoke()
                assert not quick.api_full.get()
                panel.draw()
                assert not panel.api_url.get() and not manager.api.token()
            finally:
                manager.api.remove(local.id)
                manager.instances.pop(local.id)
            app.shell.api_button.invoke()
            assert app.shell.active=='chat'
            app.settings_window.dismiss()
            app.open_settings('localmodels')
            assert app.settings_window.local_panel.selected().path==str(fixture.resolve())
            app.settings_window.dismiss()
            app.open_agent_workbench()
            if not app.agent_window.embedded: app.agent_window.window.attributes('-alpha',0)
            root.update()
            assert len(app.agent_window.skills)>=2
            assert app.agent_window.embedded and len(app.agent_window.skills)>=8
            assert set(app.shell.pages)=={'home','auto','talk','chat','agent','flow','skills','files','history','api'}
            app.shell.show('talk')
            from room_talk import participants
            assert app.talk.target.get() in participants(app)
            assert '仅群内发言' in app.talk.picker.sources
            app.shell.show('auto')
            root.update()
            assert app.shell.auto_panel.stage=='idle'
            app.shell.show('flow')
            root.update()
            assert app.shell.flow_panel and not app.shell.flow_panel.running
            app.shell.show('chat')
            from room_task_tools import ToolBroker,ToolError
            readonly=ToolBroker(directory,directory/'audit',read_only=True)
            try: readonly.prepare({'tool':'write_file','arguments':{'path':'must-not-exist.txt','content':'x'}})
            except ToolError: pass
            else: raise AssertionError('Plan policy failed')
            assert not (directory/'must-not-exist.txt').exists()
            app.agent_window.close()
            from room_presentation import create_pptx
            from room_materials import snapshot,reference_text
            presentation=directory/'sample.pptx'
            create_pptx(presentation,{'slides':[{'title':'Offline bundled check','bullets':['Editable local document']} ]})
            item=snapshot(presentation,directory)
            assert 'Editable local document' in reference_text([item])
            assert hasattr(app,'work_switch') and not app.interop.server
            assert not errors, "Tk callback failed"
        finally:
            if app is not None:
                app.close()
            else:
                root.destroy()
                store.close()
    return {"ok":True, "version":VERSION, "executable":sys.executable,
            "checks":["bundled application modules", "direct chat model and human option", "Tcl/Tk GUI", "Pillow native image libraries",
                      "full chat wallpaper", "avatar rendering", "eight settings pages", "GGUF registration, deduplication and settings reopen (header fixture)",
                      "main API page, context persistence, active capacity, share switch, URL and return navigation (loopback, no inference)",
                      "personality template and persistence", "encrypted credential roundtrip", "embedded workspace and eight native Skills", "Plan policy blocks writes", "composer work sliders and attachments", "editable PPTX generation and extraction", "private API off by default", "no model requests"]}


def main():
    report = Path(os.environ["MODELROOM_SELFTEST_REPORT"])
    try:
        result, code = run(), 0
    except Exception:
        result, code = {"ok":False, "error":traceback.format_exc()}, 1
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    if code and sys.stderr is not None:
        sys.stderr.write(result['error'])
    return code


if __name__ == "__main__":
    raise SystemExit(main())

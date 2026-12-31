"""Offline test of the actual desktop workflow, no use of saved connections."""
import os,sys,time,tempfile,traceback,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model_room import RoomWindow
from room_core import RoomStore
from room_preferences import save_preferences
from room_locale import tr
from room_flow import MODES


def check(snapshot=None):
    with tempfile.TemporaryDirectory() as d:
        os.environ['MODELROOM_DATA_DIR']=d
        store=RoomStore(Path(d))
        save_preferences(store,dict(auto_detect_agents=False,language='zh-Hans'))
        root=tk.Tk()
        root.attributes('-alpha',0)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(''.join(traceback.format_exception(*args)))
        app=RoomWindow(root,store)
        try:
            root.geometry('1250x830')
            app.shell.show('flow')
            panel=app.shell.flow_panel
            panel.draft('为开源项目设计一个首页，交付可运行的页面与测试说明。')
            root.update()
            assert len(panel.jobs())==4
            panel.save()
            panel.remove()
            panel.restore()
            assert len(panel.jobs())==4
            if snapshot: snapshot(root)
            panel.start(True)
            deadline=time.monotonic()+12
            confirmed=False
            while panel.running and time.monotonic()<deadline:
                root.update()
                if panel.pending and not confirmed:
                    panel.decide(True)
                    confirmed=True
                time.sleep(.025)
            assert not errors,errors
            assert not panel.running and not app.running and panel.round==2,panel.log.get('1.0','end')
            assert panel.flow.count==7
            diagram=panel.graph()
            diagram.attributes('-alpha',0)
            for _ in range(10):
                root.update()
                time.sleep(.015)
            assert not errors,errors
            diagram.destroy()
            assert 'Reused 2' in panel.log.get('1.0','end')
            panel.start(True)
            while not panel.pending and time.monotonic()<deadline: root.update()
            panel.stop()
            while panel.running and time.monotonic()<deadline: root.update()
            assert not app.running and not panel.pending
            for lang in ['en','zh-Hant','ko','ja','zh-Hans']:
                app.apply_preferences({**app.preferences,'language':lang,'mode':'dark'})
                root.geometry('1050x740')
                app.shell.show('flow')
                root.update()
                panel=app.shell.flow_panel
                assert panel.start_button.winfo_ismapped()
                assert panel.rows[-1][-1].winfo_rootx()+panel.rows[-1][-1].winfo_width()<=root.winfo_rootx()+root.winfo_width()
                assert panel.rows[-1][-1].winfo_width()>45
                for tab in range(4):
                    panel.tabs.select(tab)
                    root.update()
                assert panel.grid.winfo_width()>400
                assert len(panel.jobs())==4
                assert not errors,errors
        finally:
            if app.shell.flow_panel: app.shell.flow_panel.stop()
            app.running=False
            app.close()
            store.close()


if __name__=='__main__':
    check()
    print('PASS: offline orchestration, approval, revision, stop and five languages')

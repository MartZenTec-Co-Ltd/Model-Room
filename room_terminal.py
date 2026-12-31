"""Interactive terminal front end for the existing, locally approved Agent runner."""
import argparse
import json
import queue
import re
import sys
import threading
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from room_core import CODEX, CodexClient, ReplyError, RoomStore, codex_path, data_dir
from room_group import Member, Target, snapshot_targets
from room_providers import Profile, ask_profile, load_profiles
from room_llama import LlamaManager, LocalModel, detect_llama
from room_compute import MODES, probe
from room_task_runner import TaskControl, run_task
from room_task_tools import ToolBroker


def safe_text(value):
    """Do not let untrusted model output issue terminal control sequences."""
    value = re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)', '', str(value))
    value = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', value)
    return ''.join(c for c in value if c in '\n\t' or ord(c) >= 32 and ord(c) != 127)


def choose_targets(store):
    profiles = [p for p in load_profiles(store)
                if p.model and p.transport not in {'custom-cli', 'dsh-cli', 'llama-cpp'}]
    members = [Member(p.id, p.name, p.id, p.model) for p in profiles]
    if codex_path(store.setting('codex_executable')):
        members.insert(0, Member(CODEX, CODEX))
    return snapshot_targets(members, profiles)


def parser():
    p = argparse.ArgumentParser(prog='modelroom-beta --terminal', description='Model Room Agent terminal')
    p.add_argument('--workspace', default='.', help='project directory')
    p.add_argument('--members', help='comma-separated connection names (default: all supported saved connections)')
    p.add_argument('--summary', help='connection name for the summary model')
    p.add_argument('--executor', help='connection name for the execution model')
    p.add_argument('--steps', type=int, default=12, help='maximum proposed operations per task (1–100)')
    p.add_argument('--plan', action='store_true', help='read-only plan mode')
    p.add_argument('--allow-command', action='store_true', help='allow command proposals, still individually approved')
    p.add_argument('--allow-network', action='store_true', help='allow HTTPS fetch proposals, still individually approved')
    p.add_argument('--list', action='store_true', help='list supported configured members and exit')
    local=p.add_argument_group('Local llama.cpp (no saved providers used with --gguf)')
    local.add_argument('--gguf',type=Path,help='run one local GGUF in this session')
    local.add_argument('--engine',help='path to llama-server')
    local.add_argument('--list-devices',action='store_true',help='show available llama.cpp devices and exit')
    local.add_argument('--compute',choices=MODES,default=None,help='default auto, or gpu with --device')
    local.add_argument('--device',help='exact ID from --list-devices, such as Vulkan1 or CUDA0')
    local.add_argument('--gpu-layers',type=int,help='manual GPU layer count, -1 for all layers')
    local.add_argument('--ctx-size',type=int,default=8192,help='context tokens for --gguf')
    local.add_argument('--threads',type=int,default=4,help='CPU threads for --gguf')
    return p


def local_target(args, manager):
    mode=args.compute or ('manual' if args.gpu_layers is not None else 'gpu' if args.device else 'auto')
    if args.device and mode not in ('gpu','manual'):
        raise ValueError('--device requires gpu or manual mode')
    if (mode=='manual') != (args.gpu_layers is not None):
        raise ValueError('Specify --gpu-layers only with manual mode, e.g. --compute manual --gpu-layers 8')
    path=args.gguf.expanduser().resolve(strict=True)
    m=LocalModel('terminal',path.stem[:28],str(path),context=args.ctx_size,threads=args.threads,
                 gpu_layers=args.gpu_layers or 0,compute=mode,device=args.device or '')
    manager.start(m)
    while True:
        try:
            _,state,detail=manager.events.get(timeout=660)
        except queue.Empty:
            raise ReplyError('Local model startup timed out.') from None
        if state=='running': break
        if state!='starting': raise ReplyError(detail or 'Local model stopped.')
    print('GGUF · '+safe_text(manager.compute_status(m.id)))
    profile=Profile('llama-'+m.id,m.name,'local://llama.cpp/'+m.id,m.id,transport='llama-cpp')
    return Target(Member(profile.id,m.name,profile.id,m.id),profile)


def main(argv=None):
    args = parser().parse_args(argv)
    if not 1 <= args.steps <= 100:
        parser().error('--steps must be between 1 and 100')
    store = RoomStore(data_dir())
    codex = CodexClient()
    manager=None
    try:
        if args.list_devices or args.gguf:
            engine=detect_llama(args.engine or store.setting('llama_executable'),data_dir())
            if not engine: raise ValueError('Cannot find llama-server. Specify --engine /path/to/llama-server')
            if args.list_devices:
                print('CPU')
                for device in probe(engine)[1]: print(safe_text(device.label()))
                return 0
            if not sys.stdin.isatty() and not args.list:
                raise ValueError('An interactive terminal is required for local approvals.')
            manager=LlamaManager(data_dir(),engine)
            targets=(local_target(args,manager),)
        else:
            if args.compute or args.engine or args.device or args.gpu_layers is not None:
                raise ValueError('Use --gguf to select local inference, or --list-devices to inspect the engine.')
            targets = choose_targets(store)
        by_name = {t.member.name: t for t in targets}
        if len(by_name) != len(targets):
            raise ValueError('Duplicate connection names: rename them in Settings first.')
        if args.list:
            for target in targets:
                print(safe_text(target.member.name) + ' · ' + safe_text(target.member.model or 'local CLI'))
            return 0
        if args.members:
            names = [n.strip() for n in args.members.split(',') if n.strip()]
            if not names or len(set(names)) != len(names) or any(n not in by_name for n in names):
                raise ValueError('Unknown or duplicate member. Use --list to see supported names.')
            targets = tuple(by_name[n] for n in names)
        if not targets:
            raise ValueError('No supported models configured. Configure connections in the graphical app first.')
        selected = {t.member.name: t for t in targets}
        summary = selected.get(args.summary) if args.summary else targets[0]
        executor = selected.get(args.executor) if args.executor else targets[-1]
        if summary is None or executor is None:
            raise ValueError('Summary and executor must be selected members.')
        if not sys.stdin.isatty():
            raise ValueError('An interactive terminal is required for local approvals.')
        from room_skill_catalog import directory,library
        broker = ToolBroker(Path(args.workspace), data_dir() / 'agent-audit', read_only=args.plan,skill_dir=directory(store))
        tools = ['list_files', 'read_file', 'write_file', 'create_folder', 'create_document', 'create_presentation', 'open_file']
        if args.allow_command: tools.append('run_command')
        if args.allow_network: tools.extend(('fetch_url','search_skills','install_skill'))
        print('Model Room Agent · ' + ('PLAN (read-only)' if args.plan else 'EXECUTE (approval required)'))
        print('Members: ' + ', '.join(safe_text(t.member.name) for t in targets))
        print('Summary: ' + safe_text(summary.member.name) + ' · Executor: ' + safe_text(executor.member.name))
        print('Workspace: ' + safe_text(broker.root) + '\nEnter a task; /quit exits. Every proposed tool requires confirmation.')
        codex_executable = store.setting('codex_executable')

        def call(target, prompt, context):
            if target.member.id == CODEX:
                with TemporaryDirectory(prefix='ModelRoom-terminal-model-') as empty:
                    return codex.ask(prompt, context, empty, False, codex_executable, personality=target.member.personality)
            return ask_profile(target.profile, prompt, context, target.key, personality=target.member.personality,
                               llama_client=manager).body

        while True:
            try:
                topic = input('\nYou> ').strip()
            except EOFError:
                break
            if topic.lower() in {'/quit', '/exit'}: break
            if not topic: continue
            if len(topic) > 16000:
                print('Task exceeds 16,000 characters.'); continue
            from room_native_skills import choose_skills
            installed=library(store)
            matched = choose_skills(topic, installed=installed)
            skills = '\n\n'.join(json.dumps(s, ensure_ascii=False) for s in matched)
            if matched: print('Skills: ' + ', '.join(safe_text(s['name']) for s in matched))
            events = queue.Queue()
            control = TaskControl()
            def worker():
                try:
                    result = run_task(topic, targets, summary, executor, call, broker, control,
                                      lambda kind, value: events.put((kind, value)), enabled_tools=tuple(tools),
                                      steps=args.steps, concurrency=min(2, len(targets)), plan_only=args.plan, skills=skills)
                    events.put(('done', result))
                except Exception as exc:
                    events.put(('error', str(exc)))
            thread = threading.Thread(target=worker, daemon=True, name='ModelRoom-terminal-task')
            thread.start()
            try:
                while True:
                    try: kind, value = events.get(timeout=0.2)
                    except queue.Empty: continue
                    if kind == 'log':
                        print('\n[' + safe_text(value['stage']) + '] ' + safe_text(value['who']) + '\n' + safe_text(value['text']), flush=True)
                    elif kind == 'phase':
                        print('\n· ' + safe_text(value), flush=True)
                    elif kind == 'approval':
                        print('\n--- Approval request ---\n' + safe_text(value.preview), flush=True)
                        try: decision = input('Approve this exact operation? Type YES to approve: ').strip() == 'YES'
                        except EOFError: decision = False
                        control.answer(value.id, decision)
                    elif kind in {'done', 'error'}:
                        print('\n' + safe_text(value), flush=True); break
            except KeyboardInterrupt:
                control.stop(); broker.cancel(); codex.close()
                print('\nTask stopped; requests already sent may take time to finish.')
                return 130
        return 0
    except (ValueError, OSError, ReplyError, subprocess.TimeoutExpired) as exc:
        print('Model Room: ' + safe_text(exc), file=sys.stderr)
        return 1
    finally:
        if manager: manager.close()
        codex.close()
        store.close()


if __name__ == '__main__':
    raise SystemExit(main())

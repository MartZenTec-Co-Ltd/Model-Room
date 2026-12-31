// UI Automation is isolated in a short-lived process so a stalled provider can be stopped.
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;

class DesktopInput {
    public class Request {
        public long handle;
        public int pid;
        public string title;
        public string field;
        public string message;
        public string action;
    }
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out int pid);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd,StringBuilder title,int max);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint count,Input[] inputs,int size);
    // Built for x64. INPUT is 40 bytes and its KEYBDINPUT union begins at offset 8.
    [StructLayout(LayoutKind.Explicit,Size=40)]
    struct Input {
        [FieldOffset(0)] public uint type;
        [FieldOffset(8)] public ushort vk;
        [FieldOffset(10)] public ushort scan;
        [FieldOffset(12)] public uint flags;
    }
    static Request request;
    static IntPtr window;
    static JavaScriptSerializer json=new JavaScriptSerializer();
    static void Check(bool value,string reason) {
        if(!value) throw new InvalidOperationException(reason);
    }
    static void VerifyWindow(bool focus) {
        int pid;
        var title=new StringBuilder(1024);
        GetWindowThreadProcessId(window,out pid);
        GetWindowText(window,title,title.Capacity);
        Check(window!=IntPtr.Zero && pid==request.pid && IsWindowVisible(window) &&
              !IsIconic(window) && title.ToString()==request.title,"window");
        if(focus) Check(GetForegroundWindow()==window,"focus");
    }
    static string Key(AutomationElement e) {
        return string.Join(".",Array.ConvertAll(e.GetRuntimeId(),i=>i.ToString()))+":"+e.Current.ProcessId;
    }
    static bool Editable(AutomationElement e) {
        var c=e.Current;
        if(!c.IsEnabled || c.IsOffscreen || c.IsPassword || !c.IsKeyboardFocusable ||
            c.BoundingRectangle.IsEmpty || c.BoundingRectangle.Width<12) return false;
        if(c.ControlType!=ControlType.Edit && c.ControlType!=ControlType.Document &&
            !(c.ControlType==ControlType.Group && c.FrameworkId=="Chrome" &&
              (c.ClassName.Contains("ProseMirror") || c.ClassName.Contains("ql-editor") ||
               c.ClassName.Contains("slate-editor") || c.ClassName.Contains("lexical-editor")))) return false;
        object pat;
        if(e.TryGetCurrentPattern(ValuePattern.Pattern,out pat)) return !((ValuePattern)pat).Current.IsReadOnly;
        if(!e.TryGetCurrentPattern(TextPattern.Pattern,out pat)) return false;
        var locked=((TextPattern)pat).DocumentRange.GetAttributeValue(TextPattern.IsReadOnlyAttribute);
        return (locked is bool && !(bool)locked);
    }
    static string Read(AutomationElement e) {
        Check(Editable(e),"field");
        object pat;
        if(e.TryGetCurrentPattern(ValuePattern.Pattern,out pat))
            return ((ValuePattern)pat).Current.Value ?? "";
        return ((TextPattern)e.GetCurrentPattern(TextPattern.Pattern)).DocumentRange.GetText(20000).TrimEnd('\r','\n','\u200b');
    }
    // Chromium exposes CSS placeholder text as the document value of an empty Tiptap editor.
    // Only allow keyboard insertion beside its specific empty-line marker. Never replace
    // a selection. The resulting editor must match the complete approved message.
    static bool Placeholder(AutomationElement e) {
        if(e.Current.FrameworkId!="Chrome" || !e.Current.ClassName.Contains("ProseMirror")) return false;
        var children=e.FindAll(TreeScope.Descendants,Condition.TrueCondition);
        if(children.Count!=2 || children[0].Current.ControlType!=ControlType.Text ||
           children[1].Current.ClassName!="ProseMirror-trailingBreak") return false;
        var pattern=(TextPattern)e.GetCurrentPattern(TextPattern.Pattern);
        foreach(var range in pattern.GetSelection()) if(range.GetText(1).Length!=0) return false;
        return true;
    }
    static void Focus(AutomationElement e) {
        VerifyWindow(true);
        var current=AutomationElement.FocusedElement;
        Check(current!=null && Key(current)==request.field && Key(e)==request.field && Editable(current),"focus");
        foreach(int vk in new int[]{16,17,18,27,91,92,13})
            Check((GetAsyncKeyState(vk)&0x8000)==0,"keys");
    }
    static void Send(Input[] keys) {
        Check(SendInput((uint)keys.Length,keys,Marshal.SizeOf(typeof(Input)))==keys.Length,"partial");
    }
    static Input KeyEvent(ushort vk,ushort ch,uint flags) {
        return new Input{type=1,vk=vk,scan=ch,flags=flags};
    }
    static void Deliver(AutomationElement field) {
        string msg=request.message;
        Check(msg!=null && msg.Trim().Length>0 && msg.Length<=16000,"length");
        foreach(char ch in msg) Check(!char.IsControl(ch) && ch!='\u2028' && ch!='\u2029',"length");
        Check(request.action=="fill" || request.action=="enter" || request.action=="ctrl_enter","action");
        VerifyWindow(false);
        if(GetForegroundWindow()!=window) SetForegroundWindow(window);
        for(int i=0;i<160 && GetForegroundWindow()!=window;i++) {
            Check((GetAsyncKeyState(27)&0x8000)==0,"keys");
            Thread.Sleep(50);
        }
        VerifyWindow(true);
        field.SetFocus();
        Thread.Sleep(120);
        Focus(field);
        Check(Read(field).Length==0 || Placeholder(field),"draft");
        object pattern;
        // A targeted setter works even with an IME. Chromium contenteditable needs key events.
        if(field.Current.FrameworkId!="Chrome" && field.TryGetCurrentPattern(ValuePattern.Pattern,out pattern)) {
            Focus(field);
            ((ValuePattern)pattern).SetValue(msg);
        } else {
            for(int start=0;start<msg.Length;) {
                int end=Math.Min(start+64,msg.Length);
                if(end<msg.Length && char.IsHighSurrogate(msg[end-1])) end--;
                var keys=new List<Input>();
                for(int i=start;i<end;i++) {
                    keys.Add(KeyEvent(0,msg[i],4));
                    keys.Add(KeyEvent(0,msg[i],6));
                }
                Focus(field);
                Send(keys.ToArray());
                start=end;
                Thread.Sleep(10);
            }
        }
        for(int i=0;i<25;i++) {
            Thread.Sleep(50);
            Focus(field);
            if(Read(field)==msg) break;
        }
        Check(Read(field)==msg,"partial");
        if(request.action!="fill") {
            var keys=new List<Input>();
            if(request.action=="ctrl_enter") keys.Add(KeyEvent(17,0,0));
            keys.Add(KeyEvent(13,0,0));
            keys.Add(KeyEvent(13,0,2));
            if(request.action=="ctrl_enter") keys.Add(KeyEvent(17,0,2));
            Check(Read(field)==msg,"partial");
            Focus(field);
            Send(keys.ToArray());
        }
    }
    static object Run() {
        request=json.Deserialize<Request>(Console.In.ReadLine());
        window=new IntPtr(request.handle);
        VerifyWindow(false);
        var root=AutomationElement.FromHandle(window);
        var edits=root.FindAll(TreeScope.Descendants,new OrCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Group)));
        var rows=new List<object>();
        AutomationElement found=null;
        foreach(AutomationElement e in edits) {
            try {
                if(!Editable(e)) continue;
                string id=Key(e);
                if(request.action=="scan") {
                    var r=e.Current.BoundingRectangle;
                    rows.Add(new {id=id,x=(int)r.Left,y=(int)r.Top,w=(int)r.Width,h=(int)r.Height,
                                  framework=e.Current.FrameworkId,kind=e.Current.ControlType.ProgrammaticName});
                    if(rows.Count>=60) break;
                } else if(id==request.field) found=e;
            } catch(ElementNotAvailableException) {} catch(InvalidOperationException) {}
        }
        VerifyWindow(false);
        if(request.action=="scan") return new {ok=true,fields=rows};
        Check(found!=null,"field");
        Deliver(found);
        return new {ok=true,action=request.action,verified=true};
    }
    [MTAThread]
    static void Main() {
        Console.InputEncoding=new UTF8Encoding(false);
        Console.OutputEncoding=new UTF8Encoding(false);
        try { Console.WriteLine(json.Serialize(Run())); }
        catch(InvalidOperationException ex) {
            string code=ex.Message;
            string[] codes={"window","focus","field","keys","partial","length","draft","action"};
            Console.WriteLine(json.Serialize(new {ok=false,error=Array.IndexOf(codes,code)>=0?code:"provider"}));
        } catch { Console.WriteLine("{\"ok\":false,\"error\":\"provider\"}"); }
    }
}

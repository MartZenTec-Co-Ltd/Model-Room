"""Original native skills. Instruction matching grants no tool permissions."""
import re
from pathlib import Path

DEFINITIONS=(
 ('plan','需求规划','Turn goals into a concrete plan, list assumptions, dependencies, risks and acceptance checks. Do not claim to execute the plan.',('计划','规划','方案','plan','design'),('list_files','read_file')),
 ('code-review','代码审查','Review approved code for concrete bugs and security regressions. Cite paths and evidence; distinguish uncertainty from confirmed findings.',('审查','代码检查','review','bug'),('list_files','read_file')),
 ('test-and-fix','测试修复','Inspect approved files, propose minimal edits, request exact tests, inspect exit codes. Never report a test passed without an observation.',('测试','修复','test','fix'),('list_files','read_file','write_file','run_command')),
 ('presentations','演示文稿','Create a concise editable presentation via create_presentation. Plan the narrative, keep slides readable, verify the created file and request open_file only after success.',('ppt','演示','幻灯片','presentation','slides'),('create_presentation','open_file')),
 ('research','资料研究','Use approved HTTPS references, separate claims from evidence, quote sparingly and retain exact source URLs. Never invent a search result.',('研究','资料','搜索','research','search'),('fetch_url','read_file')),
 ('word-documents','Word 文档','Create editable DOCX with create_document; use placeholders for missing information, request approval, then open if requested. Do not invent details.',('word','docx','合同','报价单','文档'),('create_document','open_file')),
 ('desktop-work','本机窗口操作','Use only the locally selected window. Inspect standard controls after approval, then propose each click or set_text with exact observed identity. Never access password fields; report unsupported controls and verify effects.',('电脑','桌面','窗口','computer','desktop'),('desktop_inspect','desktop_action')),
 ('writing','文档写作','Draft clear prose from approved references, preserve requested language and mark assumptions. Request write_file approval to save documents.',('写作','文档','说明','writing','document'),('read_file','write_file')),
 ('file-organization','文件整理','Inspect approved directory listings; suggest a transparent folder plan. Create folders only with approval; there is no delete or move tool. Never run a destructive command as a substitute.',('整理','分类','organize','folder'),('list_files','read_file','create_folder')),
 ('data-analysis','数据分析','Read approved CSV/text data, explain schema and missing values, show calculations and distinguish sample data from real evidence. Request approval for any analysis command.',('数据','分析','csv','data','analysis'),('read_file','write_file','run_command')),
)

def native_skills():
    return [{'name':name,'description':description,'instructions':instructions,'keywords':list(words),'tools':list(tools),'native':True} for name,description,instructions,words,tools in DEFINITIONS]

def choose_skills(topic,manual=(),automatic=True,installed=()):
    selected=list(manual); known={s['name'] for s in selected}; lower=topic.casefold()
    if automatic:
        for skill in (*native_skills(), *installed):
            if not isinstance(skill,dict) or not isinstance(skill.get('name'),str): continue
            keywords=skill.get('keywords',[])
            if not isinstance(keywords,list): keywords=[]
            terms=[skill['name'],*keywords]
            if skill['name'] not in known and any(isinstance(word,str) and len(word.strip())>=2 and word.casefold() in lower for word in terms):
                selected.append(skill); known.add(skill['name'])
    return selected[:8]

def parse_command(text):
    match=re.match(r'^\s*/([a-z-]+)(?:\s+|$)(.*)',text,re.S)
    if not match: return None,text
    aliases={'review':'code-review','test':'test-and-fix','ppt':'presentations','plan':'plan','build':'build','research':'research','write':'writing','word':'word-documents','desktop':'desktop-work','skills':'skills','files':'files'}
    if match[1] not in aliases: return None,text
    return aliases[match[1]],match[2].strip()

def markdown_skill(path):
    p=Path(path)
    if p.is_dir(): p=p/'SKILL.md'
    if p.stat().st_size>64*1024: raise ValueError('技能文件上限 64 KB。')
    text=p.read_text(encoding='utf-8-sig'); name=p.parent.name if p.name.upper()=='SKILL.MD' else p.stem
    description=''; body=text
    if text.startswith('---\n'):
        parts=text.split('---',2)
        if len(parts)!=3: raise ValueError('技能文件头未正确关闭。')
        for line in parts[1].splitlines():
            key,sep,value=line.partition(':')
            if key.strip()=='name' and sep: name=value.strip().strip('\"\'')
            if key.strip()=='description' and sep: description=value.strip().strip('\"\'')
        body=parts[2].lstrip()
    if not re.fullmatch(r'[\w\- .]{1,60}',name): raise ValueError('技能名称无效。')
    # Script snippets, hooks and permission declarations remain plain reference text.
    return {'name':name,'description':description[:300],'instructions':body,'tools':[],'native':False}

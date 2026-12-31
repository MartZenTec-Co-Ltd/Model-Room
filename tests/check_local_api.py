"""Loopback integration tests using isolated inference stubs, no installed models."""
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from room_llama import LlamaManager,LocalModel,ReplyError,_read_completion,_engine_error


class APITest(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        def complete(endpoint, headers, data, timeout, on_text):
            self.calls.append((endpoint,headers,data))
            text=data['model']+'你好'
            if on_text:
                on_text(text[:1])
                on_text(text[1:])
            return dict(choices=[dict(message=dict(content=text),finish_reason='stop')],
                        usage={'completion_tokens':3}),200,None,.01
        self.manager=LlamaManager('.')
        self.api=self.manager.api
        self.api.port=0
        self.api.transport=complete
        for index,name in enumerate(('one','two','three')):
            self.manager.instances[name]=dict(model=LocalModel(name,name,'test.gguf'),
                port=9101+index,key='engine-'+name,state='running',process=SimpleNamespace(poll=lambda:None))
            self.addCleanup(self.api.remove,name)
        self.assertEqual(self.api.info(),('',()))
        self.manager.share('one',True)
        self.url=self.api.info()[0]
        self.key=self.api.token()
        self.message=dict(model='one',messages=[dict(role='user',content='test')])

    def call(self,body=None,path=None,key=None,**extra):
        parsed=urlsplit(self.url)
        self.assertEqual(parsed.hostname,'127.0.0.1')
        conn=HTTPConnection(parsed.hostname,parsed.port,timeout=4)
        headers={'Authorization':'Bearer '+(self.key if key is None else key),'Content-Type':'application/json',**extra}
        try:
            conn.request('POST' if body is not None else 'GET',
                path or parsed.path+('/chat/completions' if body is not None else '/models'),
                None if body is None else json.dumps(body).encode(),headers)
            res=conn.getresponse()
            data=res.read()
            self.assertNotIn(b'engine-',data)
            self.assertNotIn(self.key.encode(),data)
            return res.status,(data if res.getheader('Content-Type').startswith('text/event-stream') else json.loads(data))
        finally:
            conn.close()

    def test_multi(self):
        self.manager.share('two',True)
        self.assertEqual(self.url,self.api.info()[0])
        self.assertEqual([r['id'] for r in self.call()[1]['data']],['one','two'])
        status,data=self.call(dict(self.message,model='two',max_tokens=9000,chat_template='ignored'))
        self.assertEqual(status,200)
        self.assertEqual(data['choices'][0]['message']['content'],'two你好')
        url,headers,sent=self.calls[-1]
        self.assertEqual(url,'http://127.0.0.1:9102/v1/chat/completions')
        self.assertEqual(headers['Authorization'],'Bearer engine-two')
        self.assertEqual(sent['max_tokens'],512)
        self.assertNotIn('chat_template',sent)
        self.assertEqual(self.call(dict(self.message,model='three'))[0],404)
        self.manager.share('one',False)
        self.assertEqual(self.call(self.message)[0],404)
        self.assertEqual(self.call(dict(self.message,model='two'))[0],200)
        self.manager.share('two',False)
        self.assertEqual(self.api.info(),('',()))
        self.assertFalse(self.api.token())
        with self.assertRaises(OSError):
            self.call()

    def test_stream(self):
        status,data=self.call(dict(self.message,stream=True,stream_options=dict(include_usage=True)))
        self.assertEqual(status,200)
        lines=[s[6:] for s in data.splitlines() if s]
        self.assertEqual(lines.pop(),b'[DONE]')
        chunks=[json.loads(line) for line in lines]
        self.assertEqual(chunks[-1]['usage']['completion_tokens'],3)
        self.assertEqual(chunks[-2]['choices'][0]['finish_reason'],'stop')
        self.assertEqual(''.join(c['choices'][0]['delta'].get('content','') for c in chunks[:-1]),'one你好')

    def test_key_scope(self):
        self.assertEqual(self.call(key='')[0],401)
        self.assertEqual(self.call(key='engine-one')[0],401)
        self.assertEqual(self.call(Origin='https://example.invalid')[0],401)
        self.assertEqual(self.call(Host='example.invalid')[0],401)
        self.assertEqual(self.call(path='/v1/inbox')[0],404)
        self.assertEqual(self.call(path='/v1/models?key=anything')[0],404)
        self.api.rotate()
        self.assertEqual(self.call()[0],401)
        self.assertEqual(self.call(key=self.api.token())[0],200)

    def test_stopped(self):
        self.manager.instances['two']['state']='starting'
        with self.assertRaises(ReplyError):
            self.manager.share('two',True)
        self.manager.instances['one']['process'].poll=lambda:1
        self.assertEqual(self.call()[1]['data'],[])
        self.assertEqual(self.call(self.message)[0],404)

    def test_bad_input(self):
        for change in [dict(messages=[]),dict(stream='false'),dict(tools=[{}]),dict(temperature=999),
                       dict(messages=[dict(role='user',content=[dict(type='image_url')])])]:
            self.assertEqual(self.call(dict(self.message,**change))[0],400)
        self.assertEqual(self.calls,[])

    def test_function_roundtrip(self):
        def complete(endpoint,headers,data,timeout,on_text):
            self.calls.append(data)
            if data['messages'][-1]['role']=='tool':
                return dict(choices=[dict(message=dict(content='red'),finish_reason='stop')]),200,None,.1
            raw=b''
            for fragment in [dict(index=0,id='call_1',type='function',function=dict(name='color',arguments='')),
                             dict(index=0,function=dict(arguments='{"fruit":')),
                             dict(index=0,function=dict(arguments='"apple"}'))]:
                delta=dict(tool_calls=[fragment],reasoning_content='private')
                raw+=b'data: '+json.dumps(dict(choices=[dict(delta=delta)])).encode()+b'\n\n'
            raw+=b'data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}\n\ndata: [DONE]\n\n'
            response=io.BytesIO(raw)
            response.headers={'Content-Type':'text/event-stream'}
            return _read_completion(response,512,on_text,data),200,None,.1
        self.api.transport=complete
        tool=dict(type='function',function=dict(name='color',parameters={'type':'object'}))
        data=dict(self.message,tools=[tool],tool_choice='auto',parallel_tool_calls=False)
        status,body=self.call(data)
        self.assertEqual(status,200)
        msg=body['choices'][0]['message']
        self.assertIsNone(msg['content'])
        self.assertEqual(body['choices'][0]['finish_reason'],'tool_calls')
        self.assertEqual(json.loads(msg['tool_calls'][0]['function']['arguments']),{'fruit':'apple'})
        status,stream=self.call(dict(data,stream=True))
        self.assertEqual(status,200)
        self.assertNotIn(b'private',stream)
        events=[json.loads(line[6:]) for line in stream.splitlines() if line.startswith(b'data: {')]
        self.assertEqual(events[1]['choices'][0]['delta']['tool_calls'][0],dict(msg['tool_calls'][0],index=0))
        self.assertEqual(events[-1]['choices'][0]['finish_reason'],'tool_calls')
        data['messages']=data['messages']+[msg,dict(role='tool',tool_call_id='call_1',content=[dict(type='text',text='red')])]
        status,body=self.call(data)
        self.assertEqual(status,200)
        self.assertEqual(self.calls[-1]['messages'][-1],dict(role='tool',tool_call_id='call_1',content='red'))
        self.assertEqual(body['choices'][0]['message']['content'],'red')

    def test_block_invalid_calls(self):
        tool=dict(type='function',function=dict(name='color'))
        for name,args,finish in [('other','{}','tool_calls'),('color','{','tool_calls'),('color','{}','length')]:
            msg=dict(tool_calls=[dict(id='call_1',type='function',function=dict(name=name,arguments=args))])
            response=io.BytesIO(json.dumps(dict(choices=[dict(message=msg,finish_reason=finish)])).encode())
            response.headers={'Content-Type':'application/json'}
            with self.assertRaises(ReplyError):
                _read_completion(response,512,payload=dict(tools=[tool]))

    def test_specific_media_error(self):
        status,data=self.call(dict(self.message,messages=[dict(role='user',content=[dict(type='image_url')])]))
        self.assertEqual(status,400)
        self.assertIn('images',data['error']['message'])

    def test_harness_context_is_not_a_gateway_failure(self):
        for detail in [dict(type='exceed_context_size_error',n_prompt_tokens=15752,n_ctx=4096,
                            message='private test input'),
                       dict(message='request (15752 tokens) exceeds the available context size (4096 tokens)')]:
            def reject(*args):
                body=io.BytesIO(json.dumps(dict(error=detail)).encode())
                raise _engine_error(HTTPError('http://127.0.0.1',400,'',{},body),600)
            self.api.transport=reject
            for streaming in (False,True):
                status,data=self.call(dict(self.message,stream=streaming))
                self.assertEqual(status,400)
                problem=data['error']
                self.assertEqual(problem['code'],'context_length_exceeded')
                self.assertEqual((problem['n_prompt_tokens'],problem['n_ctx']),(15752,4096))
                self.assertIn('32768',problem['message'])
                self.assertNotIn('private',problem['message'])

    def test_advertised_context_uses_active_capacity(self):
        self.manager.instances['one']['capacity']=32768
        item=self.call()[1]['data'][0]
        self.assertEqual((item['context_length'],item['max_output_tokens']),(32768,512))


if __name__=='__main__':
    unittest.main()

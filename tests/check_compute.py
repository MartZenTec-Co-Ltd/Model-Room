import sys,json,unittest,io,tempfile
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import room_compute as c
from room_llama import LocalModel,load_local_models,ReplyError
from room_terminal import parser,local_target

HELP='--list-devices --device x (none = CPU)\n--gpu-layers N auto\n--no-op-offload --no-kv-offload'
class ComputeTests(unittest.TestCase):
    def setUp(self):
        self.devices=c.parse_devices('Vulkan0: AMD Radeon(TM) Graphics (16384 MiB, 15121 MiB free)\nVulkan1: AMD Radeon RX 6800M (12272 MiB, 7600 MiB free)\nVulkan2: llvmpipe')
        self.model=LocalModel('test','tiny','model.gguf')

    def test_auto_and_legacy(self):
        self.assertEqual(len(self.devices),2)
        self.assertEqual(c.choose(self.model,HELP,self.devices)[1].id,'Vulkan1')
        self.assertEqual(c.choose(self.model,HELP,())[0][-1],'0')
        store=SimpleNamespace(setting=lambda *_:json.dumps([dict(id='x',name='x',path='x',gpu_layers=n) for n in (0,-1,8)]))
        self.assertEqual([m.compute for m in load_local_models(store)],['cpu','manual','manual'])

    def test_accelerators(self):
        for backend in ('CUDA0','ROCm0','HIP0','SYCL0','Vulkan1'):
            devices=c.parse_devices('  '+backend+': NVIDIA GeForce RTX 4070 (12000 MiB, 8100 MiB free)')
            m=replace(self.model,compute='manual',gpu_layers=5,device=backend)
            flags,d=c.choose(m,HELP,devices)
            self.assertEqual(flags[-4:],['--device',backend,'--gpu-layers','5'])
            self.assertIn('5/20',c.status(dict(state='running',offload=(5,20),device=d)))
            with self.assertRaises(ReplyError): c.choose(m,HELP,())
            with self.assertRaises(ReplyError): c.choose(replace(m,device='unknown'),HELP,devices)

    def test_cpu_and_stats(self):
        flags,d=c.choose(replace(self.model,compute='cpu'),HELP,self.devices)
        self.assertIn('none',flags)
        self.assertIsNone(d)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'log'
            p.write_text('using device CUDA0')
            self.assertIsNone(c.offload_stats(p))
            p.write_text('offloaded 3/7 layers to GPU')
            self.assertEqual(c.offload_stats(p),(3,7))

    def test_terminal_validation(self):
        args=parser().parse_args(['--gguf','test.gguf','--compute','cpu','--device','CUDA0'])
        with self.assertRaises(ValueError): local_target(args,None)

if __name__=='__main__': unittest.main()

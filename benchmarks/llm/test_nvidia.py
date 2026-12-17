"""Offline transport guards; no model inference or synthetic model outputs."""
import os, unittest
from unittest.mock import patch
from free_inference import preflight, complete

class NvidiaGuards(unittest.TestCase):
    model={'family':'Qwen','gateway':'nvidia','id':'qwen/qwen4-35b-a3b'}
    def test_catalog(self):
        with patch.dict(os.environ,{'VOLTIX_NVIDIA_FREE_CONFIRMED':'yes'}), patch('free_inference._nvidia_request',return_value={'data':[{'id':self.model['id']}]}) as sdk:
            self.assertEqual(preflight(self.model,'test-key')['provider'],'NVIDIA')
            sdk.assert_called_once_with('/models','test-key',None)
    def test_unconfirmed(self):
        with patch.dict(os.environ,{'VOLTIX_NVIDIA_FREE_CONFIRMED':'no'}), patch('free_inference._nvidia_request') as sdk:
            with self.assertRaisesRegex(RuntimeError,'guard rejected'): complete(self.model,'test-key',[],[],False,{})
            sdk.assert_not_called()
    def test_unknown_model(self):
        with patch.dict(os.environ,{'VOLTIX_NVIDIA_FREE_CONFIRMED':'yes'}), patch('free_inference._nvidia_request') as sdk:
            with self.assertRaisesRegex(ValueError,'allowlist'): preflight({**self.model,'id':'unknown'},'test-key')
            sdk.assert_not_called()

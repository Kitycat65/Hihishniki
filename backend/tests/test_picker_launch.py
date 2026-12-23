"""No credential, local model or network is required to exercise the cable launch."""
import json
import unittest
from unittest.mock import Mock, patch

import start_mvp


class Cable(unittest.TestCase):
    def test_no_cable_never_prompts_or_falls_back(self):
        config = dict(tls_context=Mock(), Problem=ValueError, HOST="example.org", PORT=443)
        network = dict(config=config, ethernet=Mock(return_value=None), check=Mock())
        with (patch.object(start_mvp.runpy, 'run_path', return_value=network),
              patch.object(start_mvp, 'read_key') as prompt, self.assertRaises(SystemExit)):
            start_mvp.wired_editor()
        prompt.assert_not_called()
        network['check'].assert_not_called()

    @patch('agent.editors.ssl.SSLContext')
    @patch('start_mvp.read_key',return_value='dummy')
    def test_auth_and_editor_share_wired_transport(self, key, ssl):
        factory = Mock()
        response = factory.return_value.getresponse.return_value
        with patch.object(start_mvp,'cable_api',return_value=('https://example.org/v1','ca.crt',factory)):
            response.status=401
            with self.assertRaises(SystemExit):
                start_mvp.wired_editor()
            response.status=200
            response.read.return_value=b'{"data":[]}'
            with self.assertRaises(SystemExit):
                start_mvp.wired_editor()
            response.read.return_value=json.dumps({'data':[{'id':start_mvp.Qwen.model}]}).encode()
            editor = start_mvp.wired_editor()
            request = factory.return_value.request.call_args
            self.assertEqual(request.args,('GET','/v1/models'))
            self.assertEqual(request.kwargs['headers']['Authorization'],'Bearer dummy')
            self.assertIs(editor._connection,factory)
            self.assertEqual(editor.mode,'qwen-api')


class RememberKey(unittest.TestCase):
    def setUp(self):
        import io
        self.out = self.enterContext(patch('sys.stdout', new=io.StringIO()))
        self.store = self.enterContext(patch('start_mvp.MacKeychain')).return_value
        self.store.get.return_value = None
        self.prompt = self.enterContext(patch('start_mvp.read_key',return_value='new-test-key'))
        self.api = self.enterContext(patch('start_mvp.cable_api',return_value=(
            'https://example.invalid/v1','ca.crt',Mock())))
        self.auth = self.enterContext(patch('start_mvp.authenticate'))
        self.addCleanup(self.check_logs)

    def check_logs(self):
        self.assertNotIn('new-test-key',self.out.getvalue())
        self.assertNotIn('old-test-key',self.out.getvalue())

    def test_first_and_next_launch(self):
        self.auth.side_effect = lambda *args: self.assertFalse(self.store.save.called)
        start_mvp.wired_editor(remember=True)
        self.store.save.assert_called_once_with(b'new-test-key')
        self.store.get.return_value = b'new-test-key'
        self.auth.side_effect = None
        self.assertIs(start_mvp.wired_editor(remember=True),self.auth.return_value)
        self.assertEqual(self.auth.call_args.args[-1],'new-test-key')
        self.prompt.assert_called_once()
        self.store.save.assert_called_once()

    def test_unavailable_network_never_reads_or_overwrites(self):
        self.api.side_effect = SystemExit('offline')
        with self.assertRaises(SystemExit):
            start_mvp.wired_editor(remember=True)
        self.store.get.assert_not_called()
        self.store.save.assert_not_called()
        self.prompt.assert_not_called()

    def test_rejected_then_verified_replacement(self):
        self.store.get.return_value = b'old-test-key'
        self.auth.side_effect = [start_mvp.KeyRejected(), Mock()]
        start_mvp.wired_editor(remember=True)
        self.assertEqual([x.args[-1] for x in self.auth.call_args_list],['old-test-key','new-test-key'])
        self.store.save.assert_called_once_with(b'new-test-key')

    def test_two_rejections_preserve_item(self):
        self.store.get.return_value = b'old-test-key'
        self.auth.side_effect = start_mvp.KeyRejected()
        with self.assertRaises(SystemExit):
            start_mvp.wired_editor(remember=True)
        self.store.save.assert_not_called()
        self.store.forget.assert_not_called()

    def test_keychain_denied_only_in_memory(self):
        self.store.get.side_effect = start_mvp.KeychainError('denied')
        self.assertIs(start_mvp.wired_editor(remember=True),self.auth.return_value)
        self.prompt.assert_called_once()
        self.store.save.assert_not_called()

    def test_write_failed_launch_continues_manual_replace_fails(self):
        self.store.save.side_effect = start_mvp.KeychainError('denied')
        self.assertIs(start_mvp.wired_editor(remember=True),self.auth.return_value)
        with self.assertRaises(start_mvp.KeychainError):
            start_mvp.wired_editor(replace=True)
        self.assertNotIn('сохранён в связке',self.out.getvalue())

    def test_manual_replacement_and_offline_delete(self):
        with patch('builtins.input',return_value='1'):
            start_mvp.manage_key()
        self.store.get.assert_not_called()
        self.store.save.assert_called_once_with(b'new-test-key')
        self.api.reset_mock()
        with patch('builtins.input',side_effect=['2','нет']):
            start_mvp.manage_key()
        self.store.forget.assert_not_called()
        with patch('start_mvp.cable_settings',return_value=(None,None,'https://example.invalid/v1')), \
             patch('builtins.input',side_effect=['2','УДАЛИТЬ']):
            start_mvp.manage_key()
        self.api.assert_not_called()
        self.store.forget.assert_called_once()

    def test_no_keychain_without_flag(self):
        start_mvp.wired_editor()
        self.store.get.assert_not_called()
        self.store.save.assert_not_called()

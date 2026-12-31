import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import updates


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.u = updates.Updates(folder.name)
        self.data = b'X' * 400000
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.manifest = f'{self.digest}  Xiaoling-1.10-Setup-x64.exe\r\n'

    def response(self, data):
        response = io.BytesIO(data)
        response.headers = {'Content-Length': str(len(data))}
        return response

    def test_only_newer_stable(self):
        self.assertGreater(updates.version_tuple('1.10'), updates.version_tuple('1.9'))
        self.assertEqual(updates.version_tuple('1.0'), updates.version_tuple('v1.0.0'))
        self.assertIsNone(updates.installer(self.manifest.replace('1.10', updates.VERSION)))
        self.assertIsNone(updates.installer(self.manifest.replace('1.10', '0.9')))
        for value in ('1.1-beta','../1.1','2.0/evil','1.1?'):
            with self.assertRaises(ValueError):
                updates.installer(self.manifest.replace('1.10',value))
        with self.assertRaises(ValueError):
            updates.installer(self.manifest*2)

    def test_download_progress_and_explicit_install(self):
        with patch('updates.fetch',side_effect=[self.response(self.manifest.encode()), self.response(self.data)]) as fetch, patch.object(self.u,'set',wraps=self.u.set) as state, patch('updates.subprocess.Popen') as launch:
            self.u.check()
            self.assertEqual(self.u.state['phase'],'ready')
            self.assertTrue(any(c.args[0]=='download' and len(c.args)>1 and 0<c.args[1]<99 for c in state.call_args_list))
            self.assertEqual(fetch.call_args.args[0],updates.LATEST+'Xiaoling-1.10-Setup-x64.exe')
            launch.assert_not_called()
            self.assertTrue(self.u.launch())
            launch.assert_called_once()

    def test_tampered_file_is_not_run(self):
        with patch('updates.fetch',side_effect=[self.response(self.manifest.encode()), self.response(self.data)]), patch('updates.subprocess.Popen') as launch:
            self.u.check()
            self.u.ready[0].write_bytes(b'Y'*len(self.data))
            self.assertFalse(self.u.launch())
            launch.assert_not_called()

    def test_bad_download_and_retry(self):
        with patch('updates.fetch',side_effect=[self.response(self.manifest.encode()), self.response(b'wrong'), TimeoutError(), self.response(self.manifest.encode()), self.response(self.data)]):
            self.u.check()
            self.assertEqual(self.u.state['phase'],'error')
            self.assertFalse(list(self.u.folder.iterdir()))
            self.u.check()
            self.assertEqual(self.u.state['phase'],'error')
            self.u.check()
            self.assertEqual(self.u.state['phase'],'ready')

    def test_single_request(self):
        with patch('updates.threading.Thread') as worker:
            self.u.start()
            self.u.start()
            worker.assert_called_once()

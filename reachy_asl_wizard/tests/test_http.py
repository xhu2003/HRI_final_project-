import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from test_session import CONFIG, FakeRobot
from app import make_server
from session import Session


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.session = Session(CONFIG, FakeRobot())
        self.server = make_server(self.session, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:'+str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(2)

    def get(self, path):
        with urlopen(self.base+path) as reply:
            return reply.read(), reply.headers

    def post(self, path, data, origin=None):
        request = Request(self.base+path, data=json.dumps(data).encode(), headers={
            'Content-Type':'application/json', **({'Origin':origin} if origin else {})})
        with urlopen(request) as reply: return json.load(reply)

    def test_two_views_one_draw_and_duplicate_retry(self):
        for path in ('/', '/student', '/ui.css', '/ui.js'):
            body, headers = self.get(path)
            self.assertTrue(body)
            self.assertEqual(headers['Cache-Control'], 'no-store')
        data = {'action':'draw','request_id':'draw','version':0}
        drawn = self.post('/api/student-action', data)
        operator = json.loads(self.get('/api/state')[0])
        self.assertEqual(drawn['word'], operator['word'])
        self.assertEqual(self.post('/api/student-action', data)['round_id'], 1)
        self.assertNotIn('letters', drawn)

    def test_cross_origin_and_stale_writes_rejected(self):
        data = {'action':'draw','request_id':'draw','version':0}
        with self.assertRaises(HTTPError) as error:
            self.post('/api/action', data, origin='https://unrelated.example')
        self.assertEqual(error.exception.code, 403)
        self.post('/api/action', data)
        with self.assertRaises(HTTPError) as error:
            self.post('/api/action', {'action':'reset','request_id':'stale','version':0})
        self.assertEqual(error.exception.code, 409)

    def test_magic_sound_routes_return_wave_audio(self):
        for name in ('letter','wand','intro'):
            body,headers=self.get('/sounds/'+name+'.wav')
            self.assertEqual(body[:4],b'RIFF')
            self.assertEqual(headers['Content-Type'],'audio/wav')
        with self.assertRaises(HTTPError):self.get('/sounds/unknown.wav')

    def test_stale_preview_and_unknown_route(self):
        with self.assertRaises(HTTPError) as error: self.get('/preview.jpg')
        self.assertEqual(error.exception.code, 503)
        with self.assertRaises(HTTPError) as error: self.get('/unknown')
        self.assertEqual(error.exception.code, 404)


if __name__ == '__main__': unittest.main()

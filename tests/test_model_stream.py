import io,unittest
from grevmind.model import LocalModel

SETTINGS={'model':'fixture','temperature':0.75,'top_p':0.9,'min_p':0.05,
 'repeat_penalty':1.05,'output_tokens':100,'deep_output_tokens':200}

class StreamTests(unittest.TestCase):
 def client(self,body):
  client=LocalModel('http://127.0.0.1:9999')
  client.post=lambda *_:io.BytesIO(body.encode())
  return client
 def test_complete_stream_returns_content(self):
  body='data: {"choices":[{"delta":{"content":"Hello"}}]}\n\ndata: [DONE]\n\n'
  self.assertEqual(list(self.client(body).stream([],SETTINGS)),['Hello'])
 def test_disconnected_stream_is_reported_as_failure(self):
  with self.assertRaisesRegex(RuntimeError,'without completion'):
   list(self.client('data: {"choices":[{"delta":{"content":"Partial"}}]}\n\n').stream([],SETTINGS))
 def test_token_budget_cutoff_is_reported_as_failure(self):
  with self.assertRaisesRegex(RuntimeError,'generation budget'):
   list(self.client('data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\ndata: [DONE]\n\n').stream([],SETTINGS))

if __name__=='__main__':unittest.main()

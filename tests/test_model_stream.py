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
  usage={}
  with self.assertRaisesRegex(RuntimeError,'generation budget'):
   list(self.client('data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\ndata: {"choices":[],"usage":{"completion_tokens":100}}\n\ndata: [DONE]\n\n').stream([],SETTINGS,usage=usage))
  self.assertEqual(usage['completion_tokens'],100)
 def test_deep_reasoning_reserves_tokens_for_the_answer(self):
  client=self.client('data: [DONE]\n\n');payloads=[]
  def post(_path,payload):payloads.append(payload);return io.BytesIO(b'data: [DONE]\n\n')
  client.post=post
  list(client.stream([],dict(SETTINGS,deep_reasoning_tokens=64),deep=True))
  self.assertEqual(payloads[0]['reasoning_budget_tokens'],64)
  self.assertEqual(payloads[0]['max_tokens'],200)

if __name__=='__main__':unittest.main()
